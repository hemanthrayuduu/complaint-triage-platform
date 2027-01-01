"""What happens on the first day of a month: check the live model, and try a new one when it is needed."""

from dataclasses import asdict
from datetime import date

import polars as pl

from triage.model.decide import THRESHOLD, Model
from triage.monitor.rules import WAIT, first_check, labeled, months_later, should_replace, verdict
from triage.monitor.watch import answer, macro_f1, read_month
from triage.monitor.workshop import Workshop, model_name


class Live:
    """A model and its answers from a year before its training ended."""

    def __init__(self, model: Model, until: date, even: pl.DataFrame, traffic: pl.DataFrame) -> None:
        self.model, self.until, self.name = model, until, model_name(until)
        self.even = answer(model, THRESHOLD, even.filter(pl.col("received") >= months_later(until, -12)))
        self.traffic = answer(model, THRESHOLD, traffic.filter(pl.col("received") >= until))


def check(live: Live, today: date) -> dict:
    reading = read_month(live.even, live.traffic, live.until, today)
    return {"today": str(today), "live": live.name, **asdict(reading), "verdict": verdict(reading)}


def attempt(live: Live, today: date, even: pl.DataFrame, traffic: pl.DataFrame, shop: Workshop) -> tuple[dict, Live]:
    """Train a new model on everything with a label, and say whether it may replace the live one."""
    start, end = labeled(today)
    new = Live(shop.train(end), end, even, traffic)
    recent = pl.col("received").is_between(start, end, closed="left")
    scores = [macro_f1(one.even.filter(recent)) for one in (live, new)]
    blocked_by = [check.name for check in shop.judge(live.model, new.model, end) if not check.passed]
    found = {"new": new.name, "live_f1": scores[0], "new_f1": scores[1], "blocked_by": blocked_by}
    return found | {"replaced": not blocked_by and should_replace(*scores)}, new


def play(
    model: Model, until: date, *, last: date, even: pl.DataFrame, traffic: pl.DataFrame, shop: Workshop
) -> tuple[list[dict], dict[str, pl.DataFrame]]:
    """What happened in each month up to `last`, and the answers by the model that was live on each day.

    There is no cluster here, so the canary is not part of it.
    """
    live, since, months, parts = Live(model, until, even, traffic), until, [], {"even": [], "traffic": []}
    today = next_try = first_check(until)
    while today <= last:
        months.append(month := check(live, today))
        if month["verdict"] != "retrain" or today < next_try:
            today = months_later(today, 1)
            continue
        found, new = attempt(live, today, even, traffic, shop)
        month |= found
        if found["replaced"]:
            served = pl.col("received").is_between(since, today, closed="left")
            parts["even"].append(live.even.filter(served))
            parts["traffic"].append(live.traffic.filter(served))
            live, since, today = new, today, first_check(new.until)
            next_try = today
        else:
            next_try, today = months_later(today, WAIT), months_later(today, 1)
    parts["even"].append(live.even.filter(pl.col("received") >= since))
    parts["traffic"].append(live.traffic.filter(pl.col("received") >= since))
    return months, {name: pl.concat(tables) for name, tables in parts.items()}
