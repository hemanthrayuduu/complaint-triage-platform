from datetime import date

import polars as pl
from letters import complaints
from typer.testing import CliRunner

from triage.cli import app
from triage.model.decide import Model


def test_training_leaves_a_model_that_can_be_loaded(tmp_path, monkeypatch):
    texts, kinds = complaints(900, 1)
    sets = tmp_path / "data/sets"
    sets.mkdir(parents=True)
    pl.DataFrame(
        {
            "id": range(900),
            "group": range(900),
            "received": [date(2020, 1 + n % 12, 1) for n in range(900)],
            "product": [product for product, _ in kinds],
            "issue": [issue for _, issue in kinds],
            "text": texts,
        },
        schema_overrides={"id": pl.UInt32, "group": pl.UInt64},
    ).write_parquet(sets / "pool.parquet")
    pl.DataFrame(
        {"month": [date(2020, 6, 1)] * 3, "product": ["mortgage", "card", "student_loan"], "count": [10, 20, 5]}
    ).write_parquet(sets / "monthly.parquet")
    (tmp_path / "models.yaml").write_text("first: {since: 2020-01-01, until: 2021-01-01}\n")
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(app, ["model", "train"])

    assert result.exit_code == 0, result.output
    decision = Model.load(tmp_path / "models/first").decide(["mortgage escrow payment late servicer"], threshold=0.5)[0]
    assert (decision.product, decision.issue) == ("mortgage", "Paying")
    again = CliRunner().invoke(app, ["model", "train"])
    assert again.output == "models/first is there already.\n"
