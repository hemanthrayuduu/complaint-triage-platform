"""Chooses which complaints a model learns from."""

from datetime import date

import polars as pl

from triage.data.split import REPLAY_START, order

CHECK_SHARE = 0.1
OLD_SHARE = 0.2
MOST = 20_000  # for each product


def training_rows(
    pool: pl.DataFrame, *, since: date, until: date, most: int = MOST
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The rows to fit on and the rows that set the confidence, received from `since` up to but not including `until`.

    A model that starts after the first training years also gets a fixed fifth of those years.
    """
    recent = pl.col("received").is_between(since, until, closed="left")
    old = (pl.col("received") < min(since, REPLAY_START)) & (order(pool["group"], "old") < OLD_SHARE)
    # Recent ones go first, so the limit cuts old ones before it cuts new ones.
    rows = (
        pool.with_columns(recent=recent, order=order(pool["id"], "training"))
        .filter(recent | old)
        .sort(pl.col("recent").not_(), "order")
        .filter(pl.int_range(pl.len()).over("product") < most)
        .drop("recent", "order")
        .sort("id")
    )
    check = order(rows["group"], "check") < CHECK_SHARE
    return rows.filter(~check), rows.filter(check)


def recent_mix(monthly: pl.DataFrame, *, until: date) -> dict[str, int]:
    """How many complaints each product really had in the twelve months before `until`."""
    year = monthly.filter(pl.col("month").is_between(until.replace(year=until.year - 1), until, closed="left"))
    return dict(year.group_by(pl.col("product").cast(pl.String)).agg(pl.col("count").sum()).sort("product").iter_rows())
