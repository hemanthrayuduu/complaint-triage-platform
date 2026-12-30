"""F1, worked out by hand so that every place in the project counts the same way."""

from collections import Counter
from collections.abc import Sequence


def f1_by_label(truth: Sequence[str], answers: Sequence[str]) -> dict[str, float]:
    """F1 for every label that occurs in the truth."""
    right = Counter(t for t, a in zip(truth, answers, strict=True) if t == a)
    real, guessed = Counter(truth), Counter(answers)
    return {label: 2 * right[label] / (real[label] + guessed[label]) for label in sorted(real)}


def macro_f1(truth: Sequence[str], answers: Sequence[str]) -> float:
    """The plain average over labels, so a rare product counts as much as credit reporting."""
    found = f1_by_label(truth, answers)
    return sum(found.values()) / len(found)
