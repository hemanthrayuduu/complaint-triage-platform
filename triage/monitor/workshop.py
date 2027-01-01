"""Trains new models and judges them, with the same recipe and the same gate as every other release."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl

from triage.labels.store import Labels
from triage.model.build import train_model
from triage.model.decide import THRESHOLD, Model
from triage.model.training import recent_mix, training_rows
from triage.monitor.rules import LEARN_FROM, months_later
from triage.release.gate import Check, checks, known_before, measure


def model_name(until: date) -> str:
    """Models are named after the last month they learned from."""
    return f"{months_later(until, -1):%Y-%m}"


@dataclass(frozen=True)
class Workshop:
    sets: Path
    models: Path
    labels: Path
    say: Callable[[str], None] = print

    def train(self, until: date) -> Model:
        """A model that learned from the months before `until`. It is trained only once."""
        folder = self.models / model_name(until)
        if not folder.exists():
            pool = pl.read_parquet(self.sets / "pool.parquet")
            fit, check = training_rows(pool, since=months_later(until, -LEARN_FROM), until=until)
            self.say(f"Training {folder} on {len(fit)} complaints.")
            part = folder.with_name(f"{folder.name}.part")
            mix = recent_mix(pl.read_parquet(self.sets / "monthly.parquet"), until=until)
            train_model(fit, check, mix).save(part)
            part.rename(folder)
        return Model.load(folder)

    def judge(self, live: Model, new: Model, until: date) -> list[Check]:
        """The gate."""
        risky = [id for id, label in Labels(self.labels).all().items() if label.risky]
        rows, risky_texts = known_before(until, self.sets, risky)
        return checks(*(measure(m, THRESHOLD, rows["text"], rows["product"], risky_texts) for m in (live, new)))
