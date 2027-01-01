"""`models.yaml` lists every model a release may use, and the complaints each one learns from.

A model is not stored anywhere for good: the data is fixed by `dvc.lock`, so any computer can train it again.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
import yaml

PLANTS = ("shuffled-labels", "one-product")


@dataclass(frozen=True)
class Recipe:
    since: date
    until: date  # the first day it does not learn from
    plant: str | None = None  # a mistake made on purpose, to test the gate


def recipes(path: Path = Path("models.yaml")) -> dict[str, Recipe]:
    found = {name: Recipe(**recipe) for name, recipe in yaml.safe_load(path.read_text()).items()}
    for name, recipe in found.items():
        if recipe.plant and recipe.plant not in PLANTS:
            raise ValueError(f"Model {name} has an unknown plant, {recipe.plant!r}")
    return found


def plant(rows: pl.DataFrame, name: str) -> pl.DataFrame:
    """Spoil the training rows the way a bug in the data build could."""
    if name == "shuffled-labels":
        places = np.random.default_rng(0).permutation(len(rows))
        return rows.with_columns(rows.select("product", "issue")[places])
    place = pl.int_range(pl.len()).over("product")
    return rows.filter((pl.col("product") == "credit_reporting") | (place % 100 == 0))
