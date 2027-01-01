"""Reads how the live release is doing from its answers."""

from datetime import date

import numpy as np
import polars as pl

from triage.model.decide import Model
from triage.model.scores import f1_by_label
from triage.monitor.rules import MONTHS, Reading, first_check, labeled, months_later, newest, psi

SURE = np.linspace(0, 1, 11)  # the groups in which the confidence is counted


def answer(model: Model, threshold: float, rows: pl.DataFrame) -> pl.DataFrame:
    """What the model says about each complaint, next to CFPB's product."""
    found = model.decide(rows["text"], threshold)
    return rows.select("received", pl.col("product").cast(pl.String)).with_columns(
        answer=pl.Series([d.product for d in found], dtype=pl.String),
        sure=pl.Series([d.confidence for d in found], dtype=pl.Float64),
        to_person=pl.Series([d.to_person for d in found], dtype=pl.Boolean),
    )


def read_month(even: pl.DataFrame, traffic: pl.DataFrame, until: date, today: date) -> Reading:
    """`even` are answers on the sample with the same number of each product, `traffic` those on real traffic.

    The release learned from complaints before `until`. Nothing that is unknown on `today` is used.
    """
    if today < first_check(until):
        raise ValueError(f"The first check is on {first_check(until)}, when enough labeled months have passed")
    first, last = _between(traffic, until, months_later(until, MONTHS)), _between(traffic, *newest(today))
    products = sorted(set(first["answer"]) | set(last["answer"]))
    return Reading(
        f1=macro_f1(_between(even, *labeled(today))),
        gate_f1=macro_f1(_between(even, months_later(until, -12), until)),
        mix_change=psi(*([part["answer"].eq(name).sum() for name in products] for part in (first, last))),
        sure_change=psi(*(np.histogram(part["sure"], SURE)[0] for part in (first, last))),
    )


def macro_f1(rows: pl.DataFrame) -> float:
    f1 = f1_by_label(rows["product"].to_list(), rows["answer"].to_list())
    return sum(f1.values()) / len(f1)


def _between(rows: pl.DataFrame, since: date, until: date) -> pl.DataFrame:
    return rows.filter(pl.col("received").is_between(since, until, closed="left"))
