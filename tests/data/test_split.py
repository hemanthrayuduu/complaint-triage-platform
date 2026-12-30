from datetime import date

import polars as pl
import pytest

from triage.data import split
from triage.data.products import PRODUCTS

NONE = pl.Series([], dtype=pl.Int64)


def complaints(count, *, product="mortgage", received=date(2021, 5, 1), start=1, group=None, letter=None):
    ids = range(start, start + count)
    return pl.DataFrame(
        {
            "id": ids,
            "received": received,
            "product": product,
            "group": [group or i for i in ids],
            "letter": [letter or i for i in ids],
        },
        schema={
            "id": pl.Int64,
            "received": pl.Date,
            "product": pl.Enum(PRODUCTS),
            "group": pl.Int64,
            "letter": pl.UInt64,
        },
    )


def test_about_a_sixth_of_the_groups_is_kept_for_testing():
    sides = split.with_side(complaints(20_000))["side"]

    assert (sides == "test").mean() == pytest.approx(split.TEST_SHARE, abs=0.01)


def test_all_copies_are_on_one_side():
    copies = pl.concat([complaints(5, start=100 * n, group=n) for n in range(1, 200)])

    assert split.with_side(copies).group_by("group").agg(pl.col("side").n_unique())["side"].max() == 1


def test_nothing_in_the_test_sets_or_a_copy_of_it_is_in_the_training_pool():
    everything = split.with_side(
        pl.concat([complaints(4_000, product=p, start=1 + 10_000 * n) for n, p in enumerate(PRODUCTS)])
        .with_columns(group=pl.col("id") // 3)
    )  # fmt: skip
    pool, gold = split.pool(everything), split.gold(everything)
    held_out = split.held_out(everything, gold)

    trained = set(everything.filter(pl.col("id").is_in(pool.implode()))["group"])
    tested = set(everything.filter(pl.col("id").is_in(pl.concat([held_out, gold]).implode()))["group"])
    assert trained and tested
    assert not trained & tested
    assert not set(held_out) & set(gold)


def test_the_pool_is_even_across_products():
    big, small = complaints(9_000, start=1), complaints(50, product="card", start=10_001)
    everything = pl.concat([big, small]).with_columns(side=pl.lit("train"))

    chosen = everything.filter(pl.col("id").is_in(split.pool(everything).implode()))

    assert dict(chosen["product"].value_counts().iter_rows()) == {"mortgage": split.POOL_PER_MONTH, "card": 50}


def test_a_letter_sent_a_thousand_times_is_trained_on_a_few_times_a_month():
    everything = complaints(1_000, group=1, letter=7).with_columns(side=pl.lit("train"))

    assert len(split.pool(everything)) == split.MOST_COPIES


def test_different_letters_of_one_family_are_not_held_back():
    """The largest family is 29% of real credit reporting traffic. Counted as one letter, it was 2.5% of training."""
    family = complaints(500, group=1).with_columns(side=pl.lit("train"))
    others = complaints(500, start=1_000).with_columns(side=pl.lit("train"))

    chosen = split.pool(pl.concat([family, others]))

    assert (chosen < 1_000).mean() == pytest.approx(0.5, abs=0.07)


def test_the_held_out_set_has_each_letter_once_per_quarter():
    everything = complaints(1_000, group=1).with_columns(side=pl.lit("test"))

    assert len(split.held_out(everything, NONE)) == 1


def test_gold_is_500_even_across_products_and_half_from_before_the_replay():
    months = [date(2021, 1 + n, 1) for n in range(12)] + [date(2022 + n // 12, 1 + n % 12, 1) for n in range(48)]
    everything = pl.concat(
        complaints(20, product=p, received=m, start=1 + 100 * (len(PRODUCTS) * i + j))
        for i, m in enumerate(months)
        for j, p in enumerate(PRODUCTS)
    ).with_columns(side=pl.lit("test"))

    gold = everything.filter(pl.col("id").is_in(split.gold(everything).implode()))

    assert len(gold) == 500
    assert gold["product"].value_counts()["count"].is_between(55, 56).all()
    assert (gold["received"] < date(2022, 1, 1)).sum() == pytest.approx(250, abs=5)


def test_the_replay_keeps_the_real_mix_of_products():
    everything = pl.concat(
        [
            complaints(27_000, received=date(2023, 1, 9), start=1),
            complaints(3_000, received=date(2023, 1, 9), start=50_001, product="card"),
        ]
    )

    replay = everything.filter(pl.col("id").is_in(split.replay(everything).implode()))

    assert len(replay) == split.REPLAY_PER_MONTH
    assert (replay["product"] == "card").mean() == pytest.approx(0.1, abs=0.02)


def test_the_replay_has_only_replay_months():
    dates = [date(2021, 12, 31), date(2022, 1, 1), date(2026, 4, 30), date(2026, 5, 1)]
    everything = pl.concat([complaints(1, received=d, start=n) for n, d in enumerate(dates)])

    assert sorted(split.replay(everything)) == [1, 2]


def test_choices_do_not_depend_on_the_order_of_the_rows():
    everything = complaints(9_000).with_columns(side=pl.lit("train"))

    assert set(split.pool(everything)) == set(split.pool(everything.reverse()))


def test_a_product_with_few_complaints_still_gets_its_share_of_gold():
    everything = complaints(60, product="personal_loan").with_columns(side=pl.lit("test"))

    gold = split.gold(everything)

    assert len(gold) == 28  # 250 over nine products
    assert len(split.held_out(everything, gold)) == 60 - 28
