"""Measures how often a new release should agree with the live one, before it gets any traffic."""

from collections.abc import Sequence

import numpy as np

from triage.model.decide import Model
from triage.release.release import Expected


def expected(against: str, live: tuple[Model, float], new: tuple[Model, float], texts: Sequence[str]) -> Expected:
    """`live` and `new` are each a model and its threshold. `texts` have to be real traffic neither model learned from.

    A good new model differs from the live one, so a fixed limit on agreement would roll it back for being better.
    """
    pairs = list(zip(*(model.decide(texts, threshold) for model, threshold in (live, new)), strict=True))
    return Expected(
        against,
        same_product=round(float(np.mean([a.product == b.product for a, b in pairs])), 3),
        same_to_person=round(float(np.mean([a.to_person == b.to_person for a, b in pairs])), 3),
    )
