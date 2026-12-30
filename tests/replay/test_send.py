import asyncio

import httpx2
import pytest

from triage.replay.send import Sender


class Cluster:
    """A gateway that gives every `share`-th complaint to the new release, and the live release behind it."""

    def __init__(self, share=0, new=("card", False), live=("card", False)):
        self.share, self.answers, self.live_name = share, {"002": new, "001": live}, "001"
        self.sent, self.asked_live = 0, 0

    def __call__(self, request):
        if request.url.host == "live":
            self.asked_live += 1
            return self.reply(self.live_name)
        self.sent += 1
        return self.reply("002" if self.share and self.sent % self.share == 0 else self.live_name)

    def reply(self, release):
        answer = self.answers[release]
        if answer == "error":
            return httpx2.Response(500, headers={"X-Release": release})
        return httpx2.Response(200, headers={"X-Release": release}, json={"product": answer[0], "to_person": answer[1]})


def play(cluster, count):
    async def run():
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(cluster)) as client:
            sender = Sender(client, gateway="http://gateway/decide", live="http://live/decide")
            for n in range(count):
                await sender.send({"id": n, "text": "some text"})
            return sender

    return asyncio.run(run())


def value(sender, name, **labels):
    return sender.registry.get_sample_value(name, labels)


def test_the_live_release_is_not_compared_with_itself():
    cluster = Cluster()

    sender = play(cluster, 50)

    assert value(sender, "triage_sent_total", release="001", code="200") == 50
    assert value(sender, "triage_compared_total", release="001") is None
    assert cluster.asked_live == 1, "once, to learn which release is live"


def test_each_complaint_the_new_release_answers_is_also_given_to_the_live_one():
    sender = play(Cluster(share=5, new=("mortgage", False)), 50)

    assert value(sender, "triage_sent_total", release="002", code="200") == 10
    assert value(sender, "triage_compared_total", release="002") == 10
    assert value(sender, "triage_same_product_total", release="002") == 0
    assert value(sender, "triage_same_to_person_total", release="002") == 10


def test_a_failed_answer_is_counted_but_not_compared():
    sender = play(Cluster(share=5, new="error"), 50)

    assert value(sender, "triage_sent_total", release="002", code="500") == 10
    assert value(sender, "triage_compared_total", release="002") is None


def test_after_a_promotion_the_new_release_is_the_live_one():
    cluster = Cluster(share=1)
    cluster.live_name = "002"

    sender = play(cluster, 20)

    assert value(sender, "triage_compared_total", release="002") is None
    assert cluster.asked_live == 1


def test_a_lost_connection_does_not_stop_the_replay():
    def broken(request):
        raise httpx2.ConnectError("no route")

    sender = play(broken, 3)

    assert value(sender, "triage_sent_total", release="unknown", code="none") == 3


@pytest.mark.parametrize("rate", [50, 200])
def test_complaints_leave_at_the_asked_rate(rate):
    cluster = Cluster()

    async def run():
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(cluster)) as client:
            sender = Sender(client, gateway="http://gateway/decide", live="http://live/decide")
            complaints = ({"id": n, "text": "some text"} for n in range(10_000))
            await asyncio.wait_for(sender.play(complaints, per_second=rate), timeout=1)

    with pytest.raises(TimeoutError):
        asyncio.run(run())
    assert rate * 0.8 <= cluster.sent <= rate * 1.1
