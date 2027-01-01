from datetime import date, timedelta

import polars as pl
import pytest

from triage.monitor.watch import read_month

PRODUCTS = ["card", "mortgage"]


def _answers(since, until, *, right=1.0, sure=0.9, cards=0.5):
    """Ten complaints a day. The first ones of each day are right, and the first ones are cards."""
    days = [since + timedelta(n) for n in range((until - since).days)]
    rows = []
    for day in days:
        for n in range(10):
            product = PRODUCTS[n % 2]
            answer = product if n < 10 * right else PRODUCTS[1 - n % 2]
            rows.append((day, product, answer, sure))
    table = pl.DataFrame(rows, schema=["received", "product", "answer", "sure"], orient="row")
    share = pl.int_range(pl.len()) % 10 < 10 * cards
    return (
        table.with_columns(answer=pl.when(share).then(pl.lit("card")).otherwise(pl.lit("mortgage")))
        if cards != 0.5
        else table
    )


UNTIL, TODAY = date(2022, 1, 1), date(2022, 9, 1)
GATE_YEAR = (date(2021, 1, 1), UNTIL)


def test_quality_is_read_on_the_labeled_months_and_compared_with_the_gate_year():
    even = pl.concat(
        [
            _answers(*GATE_YEAR),
            _answers(UNTIL, date(2022, 5, 1), right=0.9),
            _answers(date(2022, 5, 1), date(2022, 8, 1), right=0.6),
            _answers(date(2022, 8, 1), TODAY, right=0.0),  # August has no labels yet
        ]
    )
    found = read_month(even, _answers(UNTIL, TODAY), UNTIL, TODAY)

    assert found.gate_f1 == 1
    assert found.f1 == pytest.approx(0.6)
    assert found.mix_change == found.sure_change == pytest.approx(0)


def test_change_is_measured_from_the_first_months_live_to_the_newest_without_labels():
    even = _answers(GATE_YEAR[0], TODAY)
    traffic = pl.concat(
        [
            _answers(UNTIL, date(2022, 6, 1)),
            _answers(date(2022, 6, 1), TODAY, sure=0.55, cards=0.9),
        ]
    )
    found = read_month(even, traffic, UNTIL, TODAY)

    assert found.mix_change > 0.1
    assert found.sure_change > 0.1


def test_it_does_not_judge_a_release_on_months_it_learned_from():
    with pytest.raises(ValueError, match="2022-05-01"):
        read_month(_answers(GATE_YEAR[0], TODAY), _answers(UNTIL, TODAY), UNTIL, date(2022, 4, 1))
