"""TF-IDF and logistic regression, with a confidence that means what it says.

A saved model is a list of words, arrays and settings. There is no pickle in it, so loading one can't run code.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.sparse import csr_matrix
from scipy.special import log_softmax, softmax
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

FEATURES = 100_000
# How far the recent share of each product moves an answer. 0 ignores it, 1 is the full correction. Picked on July to
# December 2021: on real traffic macro F1 went from 0.725 to 0.741, on an even mix from 0.798 to 0.792. At 0.5 the
# numbers were 0.744 and 0.770.
MIX_STRENGTH = 0.25
# Words of two letters or more. CFPB's XXXX masks and all numbers are left out: they say nothing about the product.
TOKEN = r"(?u)\b(?!x+\b)[a-z][a-z']+\b"


@dataclass(frozen=True)
class Answer:
    labels: list[str]
    confidence: np.ndarray
    chances: np.ndarray  # one row for each text, one column for each of the model's labels


class Classifier:
    def __init__(
        self, labels: list[str], words: list[str], idf: np.ndarray, weights: np.ndarray, bias: np.ndarray,
        temperature: float, tilt: np.ndarray,
    ) -> None:  # fmt: skip
        self.labels = labels
        self._words, self._idf, self._weights, self._bias = words, idf, weights, bias
        self._temperature, self._tilt = temperature, tilt
        self._vectorizer = _vectorizer(vocabulary=words)
        self._vectorizer.idf_ = idf

    def predict(self, texts: Sequence[str]) -> Answer:
        return self.predict_from(self.features(texts))

    def predict_from(self, features: csr_matrix) -> Answer:
        chances = softmax(self.scores(features) / self._temperature + self._tilt, axis=1)
        best = chances.argmax(axis=1)
        return Answer([self.labels[n] for n in best], chances[np.arange(len(best)), best], chances)

    def features(self, texts: Sequence[str]) -> csr_matrix:
        return self._vectorizer.transform(texts)

    def scores(self, features: csr_matrix) -> np.ndarray:
        return features @ self._weights.T + self._bias

    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        about = {"labels": self.labels, "temperature": self._temperature, "words": self._words}
        (folder / "model.json").write_text(json.dumps(about))
        np.savez_compressed(
            folder / "weights.npz", idf=self._idf, weights=self._weights, bias=self._bias, tilt=self._tilt
        )

    @classmethod
    def load(cls, folder: Path) -> "Classifier":
        about = json.loads((folder / "model.json").read_text())
        with np.load(folder / "weights.npz", allow_pickle=False) as arrays:
            return cls(about["labels"], about["words"], **arrays, temperature=about["temperature"])


def train(
    texts: Sequence[str], labels: Sequence[str], check_texts: Sequence[str], check_labels: Sequence[str],
    mix: Mapping[str, int] | None = None,
) -> Classifier:  # fmt: skip
    """Fit on the first pair. The second pair, which must hold no copies of the first, only sets the confidence.

    Training is even across products, but three in four real complaints are about credit reporting. `mix`, the real
    recent count of each product, corrects for that.
    """
    vectorizer = _vectorizer(max_features=FEATURES, min_df=2)
    counts = vectorizer.fit_transform(texts)
    fitted = fit(counts, labels)
    model = Classifier(
        labels=[str(c) for c in fitted.classes_],
        words=[str(w) for w in vectorizer.get_feature_names_out()],
        idf=vectorizer.idf_.astype(np.float32),
        weights=fitted.coef_.astype(np.float32),
        bias=fitted.intercept_.astype(np.float32),
        temperature=1.0,
        tilt=_tilt([str(c) for c in fitted.classes_], mix),
    )
    scores = model.scores(model.features(check_texts))
    model._temperature = _temperature(scores, [model.labels.index(x) for x in check_labels])
    return model


def fit(features: csr_matrix, labels: Sequence[str]) -> LogisticRegression:
    """Search until the best weights are found. A search that stops early ends somewhere else on every computer.

    32-bit numbers are too coarse for the last steps, and scikit-learn stops there without a warning.
    """
    return LogisticRegression(alpha=1 / 3, max_iter=2_000, tol=1e-4).fit(features.astype(np.float64), labels)


def _vectorizer(**settings) -> TfidfVectorizer:
    return TfidfVectorizer(token_pattern=TOKEN, ngram_range=(1, 2), sublinear_tf=True, dtype=np.float32, **settings)


def _tilt(labels: list[str], mix: Mapping[str, int] | None) -> np.ndarray:
    counts = np.array([mix.get(label, 0) + 1 if mix else 1 for label in labels], dtype=np.float32)
    return MIX_STRENGTH * np.log(counts / counts.sum())


def _temperature(scores: np.ndarray, truth: list[int]) -> float:
    """One number that spreads the scores out until the confidence matches how often the model is right."""
    rows = np.arange(len(truth))

    def loss(log_temperature: float) -> float:
        return -log_softmax(scores / np.exp(log_temperature), axis=1)[rows, truth].mean()

    return float(np.exp(minimize_scalar(loss, bounds=(-3, 3), method="bounded").x))
