from datetime import date, timedelta

import polars as pl
import pytest

from triage.model.decide import Decision
from triage.monitor.cycle import play
from triage.monitor.workshop import model_name
from triage.release.gate import Check

START, END = date(2021, 1, 1), date(2023, 9, 1)


class Fake:
    """Right on every complaint before `good_until`, and on a share of them after that."""

    def __init__(self, good_until: date, later: float = 0.5) -> None:
        self.good_until, self.later = good_until, later

    def decide(self, texts, threshold):
        return [self._one(*text.split()) for text in texts]

    def _one(self, day, number, product):
        known = date.fromisoformat(day) < self.good_until
        right = known or int(number) < 10 * self.later
        other = {"card": "mortgage", "mortgage": "card"}[product]
        return Decision(product if right else other, "", 0.9 if known else 0.55, [])


@pytest.fixture(scope="module")
def rows():
    days = [START + timedelta(n) for n in range((END - START).days)]
    table = [(day, ("card", "mortgage")[n % 2], n) for day in days for n in range(10)]
    frame = pl.DataFrame(table, schema=["received", "product", "n"], orient="row")
    return frame.with_columns(text=pl.format("{} {} {}", "received", "n", "product")).drop("n")


class Shop:
    def __init__(self, train, passed: bool) -> None:
        self.train, self.passed = train, passed

    def judge(self, live, new, until):
        return [Check("F1", "", "", "", self.passed)]


def _play(rows, train, passed=True, live=None):
    return play(
        live or Fake(date(2022, 6, 1)),
        date(2022, 1, 1),
        last=date(2023, 8, 1),
        even=rows,
        traffic=rows,
        shop=Shop(train, passed),
    )


def test_a_model_that_got_worse_is_replaced_by_one_trained_on_every_labeled_month(rows):
    trained = []

    def train(until):
        trained.append(until)
        return Fake(date(2030, 1, 1))

    months, _ = _play(rows, train)

    first = next(month for month in months if month["verdict"] == "retrain")
    assert [m["verdict"] for m in months[: months.index(first)]] == ["fine"] * months.index(first)
    assert trained == [date.fromisoformat(first["today"]).replace(month=date.fromisoformat(first["today"]).month - 1)]
    assert first["replaced"] and first["new"] == model_name(trained[0])
    after = months[months.index(first) + 1]
    assert after["live"] == first["new"]
    assert date.fromisoformat(after["today"]) == trained[0].replace(month=trained[0].month + 4)


def test_answers_come_from_the_model_that_was_live_on_that_day(rows):
    months, answers = _play(rows, lambda until: Fake(date(2030, 1, 1)))
    switched = date.fromisoformat(next(m["today"] for m in months if m.get("replaced")))

    right = pl.col("answer") == pl.col("product")
    between = pl.col("received").is_between(date(2022, 6, 1), switched, closed="left")
    for served in (answers["even"], answers["traffic"]):
        assert served.filter(pl.col("received") >= switched).select(right.all()).item()
        assert served.filter(between).select(right.mean()).item() == pytest.approx(0.5)
        assert served["received"].min() == date(2022, 1, 1)


@pytest.mark.parametrize(("passed", "new"), [(False, Fake(date(2030, 1, 1))), (True, Fake(date(2022, 6, 1)))])
def test_a_new_model_that_is_blocked_or_no_better_is_not_used_and_the_next_try_waits(rows, passed, new):
    trained = []

    def train(until):
        trained.append(until)
        return new

    months, _ = _play(rows, train, passed)

    assert {month["live"] for month in months} == {"2021-12"}
    assert not any(month.get("replaced") for month in months)
    assert [b.month - a.month for a, b in zip(trained, trained[1:], strict=False)][:1] == [3]


def test_a_person_is_told_when_the_complaints_did_not_change(rows):
    class Broken(Fake):
        def _one(self, day, number, product):
            found = super()._one(day, number, product)
            return Decision(found.product, "", 0.9, [])

    months, _ = _play(rows, lambda until: pytest.fail("trained"), live=Broken(date(2022, 6, 1)))

    assert months[-1]["verdict"] == "tell a person"
