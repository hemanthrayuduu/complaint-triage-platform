"""Compares a new release with the live one on complaints with known answers. A worse one never reaches the canary.

`docs/GATE.md` says where the limits come from. All but the risky one were set before the first release was judged.
"""

import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

from triage.model.decide import Model
from triage.model.scores import f1_by_label

MOST_F1_LOST = 0.01
MOST_F1_LOST_BY_A_PRODUCT = 0.03
MOST_WRONG_UNSEEN_ADDED = 0.01
MOST_RISKY_UNSEEN_ADDED = 3
MOST_MS = 100  # The canary has the same limit.
TIMED = 300  # complaints answered one at a time to measure the speed


@dataclass(frozen=True)
class Answer:
    product: str
    to_person: bool


@dataclass(frozen=True)
class Scores:
    macro_f1: float
    f1: dict[str, float]
    wrong_unseen: float  # share of complaints with a wrong product that no person reads
    slow_ms: float  # 95% of answers are faster than this
    risky: int  # complaints labeled as risky; 0 when the labels are not there
    risky_unseen: int  # those of them that no person would read


@dataclass(frozen=True)
class Check:
    name: str
    live: str
    new: str
    needed: str
    passed: bool


def live_before(name: str, folder: Path) -> str:
    """The newest release in `folder` that is older than `name`. Its number is what comes before a dash."""
    older = [path.stem for path in folder.glob("[0-9]*.yaml") if path.stem < name.split("-")[0]]
    if not older:
        raise ValueError(f"{name} is the first release, so there is nothing to compare it with")
    return max(older)


def known_before(until: date, sets: Path, risky: Sequence[int]) -> tuple[pl.DataFrame, pl.Series]:
    """The complaints to judge on, and the texts of the ones with an id in `risky`.

    Only what was received before the newer model was trained: the later ones are not known yet.
    """
    year = pl.col("received").is_between(until.replace(year=until.year - 1), until, closed="left")
    gold = pl.read_parquet(sets / "gold.parquet").filter(pl.col("received") < until)
    rows = pl.read_parquet(sets / "held_out.parquet").filter(year)
    return rows, gold.filter(pl.col("id").is_in(list(risky)))["text"]


def measure(model: Model, threshold: float, texts: Sequence[str], truth: Sequence[str], risky: Sequence[str]) -> Scores:
    """`risky` are the texts of the complaints labeled as risky."""
    seconds = []
    for text in texts[:TIMED]:
        begin = time.perf_counter()
        model.decide([text], threshold)
        seconds.append(time.perf_counter() - begin)
    answers, on_risky = (
        [Answer(decision.product, decision.to_person) for decision in model.decide(some, threshold)]
        if len(some)
        else []
        for some in (texts, risky)
    )
    return score(truth, answers, slow_ms=1000 * float(np.percentile(seconds, 95)), risky=on_risky)


def score(truth: Sequence[str], answers: Sequence[Answer], *, slow_ms: float, risky: Sequence[Answer] = ()) -> Scores:
    """`truth` are CFPB's products. `risky` are the answers to the complaints labeled as risky."""
    f1 = f1_by_label(truth, [answer.product for answer in answers])
    wrong_unseen = sum(a.product != t and not a.to_person for t, a in zip(truth, answers, strict=True))
    return Scores(
        macro_f1=sum(f1.values()) / len(f1),
        f1=f1,
        wrong_unseen=wrong_unseen / len(truth),
        slow_ms=slow_ms,
        risky=len(risky),
        risky_unseen=sum(not answer.to_person for answer in risky),
    )


def checks(live: Scores, new: Scores) -> list[Check]:
    found = [_f1("F1, average of the products", live.macro_f1, new.macro_f1, MOST_F1_LOST)]
    found += [_f1(f"F1, {name}", live.f1[name], new.f1[name], MOST_F1_LOST_BY_A_PRODUCT) for name in live.f1]
    most = live.wrong_unseen + MOST_WRONG_UNSEEN_ADDED
    found.append(
        Check(
            "Wrong product and no person reads it",
            f"{live.wrong_unseen:.1%}",
            f"{new.wrong_unseen:.1%}",
            f"at most {most:.1%}",
            new.wrong_unseen <= most,
        )
    )
    if new.risky:
        found.append(
            Check(
                "Risky and no person reads it",
                f"{live.risky_unseen} of {live.risky}",
                f"{new.risky_unseen} of {new.risky}",
                f"at most {live.risky_unseen + MOST_RISKY_UNSEEN_ADDED}",
                new.risky_unseen <= live.risky_unseen + MOST_RISKY_UNSEEN_ADDED,
            )
        )
    found.append(
        Check(
            "Slowest 5% of answers",
            f"{live.slow_ms:.0f} ms",
            f"{new.slow_ms:.0f} ms",
            f"at most {MOST_MS} ms",
            new.slow_ms <= MOST_MS,
        )
    )
    return found


def _f1(name: str, live: float, new: float, most_lost: float) -> Check:
    return Check(name, f"{live:.3f}", f"{new:.3f}", f"at least {live - most_lost:.3f}", new >= live - most_lost)


def table(new: str, live: str, found: list[Check]) -> str:
    passed = all(check.passed for check in found)
    lines = [
        f"**Release {new} {'may go to the canary' if passed else 'is blocked'}.** Compared with {live}, the live one.",
        "",
        f"| Check | {live} | {new} | Needed | Passed |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines += [f"| {c.name} | {c.live} | {c.new} | {c.needed} | {'yes' if c.passed else '**no**'} |" for c in found]
    return "\n".join(lines)
