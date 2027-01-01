"""How often would luck alone start a retraining? Run it with `uv run python scripts/retraining_luck.py`.

It uses only the year before each release's training ended, so it says nothing about the years the replay is about.
The result was saved before the first replay of the retraining rules.
"""

import json
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

from triage.model.decide import THRESHOLD, Model
from triage.model.recipes import recipes
from triage.monitor.rules import CHANGED, LEAST_GAIN, MOST_F1_LOST, months_later, psi
from triage.monitor.watch import SURE, answer, macro_f1

ROUNDS = 400
TRAFFIC = 9_000  # three months of the replay
SETS = Path("data/sets")


def main() -> None:
    random, report = np.random.default_rng(0), {}
    even = pl.read_parquet(SETS / "held_out.parquet")
    for name in ("2021-12", "2025-03"):
        until = recipes()[name].until
        year = even.filter(pl.col("received").is_between(months_later(until, -12), until, closed="left"))
        found = answer(Model.load(Path("models") / name), THRESHOLD, year)
        size, whole = len(found) // 4, macro_f1(found)
        lost = np.array([whole - macro_f1(found[random.integers(0, len(found), size)]) for _ in range(ROUNDS)])
        real = [
            whole - macro_f1(found.filter(pl.col("received").is_between(start, months_later(start, 3), closed="left")))
            for start in (months_later(until, -n) for n in range(12, 2, -1))
        ]
        products = found["answer"].unique().sort()
        changes = []
        for _ in range(ROUNDS):
            a, b = (found[random.integers(0, len(found), TRAFFIC)] for _ in range(2))
            mix = psi(*([part["answer"].eq(product).sum() for product in products] for part in (a, b)))
            changes.append(max(mix, psi(*(np.histogram(part["sure"], SURE)[0] for part in (a, b)))))
        report[name] = {
            "f1_in_the_gate": round(whole, 4),
            "complaints_in_three_months": size,
            "luck_of_f1_in_three_months": round(float(lost.std()), 4),
            "a_drop_this_large_by_luck": round(float((lost >= MOST_F1_LOST).mean()), 4),
            "largest_real_drop_inside_the_year": round(max(real), 4),
            "largest_change_by_luck": round(max(changes), 4),
            "a_change_this_large_by_luck": round(float((np.array(changes) > CHANGED).mean()), 4),
        }
    report["an_equal_model_looks_better_by_enough"] = equal_model(random)
    Path("reports/retraining_luck.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


def equal_model(random: np.random.Generator) -> float:
    """Two of the equally good models of `gate_luck.py`, compared on as many complaints as three months have."""
    until = recipes()["2025-03"].until
    recent = pl.col("received").is_between(date(until.year - 1, until.month, 1), until, closed="left")
    truth = pl.read_parquet(SETS / "held_out.parquet").filter(recent).select(pl.col("product").cast(pl.String))
    models = [
        truth.with_columns(answer=pl.read_parquet(f"models/luck/{n}.parquet")["label"].cast(pl.String))
        for n in range(5)
    ]
    won = []
    for _ in range(ROUNDS):
        a, b = random.choice(5, 2, replace=False)
        rows = random.integers(0, len(truth), len(truth) // 4)
        won.append(macro_f1(models[b][rows]) - macro_f1(models[a][rows]) >= LEAST_GAIN)
    return round(float(np.mean(won)), 4)


if __name__ == "__main__":
    main()
