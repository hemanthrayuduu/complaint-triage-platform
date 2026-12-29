"""Decides which complaints are trained on, tested on and replayed.

Every choice is made by hashing ids, never by a random generator, so it is the same on every machine and does not
change when other complaints are added.
"""

from datetime import date

import numpy as np
import polars as pl

from triage.data.duplicates import mix
from triage.data.products import PRODUCTS

TRAIN_START = date(2019, 1, 1)
REPLAY_START = date(2022, 1, 1)
REPLAY_END = date(2026, 5, 1)  # the first day after the replay
GOLD_START = date(2021, 1, 1)
GOLD_END = date(2026, 1, 1)

TEST_SHARE = 0.15
POOL_PER_MONTH = 600  # for each product
MOST_COPIES = 3  # of one letter (the same opening words) in one month of the pool
HELD_OUT_PER_QUARTER = 250  # for each product
GOLD = 500
REPLAY_PER_MONTH = 3_000


def with_side(complaints: pl.DataFrame) -> pl.DataFrame:
    """Put every group of copies on the training side or the test side, for good."""
    test = order(complaints["group"], "side") < TEST_SHARE
    return complaints.with_columns(side=pl.when(test).then(pl.lit("test")).otherwise(pl.lit("train")))


def pool(complaints: pl.DataFrame) -> pl.Series:
    """What any model may be trained on: even across products, month by month."""
    month = pl.col("received").dt.truncate("1mo")
    return _first(
        _between(complaints, TRAIN_START, REPLAY_END).filter(pl.col("side") == "train").with_columns(period=month),
        name="pool", per=["product", "period"], most=POOL_PER_MONTH, copies=MOST_COPIES, alike="letter",
    )["id"]  # fmt: skip


def gold(complaints: pl.DataFrame) -> pl.Series:
    """The 500 to label by hand: half from the year before the replay, half from the four years after it starts.

    Chosen before the large test set, which would otherwise use up the products with few complaints.
    """
    left = _between(complaints, GOLD_START, GOLD_END).filter(pl.col("side") == "test")
    ranked = (
        left.with_columns(order=order(left["id"], "gold"), year=pl.col("received").dt.year())
        .sort("order")
        .unique("group", keep="first", maintain_order=True)
        .with_columns(place=pl.int_range(pl.len()).over("product", "year"))
        .sort("place", "order")  # so a product's share is spread over the years
    )
    half, chosen = GOLD // 2, []
    each, extra = divmod(half, len(PRODUCTS))
    for early in (True, False):
        era = ranked.filter((pl.col("received") < REPLAY_START) == early)
        for n, product in enumerate(PRODUCTS if early else reversed(PRODUCTS)):
            chosen.append(era.filter(pl.col("product") == product).head(each + (n < extra))["id"])
    return pl.concat(chosen)


def held_out(complaints: pl.DataFrame, gold: pl.Series) -> pl.Series:
    """The large test set, with CFPB's own labels. Each letter counts once in a quarter."""
    quarter = pl.col("received").dt.truncate("1q")
    free = (pl.col("side") == "test") & ~pl.col("id").is_in(gold.implode())
    return _first(
        _between(complaints, GOLD_START, REPLAY_END).filter(free).with_columns(period=quarter),
        name="held out", per=["product", "period"], most=HELD_OUT_PER_QUARTER, copies=1, alike="group",
    )["id"]  # fmt: skip


def replay(complaints: pl.DataFrame) -> pl.Series:
    """The live traffic: a plain sample of each month, copies and all."""
    month = pl.col("received").dt.truncate("1mo")
    return _first(
        _between(complaints, REPLAY_START, REPLAY_END).with_columns(period=month),
        name="replay", per=["period"], most=REPLAY_PER_MONTH,
    )["id"]  # fmt: skip


def _between(complaints: pl.DataFrame, start: date, end: date) -> pl.DataFrame:
    return complaints.filter(pl.col("received").is_between(start, end, closed="left"))


def _first(
    rows: pl.DataFrame, *, name: str, per: list[str], most: int, copies: int | None = None, alike: str = ""
) -> pl.DataFrame:
    """The first `most` of each kind in hash order. Of rows with the same value in `alike`, at most `copies`."""
    rows = rows.with_columns(order=order(rows["id"], name)).sort("order")
    if copies:
        rows = rows.filter(pl.int_range(pl.len()).over(*per, alike) < copies)
    return rows.filter(pl.int_range(pl.len()).over(per) < most)


def order(ids: pl.Series, name: str) -> pl.Series:
    """A number from 0 to 1 for each id, different for each name."""
    salt = np.frombuffer(name.encode().ljust(8, b"-")[:8], dtype=np.uint64)
    mixed = mix(mix(ids.to_numpy().astype(np.uint64)) ^ salt)
    return pl.Series(mixed >> np.uint64(11)).cast(pl.Float64) / 2**53
