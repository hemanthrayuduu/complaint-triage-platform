import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from triage.model.decide import Decision
from triage.serve.app import create_app


class Fixed:
    """Calls a complaint a mortgage one if its text says so anywhere."""

    def decide(self, texts, threshold):
        found = ["mortgage" if "mortgage" in text else "card" for text in texts]
        return [Decision(product, "Paying", 0.4, ["not sure"] if threshold > 0.4 else []) for product in found]


def service(**settings):
    app = create_app(Fixed(), release="002", threshold=settings.pop("threshold", 0.5), **settings)
    return TestClient(app, raise_server_exceptions=False)


def metrics(client):
    families = text_string_to_metric_families(client.get("/metrics").text)
    return {
        (s.name, *sorted((k, v) for k, v in s.labels.items() if k != "release")): s.value
        for family in families
        for s in family.samples
    }


def test_a_complaint_goes_in_and_an_answer_comes_out():
    reply = service().post("/decide", json={"id": 7, "text": "My mortgage payment was lost"})

    assert reply.status_code == 200
    assert reply.json() == {
        "id": 7,
        "product": "mortgage",
        "issue": "Paying",
        "confidence": 0.4,
        "to_person": True,
        "reasons": ["not sure"],
    }
    assert reply.headers["x-release"] == "002"


def test_the_threshold_comes_from_the_release():
    assert not service(threshold=0.3).post("/decide", json={"id": 7, "text": "card"}).json()["to_person"]


@pytest.mark.parametrize("text", ["", "   ", "x" * 100_001])
def test_empty_and_endless_texts_are_refused(text):
    assert service().post("/decide", json={"id": 7, "text": text}).status_code == 422


def test_every_answer_is_counted_and_timed():
    client = service()
    for _ in range(3):
        client.post("/decide", json={"id": 7, "text": "card"})
    client.get("/ready")

    seen = metrics(client)

    assert seen["triage_requests_total", ("code", "200")] == 3
    assert seen["triage_seconds_count",] == 3
    assert ("triage_seconds_bucket", ("le", "0.1")) in seen, "the canary reads this bucket"


def test_a_release_that_cuts_text_misses_what_comes_later():
    late = "x " * 150 + "mortgage"

    assert service().post("/decide", json={"id": 7, "text": late}).json()["product"] == "mortgage"
    assert service(fault="short-text").post("/decide", json={"id": 7, "text": late}).json()["product"] == "card"


def test_a_release_with_errors_fails_some_requests_and_counts_them():
    client = service(fault="errors")

    replies = [client.post("/decide", json={"id": 7, "text": "card"}) for _ in range(200)]
    failed = [reply for reply in replies if reply.status_code == 500]

    assert 5 <= len(failed) <= 50
    assert failed[0].headers["x-release"] == "002"
    assert metrics(client)["triage_requests_total", ("code", "500")] == len(failed)


def test_a_slow_release_is_over_the_limit():
    client = service(fault="slow")

    client.post("/decide", json={"id": 7, "text": "card"})

    assert metrics(client)["triage_seconds_bucket", ("le", "0.1")] == 0


def test_an_unknown_fault_stops_the_service():
    with pytest.raises(ValueError, match="no fault called 'sloow'"):
        service(fault="sloow")
