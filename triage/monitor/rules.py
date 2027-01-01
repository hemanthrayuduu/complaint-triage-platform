"""When is the live model replaced? `docs/RETRAINING.md` explains each number. All were set before the first run."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np

MONTHS = 3  # how many months are judged together
LABELS_LATE = 1  # months until the right product of a complaint is known
MOST_F1_LOST = 0.03  # compared with the release's own score in the gate
CHANGED = 0.1  # above this a stability index counts as a change
LEAST_GAIN = 0.01  # a new model has to beat the live one by this much
LEARN_FROM = 18  # months of labeled complaints for a new model
WAIT = 3  # months until the next try after a new model was not good enough


@dataclass(frozen=True)
class Reading:
    f1: float  # on an even sample of the newest labeled months
    gate_f1: float  # the same release on the year before its training ended
    mix_change: float  # how far the predicted products of real traffic moved since the release went live
    sure_change: float  # the same for how sure the model is


def verdict(reading: Reading) -> str:
    """Retraining helps when the world changed. If only the score fell, something else broke, and a person looks."""
    if reading.f1 > reading.gate_f1 - MOST_F1_LOST:
        return "fine"
    return "retrain" if max(reading.mix_change, reading.sure_change) > CHANGED else "tell a person"


def should_replace(live_f1: float, new_f1: float) -> bool:
    return new_f1 >= live_f1 + LEAST_GAIN


def labeled(today: date) -> tuple[date, date]:
    """The newest months with labels: from the first day up to but not including the second."""
    return months_later(today, -LABELS_LATE - MONTHS), months_later(today, -LABELS_LATE)


def newest(today: date) -> tuple[date, date]:
    """The newest months of traffic. They need no labels."""
    return months_later(today, -MONTHS), today


def first_check(until: date) -> date:
    """The first day when all judged months came after the training, which ended on `until`."""
    return months_later(until, LABELS_LATE + MONTHS)


def months_later(day: date, months: int) -> date:
    years, month = divmod(day.month - 1 + months, 12)
    return date(day.year + years, month + 1, 1)


def psi(before: Sequence[int], now: Sequence[int]) -> float:
    """The population stability index of two lists of counts. 0 is no change; over 0.1 is usually called a change."""
    a, b = (np.maximum(np.asarray(counts) / np.sum(counts), 1e-4) for counts in (before, now))
    return float(np.sum((b - a) * np.log(b / a)))
