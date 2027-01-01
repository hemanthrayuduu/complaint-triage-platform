"""How far does luck move the gate's scores? Run it with `uv run python scripts/gate_luck.py`. Takes five minutes.

Trains one recipe five times, each time on a random 80% of the rows, and compares the five models on the gate's
complaints. Two kinds of luck come out: which complaints are in the test, and how the training turned out.
"""

import json
from itertools import permutations
from pathlib import Path

import numpy as np
import polars as pl

from triage.labels.store import Labels
from triage.model.classifier import train
from triage.model.decide import THRESHOLD
from triage.model.recipes import recipes
from triage.model.risk import reasons
from triage.model.training import recent_mix, training_rows
from triage.release.gate import MOST_F1_LOST, MOST_F1_LOST_BY_A_PRODUCT, MOST_WRONG_UNSEEN_ADDED

MODELS, ROUNDS = 5, 1_000
ANSWERS = Path("models/luck")  # so that a second run only repeats the counting
SETS = Path("data/sets")


def answers() -> tuple[np.ndarray, list[np.ndarray], list[np.ndarray], list[str]]:
    """The right products, each model's products, and where each model is wrong with no person reading it."""
    recipe = recipes()["2025-03"]
    fit, check = training_rows(pl.read_parquet(SETS / "pool.parquet"), since=recipe.since, until=recipe.until)
    mix = recent_mix(pl.read_parquet(SETS / "monthly.parquet"), until=recipe.until)
    year = pl.col("received").is_between(recipe.until.replace(year=recipe.until.year - 1), recipe.until, closed="left")
    test = pl.read_parquet(SETS / "held_out.parquet").filter(year)
    names = sorted(test["product"].cast(pl.String).unique())
    truth = np.array([names.index(product) for product in test["product"]])
    risky = np.array([bool(reasons(text)) for text in test["text"]])
    ANSWERS.mkdir(parents=True, exist_ok=True)
    products, unseen = [], []
    for n in range(MODELS):
        path = ANSWERS / f"{n}.parquet"
        if not path.exists():
            part = fit.filter(pl.Series(np.random.default_rng(n).random(len(fit)) < 0.8))
            model = train(part["text"], part["product"], check["text"], check["product"], mix)
            answer = model.predict(test["text"])
            pl.DataFrame({"label": answer.labels, "sure": answer.confidence.astype(float)}).write_parquet(path)
        found = pl.read_parquet(path)
        given = np.array([names.index(product) for product in found["label"]])
        products.append(given)
        unseen.append((given != truth) & ~risky & (found["sure"].to_numpy() >= THRESHOLD))
    return truth, products, unseen, names


def risky_luck() -> dict:
    """How often would an equal release leave more risky complaints unread than the live one?

    Only complaints that no rule finds can change: a person reads them when the model is not sure of the product. How
    often equal models differ in that is measured on the gate's complaints, because there are too few risky ones.
    """
    until = recipes()["2025-03"].until
    year = pl.col("received").is_between(until.replace(year=until.year - 1), until, closed="left")
    test = pl.read_parquet(SETS / "held_out.parquet").filter(year)["text"]
    no_rule = np.array([not reasons(text) for text in test])
    sure = [pl.read_parquet(ANSWERS / f"{n}.parquet")["sure"].to_numpy()[no_rule] >= THRESHOLD for n in range(MODELS)]
    labels = Labels(Path("gold/labels-ai.csv")).all()
    gold = pl.read_parquet(SETS / "gold.parquet").filter(pl.col("received") < until)
    risky = gold.filter(pl.col("id").is_in([id for id, label in labels.items() if label.risky]))["text"]
    missed, random, more = sum(not reasons(text) for text in risky), np.random.default_rng(0), []
    for a, b in permutations(range(MODELS), 2):
        lost, won = (sure[b] & ~sure[a]).mean(), (sure[a] & ~sure[b]).mean()
        drawn = random.multinomial(missed, [lost, won, 1 - lost - won], 20_000)
        more.append(drawn[:, 0] - drawn[:, 1])
    return {
        "risky": len(risky),
        "no_rule_finds": missed,
        "an_equal_release_leaves_more_unread_by_over": {
            str(n): round(float((np.concatenate(more) > n).mean()), 4) for n in range(5)
        },
    }


def main() -> None:
    truth, products, unseen, names = answers()
    kinds, random = len(names), np.random.default_rng(0)

    def scores(rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        real = np.bincount(truth[rows], minlength=kinds)
        f1 = [
            2 * np.bincount(truth[rows][truth[rows] == a[rows]], minlength=kinds)
            / (real + np.bincount(a[rows], minlength=kinds))
            for a in products
        ]  # fmt: skip
        return np.array(f1), np.array([u[rows].mean() for u in unseen])

    f1, wrong = scores(np.arange(len(truth)))
    places = [np.flatnonzero(truth == kind) for kind in range(kinds)]
    pairs, lost, by_product, added = list(permutations(range(MODELS), 2)), [], [], []
    for _ in range(ROUNDS):
        f1_now, wrong_now = scores(np.concatenate([random.choice(p, len(p)) for p in places]))
        f1_luck, wrong_luck = f1_now - f1, wrong_now - wrong  # what is left is only the luck of the test
        for a, b in pairs:
            lost.append((f1_luck[a] - f1_luck[b]).mean())
            by_product.append((f1_luck[a] - f1_luck[b]).max())
            added.append(wrong_luck[b] - wrong_luck[a])
    lost, by_product, added = map(np.array, (lost, by_product, added))
    blocked = (lost > MOST_F1_LOST) | (by_product > MOST_F1_LOST_BY_A_PRODUCT) | (added > MOST_WRONG_UNSEEN_ADDED)
    report = {
        "complaints": len(truth),
        "macro_f1_of_each_model": f1.mean(axis=1).round(4).tolist(),
        "personal_loan_f1_of_each_model": f1[:, names.index("personal_loan")].round(4).tolist(),
        "luck_of_the_test": {
            "macro_f1": round(float(lost.std()), 4),
            "wrong_unseen": round(float(added.std()), 4),
            "an_equal_release_is_blocked": round(float(blocked.mean()), 4),
            "a_release_worse_by_this_much_is_blocked": {
                str(worse): round(float((lost + worse > MOST_F1_LOST).mean()), 3) for worse in (0.01, 0.015, 0.02)
            },
        },
        "luck_of_the_risky_check": risky_luck(),
    }
    Path("reports/gate_limits.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
