from datetime import date

import polars as pl
import pytest

from triage.model.recipes import Recipe, plant, recipes

ROWS = pl.DataFrame(
    {
        "text": [f"complaint {n}" for n in range(900)],
        "product": ["mortgage", "card", "credit_reporting"] * 300,
        "issue": ["Paying", "Fees", "Wrong report"] * 300,
    }
)


def test_the_list_says_what_each_model_learns_from(tmp_path):
    path = tmp_path / "models.yaml"
    path.write_text(
        "2021-12: {since: 2019-01-01, until: 2022-01-01}\n"
        "bad: {since: 2019-01-01, until: 2022-01-01, plant: one-product}\n"
    )

    assert recipes(path) == {
        "2021-12": Recipe(date(2019, 1, 1), date(2022, 1, 1)),
        "bad": Recipe(date(2019, 1, 1), date(2022, 1, 1), "one-product"),
    }


def test_an_unknown_plant_is_refused(tmp_path):
    path = tmp_path / "models.yaml"
    path.write_text("bad: {since: 2019-01-01, until: 2022-01-01, plant: shuffled}\n")

    with pytest.raises(ValueError, match="bad.*shuffled"):
        recipes(path)


def test_shuffled_labels_keep_their_numbers_but_lose_their_texts():
    bad = plant(ROWS, "shuffled-labels")

    assert bad["text"].equals(ROWS["text"])
    assert bad["product"].value_counts().sort("product").equals(ROWS["product"].value_counts().sort("product"))
    assert (bad["product"] == ROWS["product"]).mean() < 0.5
    pairs = set(bad.select("product", "issue").rows())
    assert pairs == {("mortgage", "Paying"), ("card", "Fees"), ("credit_reporting", "Wrong report")}


def test_one_product_leaves_almost_nothing_of_the_others():
    counts = dict(plant(ROWS, "one-product")["product"].value_counts().iter_rows())

    assert counts["credit_reporting"] == 300
    assert 0 < counts["mortgage"] <= 10
    assert 0 < counts["card"] <= 10


def test_the_committed_list_can_be_read():
    assert {"2021-12", "2025-03"} <= set(recipes())
