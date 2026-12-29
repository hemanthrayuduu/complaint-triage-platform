from datetime import date

import polars as pl
import pytest

from triage.model.training import recent_mix, training_rows


def rows(count, received, product="mortgage", start=1, copies=1):
    ids = range(start, start + count)
    return pl.DataFrame(
        {"id": ids, "received": received, "product": product, "group": [i // copies for i in ids], "text": "words"},
        schema_overrides={"id": pl.Int64, "group": pl.Int64},
    )


def test_only_the_given_dates_are_used():
    pool = pl.concat([rows(100, date(2021, 12, 31)), rows(100, date(2022, 1, 1), start=1_000)])

    fit, check = training_rows(pool, since=date(2019, 1, 1), until=date(2022, 1, 1))

    assert set(pl.concat([fit, check])["id"]) == set(range(1, 101))


def test_the_check_rows_hold_no_copies_of_the_fit_rows():
    fit, check = training_rows(rows(3_000, date(2021, 1, 1), copies=3), since=date(2019, 1, 1), until=date(2022, 1, 1))

    assert not set(fit["group"]) & set(check["group"])
    assert len(check) / 3_000 == pytest.approx(0.1, abs=0.03)


def test_a_later_model_keeps_a_fixed_slice_of_old_complaints():
    """New data can hurt what the model already knew, so some of the first training years is always there."""
    pool = pl.concat([rows(5_000, date(2020, 1, 1)), rows(1_000, date(2024, 1, 1), start=10_000)])

    old = {}
    for until in (date(2024, 2, 1), date(2024, 3, 1)):
        both = pl.concat(training_rows(pool, since=date(2023, 1, 1), until=until))
        old[until] = set(both.filter(pl.col("received") < date(2022, 1, 1))["id"])
        assert (both["received"] >= date(2023, 1, 1)).sum() == 1_000

    first, second = old.values()
    assert first == second
    assert len(first) / 5_000 == pytest.approx(0.2, abs=0.02)


def test_a_large_product_is_cut_down():
    pool = pl.concat([rows(500, date(2021, 1, 1)), rows(50, date(2021, 1, 1), product="card", start=1_000)])

    both = pl.concat(training_rows(pool, since=date(2019, 1, 1), until=date(2022, 1, 1), most=200))

    assert dict(both["product"].value_counts().iter_rows()) == {"mortgage": 200, "card": 50}


def test_the_mix_is_that_of_the_year_before_training_ends():
    monthly = pl.DataFrame(
        {
            "month": [date(2020, 12, 1), date(2021, 1, 1), date(2021, 12, 1), date(2022, 1, 1)],
            "product": ["card", "card", "mortgage", "mortgage"],
            "count": [1_000, 3, 4, 1_000],
        }
    )

    assert recent_mix(monthly, until=date(2022, 1, 1)) == {"card": 3, "mortgage": 4}
