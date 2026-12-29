"""Trains everything one model bundle holds."""

import polars as pl

from triage.model.classifier import train
from triage.model.decide import Model
from triage.model.issues import train_issues


def train_model(fit: pl.DataFrame, check: pl.DataFrame, mix: dict[str, int]) -> Model:
    """`fit` and `check` come from `training_rows`, `mix` from `recent_mix`."""
    classifier = train(fit["text"], fit["product"], check["text"], check["product"], mix)
    return Model(classifier, train_issues(classifier.features(fit["text"]), fit["product"], fit["issue"]))
