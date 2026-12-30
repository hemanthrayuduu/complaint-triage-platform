from datetime import date

import polars as pl
import pytest
from fastapi.testclient import TestClient

from triage.labels.app import BLIND, WANTED, create_app
from triage.labels.store import Label, Labels

COUNT = BLIND + 10


@pytest.fixture
def folder(tmp_path):
    ids = list(range(1, COUNT + 1))
    pl.DataFrame(
        {"id": ids, "received": date(2021, 5, 1), "product": "card", "text": [f"text {i}" for i in ids]}
    ).write_parquet(tmp_path / "gold.parquet")
    return tmp_path


def app(folder, suggestions=True):
    if suggestions:
        store = Labels(folder / "suggestions.csv")
        for id in range(1, COUNT + 1):
            store.put(Label(id, "mortgage", True))
    return TestClient(create_app(folder / "gold.parquet", folder / "labels.csv", folder / "suggestions.csv"))


def answer(client, times=1):
    for _ in range(times):
        id = client.get("/api/labels/next").json()["complaint"]["id"]
        assert client.post("/api/labels", json={"id": id, "product": "card", "risky": False}).status_code == 200
    return id


def test_the_first_ones_come_without_a_suggestion_and_say_nothing_about_it(folder):
    client = app(folder)
    for _ in range(BLIND):
        complaint = client.get("/api/labels/next").json()["complaint"]
        assert complaint["blind"] and complaint["suggestion"] is None
        answer(client)

    assert client.get("/api/labels/next").json()["complaint"]["suggestion"] == {"product": "mortgage", "risky": True}


def test_cfpbs_own_label_is_never_sent(folder):
    assert "card" not in app(folder).get("/api/labels/next").text


def test_which_ones_were_blind_is_written_down(folder):
    client = app(folder)
    answer(client, BLIND + 3)

    given = Labels(folder / "labels.csv").all().values()
    assert sum(x.blind for x in given) == BLIND
    assert len(given) == BLIND + 3


def test_without_suggestions_only_the_blind_ones_can_be_done(folder):
    client = app(folder, suggestions=False)
    answer(client, BLIND)

    after = client.get("/api/labels/next").json()
    assert after["complaint"] is None
    assert after["waiting_for_suggestions"]


def test_it_goes_on_where_it_stopped(folder):
    first = app(folder)
    answer(first, 3)
    expected = first.get("/api/labels/next").json()

    assert app(folder).get("/api/labels/next").json() == expected
    assert (expected["done"], expected["total"]) == (3, COUNT)


def test_undo_brings_the_last_one_back(folder):
    client = app(folder)
    answer(client)
    last = answer(client)

    assert client.post("/api/labels/undo").json()["complaint"]["id"] == last
    assert last not in Labels(folder / "labels.csv").all()


def test_when_all_are_done_there_is_nothing_next(folder):
    client = app(folder)
    answer(client, COUNT)

    after = client.get("/api/labels/next").json()
    assert after["complaint"] is None
    assert not after["waiting_for_suggestions"]


@pytest.mark.parametrize(
    "bad", [{"id": 1, "product": "pets", "risky": False}, {"id": 9_999, "product": "card", "risky": False}]
)
def test_an_answer_that_makes_no_sense_is_refused(folder, bad):
    assert app(folder).post("/api/labels", json=bad).status_code == 422


def test_only_the_first_ones_are_asked_and_then_it_is_done(folder):
    client = TestClient(
        create_app(folder / "gold.parquet", folder / "labels.csv", folder / "suggestions.csv", wanted=3)
    )

    assert client.get("/api/labels/next").json()["total"] == 3
    answer(client, 3)
    after = client.get("/api/labels/next").json()
    assert (after["done"], after["complaint"], after["waiting_for_suggestions"]) == (3, None, False)


def test_two_hundred_are_wanted():
    assert WANTED == 200
