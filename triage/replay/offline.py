"""Replays the years without a cluster: how fast does a model age, and does retraining help?"""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date

import polars as pl

from triage.model.build import train_model
from triage.model.decide import THRESHOLD, Model
from triage.model.training import recent_mix, training_rows
from triage.replay.curve import by_period


@dataclass(frozen=True)
class Plan:
    """A model trained on complaints received from `since` up to but not including `until`."""

    name: str
    since: date
    until: date


def offline(
    pool: pl.DataFrame, monthly: pl.DataFrame, tests: dict[str, pl.DataFrame], plans: list[Plan], workers: int = 1
) -> list[dict]:
    """Each model's quality in every quarter after its training ended. Each worker needs about 1 GB of memory."""
    jobs = [
        (
            plan,
            training_rows(pool, since=plan.since, until=plan.until),
            recent_mix(monthly, until=plan.until),
            {name: test.filter(pl.col("received") >= plan.until) for name, test in tests.items()},
        )
        for plan in plans
    ]
    if workers == 1:
        return [_run(*job) for job in jobs]
    with ProcessPoolExecutor(workers) as processes:
        return list(processes.map(_run, *zip(*jobs, strict=True)))


def _run(
    plan: Plan, rows: tuple[pl.DataFrame, pl.DataFrame], mix: dict[str, int], tests: dict[str, pl.DataFrame]
) -> dict:
    fit, check = rows
    model = train_model(fit, check, mix)
    about = {"name": plan.name, "since": str(plan.since), "until": str(plan.until), "trained_on": len(fit)}
    return about | {name: _score(model, test.sort("received", "id")) for name, test in tests.items()}


def _score(model: Model, test: pl.DataFrame) -> list[dict]:
    decisions = model.decide(test["text"], THRESHOLD)
    periods = by_period(test, [d.product for d in decisions], "1q")
    rest = (
        test.select(
            start=pl.col("received").dt.truncate("1q"),
            accuracy=pl.Series([d.product for d in decisions]) == test["product"].cast(pl.String),
            issue_right=pl.Series([d.issue for d in decisions]) == test["issue"],
            confidence=pl.Series([d.confidence for d in decisions]),
            to_person=pl.Series([d.to_person for d in decisions]),
        )
        .group_by("start")
        .mean()
        .sort("start")
        .drop("start")
    )
    return [period | more for period, more in zip(periods, rest.iter_rows(named=True), strict=True)]
