"""Keeps labels in a small CSV file that is committed. It holds ids and answers, never complaint text."""

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from triage.data.products import PRODUCTS

FIELDS = ("id", "product", "risky", "blind")
WANTED = 200  # The page shows them in random order, so the first ones are a fair part of all 500.


@dataclass(frozen=True)
class Label:
    id: int
    product: str | None  # None when the text does not say
    risky: bool
    blind: bool = False  # answered without seeing a suggestion


class Labels:
    def __init__(self, path: Path) -> None:
        self._path = path

    def all(self) -> dict[int, Label]:
        if not self._path.exists():
            return {}
        with self._path.open(newline="") as file:
            rows = [
                Label(int(r["id"]), r["product"] or None, r["risky"] == "yes", r["blind"] == "yes")
                for r in csv.DictReader(file)
            ]
        return {row.id: row for row in rows}

    def put(self, label: Label) -> None:
        if label.product is not None and label.product not in PRODUCTS:
            raise ValueError(f"{label.product!r} is not a product")
        self._write(self.all() | {label.id: label})

    def remove(self, id: int) -> None:
        self._write({k: v for k, v in self.all().items() if k != id})

    def _write(self, labels: dict[int, Label]) -> None:
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(FIELDS)
        for id in sorted(labels):
            label = labels[id]
            writer.writerow([id, label.product or "", *("yes" if x else "no" for x in (label.risky, label.blind))])
        part = self._path.with_suffix(".part")
        part.write_text(out.getvalue())
        part.replace(self._path)


def agreement(given: dict[int, Label], suggested: dict[int, Label]) -> dict[str, int]:
    """How often a person and the AI said the same, where the person had not seen what the AI said."""
    pairs = [(mine, suggested[id]) for id, mine in given.items() if mine.blind and id in suggested]
    return {
        "compared": len(pairs),
        "same_product": sum(mine.product == ai.product for mine, ai in pairs),
        "same_risky": sum(mine.risky == ai.risky for mine, ai in pairs),
        "missed_risky": sum(mine.risky and not ai.risky for mine, ai in pairs),
    }
