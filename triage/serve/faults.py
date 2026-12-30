"""Bugs planted on purpose, to test that the canary catches them. A normal release has none."""

import random
import time
from collections.abc import Callable

from triage.model.decide import Decision

Decide = Callable[[str], Decision]


def _short_text(decide: Decide, text: str) -> Decision:
    return decide(text[:200])


def _slow(decide: Decide, text: str) -> Decision:
    time.sleep(0.3)
    return decide(text)


def _errors(decide: Decide, text: str) -> Decision:
    if random.random() < 0.1:
        raise RuntimeError("planted error")
    return decide(text)


FAULTS = {"short-text": _short_text, "slow": _slow, "errors": _errors}


def plant(fault: str | None, decide: Decide) -> Decide:
    if not fault:
        return decide
    if fault not in FAULTS:
        raise ValueError(f"There is no fault called {fault!r}. Known: {', '.join(FAULTS)}.")
    return lambda text: FAULTS[fault](decide, text)
