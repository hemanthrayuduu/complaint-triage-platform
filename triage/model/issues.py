"""Finds the issue within a product. It helps the reader of a complaint and is not part of the release gate."""

import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression

FEATURES = 30_000
FEWEST = 50  # complaints needed to learn an issue


class Issues:
    def __init__(
        self, products: list[str], names: list[str], columns: np.ndarray, weights: np.ndarray, bias: np.ndarray
    ) -> None:
        """`products` says which product each issue in `names` belongs to."""
        self.products, self.names = products, names
        self._columns, self._weights, self._bias = columns, weights, bias

    def predict(self, features: csr_matrix, products: Sequence[str]) -> list[str]:
        """The likeliest issue of each complaint's product."""
        scores = features[:, self._columns] @ self._weights.T + self._bias
        allowed = np.array(self.products)[None, :] == np.array(products)[:, None]
        return [self.names[n] for n in np.where(allowed, scores, -np.inf).argmax(axis=1)]

    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "issues.json").write_text(json.dumps({"products": self.products, "names": self.names}))
        half = self._weights.astype(np.float16)
        np.savez_compressed(folder / "issues.npz", columns=self._columns, weights=half, bias=self._bias)

    @classmethod
    def load(cls, folder: Path) -> "Issues":
        about = json.loads((folder / "issues.json").read_text())
        with np.load(folder / "issues.npz", allow_pickle=False) as arrays:
            return cls(
                about["products"], about["names"], arrays["columns"], arrays["weights"].astype(np.float32),
                arrays["bias"],
            )  # fmt: skip


def train_issues(features: csr_matrix, products: Sequence[str], issues: Sequence[str]) -> Issues:
    products, issues = np.array(products), np.array(issues)
    used = np.asarray((features > 0).sum(axis=0)).ravel()
    columns = np.sort(np.argsort(-used, kind="stable")[:FEATURES])
    features = features[:, columns]
    owners, names, weights, bias = [], [], [], []
    for product in sorted(set(products)):
        counts = Counter(issues[products == product])
        kept = sorted(name for name, count in counts.items() if count >= FEWEST) or [counts.most_common(1)[0][0]]
        rows = np.flatnonzero((products == product) & np.isin(issues, kept))
        if len(kept) == 1:
            weight, start = np.zeros((1, len(columns))), np.zeros(1)
        else:
            fitted = LogisticRegression(alpha=1 / 3, max_iter=300, tol=1e-3).fit(features[rows], issues[rows])
            kept, weight, start = list(fitted.classes_), fitted.coef_, fitted.intercept_
            if len(kept) == 2:  # one row stands for both
                weight, start = np.vstack([-weight, weight]) / 2, np.concatenate([-start, start]) / 2
        owners += [str(product)] * len(kept)
        names += [str(name) for name in kept]
        weights.append(weight)
        bias.append(start)
    weights = np.vstack(weights).astype(np.float16).astype(np.float32)  # as it will be after saving
    return Issues(owners, names, columns, weights, np.concatenate(bias).astype(np.float32))
