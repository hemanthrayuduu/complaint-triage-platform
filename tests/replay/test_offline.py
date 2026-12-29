from datetime import date

import numpy as np
import polars as pl
import pytest

from triage.replay.offline import Plan, offline

OLD = {"card": "swipe plastic annual", "mortgage": "escrow house deed", "student_loan": "tuition school"}
# From 2023 on, card complaints use words the first model never saw, next to one that used to mean mortgage.
NEW = {"card": "tokenized wallet house", "mortgage": "escrow house deed", "student_loan": "tuition school"}


def table(start_year, end_year, seed):
    random, rows = np.random.default_rng(seed), []
    for year in range(start_year, end_year + 1):
        for month in range(1, 13):
            for product, words in (NEW if year >= 2023 else OLD).items():
                for _ in range(6):
                    id = len(rows) + 1
                    text = " ".join(random.choice(words.split(), 8))
                    rows.append((id, date(year, month, 5), product, id, f"About {product}", text))
    return pl.DataFrame(rows, schema=["id", "received", "product", "group", "issue", "text"], orient="row")


@pytest.fixture(scope="module")
def result():
    plans = [
        Plan("first", since=date(2019, 1, 1), until=date(2022, 1, 1)),
        Plan("again", since=date(2022, 6, 1), until=date(2024, 1, 1)),
    ]
    pool = table(2019, 2024, 1)
    monthly = pool.group_by(pl.col("received").dt.truncate("1mo").alias("month"), "product").agg(count=pl.len())
    return offline(pool, monthly, {"held_out": table(2021, 2024, 2)}, plans)


def test_quality_falls_when_the_words_change_and_retraining_brings_it_back(result):
    first, again = (m["held_out"] for m in result)

    assert {p["start"][:4] for p in first if p["macro_f1"] > 0.95} == {"2022"}
    assert all(p["macro_f1"] > 0.95 for p in again)


def test_a_model_is_only_scored_on_what_came_after_its_training(result):
    assert result[0]["held_out"][0]["start"] == "2022-01-01"
    assert result[1]["held_out"][0]["start"] == "2024-01-01"


def test_confidence_is_reported_next_to_quality(result):
    assert all(1 / 3 <= p["confidence"] <= 1 for p in result[0]["held_out"])
    assert all(0 <= p["accuracy"] <= 1 for p in result[0]["held_out"])


def test_how_often_the_issue_is_right_is_reported(result):
    assert all(p["issue_right"] > 0.95 for p in result[1]["held_out"])


def test_the_share_sent_to_a_person_is_reported():
    pool = table(2019, 2022, 1)
    risky = table(2022, 2022, 2).with_columns(
        text=pl.when(pl.col("id") % 4 == 0).then(pl.col("text") + " I filed a lawsuit").otherwise(pl.col("text"))
    )
    monthly = pool.group_by(pl.col("received").dt.truncate("1mo").alias("month"), "product").agg(count=pl.len())

    found = offline(pool, monthly, {"live": risky}, [Plan("first", date(2019, 1, 1), date(2022, 1, 1))])

    assert [p["to_person"] for p in found[0]["live"]] == pytest.approx([0.25] * 4, abs=0.02)
