"""How often would the canary be right? Plays its agreement checks many times on complaints both releases answered."""

from collections import Counter

import numpy as np

from triage.release.manifest import STEPS, least
from triage.release.release import Expected

WINDOW = 6_000  # The canary sees part of the traffic of a few minutes, not of the whole year.


def simulate(same_product: np.ndarray, same_to_person: np.ndarray, expected: Expected, rounds: int = 2_000) -> dict:
    """The arrays say for each complaint, in date order, whether the new release answered like the live one."""
    random = np.random.default_rng(0)
    ends = Counter(_one(random, same_product, same_to_person, expected) for _ in range(rounds))
    return {end: count / rounds for end, count in sorted(ends.items())}


def _one(random: np.random.Generator, same_product: np.ndarray, same_to_person: np.ndarray, expected: Expected) -> str:
    start = random.integers(0, len(same_product) - WINDOW + 1)
    seen = start + random.permutation(WINDOW)[: STEPS[-1][1]]
    for share, complaints in STEPS:
        first = seen[:complaints]
        if same_product[first].mean() < least(expected.same_product, complaints):
            return f"rolled back at {share}%"
        if same_to_person[first].mean() < least(expected.same_to_person, complaints):
            return f"rolled back at {share}%"
    return "live"
