"""Everything the service answers for one complaint: product, issue, how sure, and whether a person must read it."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from triage.model.classifier import Classifier
from triage.model.issues import Issues
from triage.model.risk import reasons

# Below this the model is more likely wrong than right.
THRESHOLD = 0.5


@dataclass(frozen=True)
class Decision:
    product: str
    issue: str
    confidence: float
    reasons: list[str]  # why a person must read it

    @property
    def to_person(self) -> bool:
        return bool(self.reasons)


class Model:
    def __init__(self, products: Classifier, issues: Issues) -> None:
        self._products, self._issues = products, issues

    def decide(self, texts: Sequence[str], threshold: float) -> list[Decision]:
        """Below `threshold` the model is not sure enough to go without a person."""
        features = self._products.features(texts)
        answer = self._products.predict_from(features)
        issues = self._issues.predict(features, answer.labels)
        return [
            Decision(product, issue, float(sure), reasons(text) + (["not sure"] if sure < threshold else []))
            for text, product, issue, sure in zip(texts, answer.labels, issues, answer.confidence, strict=True)
        ]

    def save(self, folder: Path) -> None:
        self._products.save(folder)
        self._issues.save(folder)

    @classmethod
    def load(cls, folder: Path) -> "Model":
        return cls(Classifier.load(folder), Issues.load(folder))
