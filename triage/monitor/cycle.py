"""Plays the retraining rules month by month, without a cluster."""

from collections.abc import Callable
from dataclasses import asdict
from datetime import date

import polars as pl

from triage.model.decide import THRESHOLD, Model
from triage.monitor.rules import WAIT, first_check, labeled, months_later, should_replace, verdict
from triage.monitor.watch import answer, macro_f1, read_month
from triage.release.gate import Check


def model_name(until: date) -> str:
    """Models are named after the last month they learned from."""
    return f"{months_later(until, -1):%Y-%m}"


def play(
    model: Model,
    until: date,
    *,
    last: date,
    even: pl.DataFrame,
    traffic: pl.DataFrame,
    train: Callable[[date], Model],
    judge: Callable[[Model, Model, date], list[Check]],
) -> tuple[list[dict], dict[str, pl.DataFrame]]:
    """What happened in each month up to `last`, and the answers by the model that was live on each day.

    `train` makes a model from the complaints before a day. `judge` is the gate, and gets the live model first.
    """
    live, since, months, parts = _Live(model, until, even, traffic), until, [], {"even": [], "traffic": []}
    today = next_try = first_check(until)
    while today <= last:
        reading = read_month(live.even, live.traffic, live.until, today)
        month = {"today": str(today), "live": live.name, **asdict(reading), "verdict": verdict(reading)}
        months.append(month)
        if month["verdict"] != "retrain" or today < next_try:
            today = months_later(today, 1)
            continue
        start, end = labeled(today)
        new = _Live(train(end), end, even, traffic)
        recent = pl.col("received").is_between(start, end, closed="left")
        scores = [macro_f1(one.even.filter(recent)) for one in (live, new)]
        blocked_by = [check.name for check in judge(live.model, new.model, end) if not check.passed]
        month |= {"new": new.name, "live_f1": scores[0], "new_f1": scores[1], "blocked_by": blocked_by}
        month["replaced"] = not blocked_by and should_replace(*scores)
        if month["replaced"]:
            served = pl.col("received").is_between(since, today, closed="left")
            parts["even"].append(live.even.filter(served))
            parts["traffic"].append(live.traffic.filter(served))
            live, since, today = new, today, first_check(end)
            next_try = today
        else:
            next_try, today = months_later(today, WAIT), months_later(today, 1)
    parts["even"].append(live.even.filter(pl.col("received") >= since))
    parts["traffic"].append(live.traffic.filter(pl.col("received") >= since))
    return months, {name: pl.concat(tables) for name, tables in parts.items()}


class _Live:
    def __init__(self, model: Model, until: date, even: pl.DataFrame, traffic: pl.DataFrame) -> None:
        self.model, self.until, self.name = model, until, model_name(until)
        self.even = answer(model, THRESHOLD, even.filter(pl.col("received") >= months_later(until, -12)))
        self.traffic = answer(model, THRESHOLD, traffic.filter(pl.col("received") >= until))
