"""Sends complaints to the cluster in date order, and compares a new release with the live one.

The comparison is made here, outside the service, so that a bug in a release can't hide itself.
"""

import asyncio
from collections.abc import Iterable

import httpx2
from prometheus_client import CollectorRegistry, Counter

AT_ONCE = 200  # A slow release may keep this many complaints waiting.


class Sender:
    def __init__(self, client: httpx2.AsyncClient, gateway: str, live: str) -> None:
        self._client, self._gateway, self._live = client, gateway, live
        self._live_release: str | None = None
        self.registry = CollectorRegistry()

        def counter(name: str, about: str, *labels: str) -> Counter:
            return Counter(name, about, ["release", *labels], registry=self.registry)

        self._sent = counter("triage_sent", "Complaints sent, by the release that answered", "code")
        self._compared = counter("triage_compared", "Complaints that the live release answered too")
        self._same_product = counter("triage_same_product", "Compared complaints with the same product")
        self._same_to_person = counter("triage_same_to_person", "Compared complaints with the same need for a person")

    async def play(self, complaints: Iterable[dict], per_second: float) -> None:
        """Keeps the rate even when answers are slow, up to `AT_ONCE` waiting complaints."""
        clock = asyncio.get_running_loop()
        room, start = asyncio.Semaphore(AT_ONCE), clock.time()

        async def one(complaint: dict) -> None:
            try:
                await self.send(complaint)
            finally:
                room.release()

        async with asyncio.TaskGroup() as tasks:
            for n, complaint in enumerate(complaints):
                await asyncio.sleep(max(0, start + n / per_second - clock.time()))
                await room.acquire()
                tasks.create_task(one(complaint))

    async def send(self, complaint: dict) -> None:
        release, code, answer = await self._ask(self._gateway, complaint)
        self._sent.labels(release, code).inc()
        if answer is None or release == self._live_release:
            return
        live_release, _, live = await self._ask(self._live, complaint)
        if live is None:
            return
        self._live_release = live_release
        if release == live_release:
            return
        counts = [c.labels(release) for c in (self._compared, self._same_product, self._same_to_person)]
        same = (True, answer["product"] == live["product"], answer["to_person"] == live["to_person"])
        for count, yes in zip(counts, same, strict=True):
            count.inc(yes)

    async def _ask(self, url: str, complaint: dict) -> tuple[str, str, dict | None]:
        try:
            reply = await self._client.post(url, json=complaint)
        except httpx2.HTTPError:
            return "unknown", "none", None
        answer = reply.json() if reply.status_code == 200 else None
        return reply.headers.get("X-Release", "unknown"), str(reply.status_code), answer
