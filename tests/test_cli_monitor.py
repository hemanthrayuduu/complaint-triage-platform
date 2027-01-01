import json
from datetime import date, timedelta
from shutil import copytree

import numpy as np
import polars as pl
import pytest
from typer.testing import CliRunner

from triage.cli import app
from triage.release.release import Release, read, write

OLD = {
    "mortgage": "escrow servicer house appraisal",
    "card": "charge merchant rewards chargeback",
    "student_loan": "tuition school semester degree",
}
NEW = {
    "mortgage": "rewards forbearance lender moratorium",
    "card": "escrow wallet tokenized tap",
    "student_loan": "merchant pause portal cancellation",
}
SINCE, CHANGED, END = date(2019, 1, 1), date(2022, 3, 1), date(2022, 9, 1)


def _rows(count, seed, changed=CHANGED):
    """Complaints in date order. From `changed` on, people use other words, and some words change their meaning."""
    random = np.random.default_rng(seed)
    days = [SINCE + timedelta(int(n)) for n in np.sort(random.integers(0, (END - SINCE).days, count))]
    products = random.choice(list(OLD), count)
    words = [(OLD if day < changed else NEW)[product].split() for day, product in zip(days, products, strict=True)]
    return pl.DataFrame(
        {
            "id": np.arange(count) + seed * 100_000,
            "group": np.arange(count) + seed * 100_000,
            "received": days,
            "product": products,
            "issue": [("Paying", "Applying")[n % 2] for n in range(count)],
            "text": [" ".join(random.choice(some, 6)) for some in words],
        },
        schema_overrides={"id": pl.UInt32, "group": pl.UInt64},
    )


def _project(folder, monkeypatch, changed=CHANGED):
    sets = folder / "data/sets"
    sets.mkdir(parents=True)
    for seed, name in enumerate(("pool", "held_out", "replay"), 1):
        _rows(9_000, seed, changed).write_parquet(sets / f"{name}.parquet")
    _rows(300, 4, changed).write_parquet(sets / "gold.parquet")
    months = pl.date_range(SINCE, date(2022, 8, 1), "1mo", eager=True)
    pl.concat(
        pl.DataFrame({"month": months, "product": [p] * len(months), "count": [50] * len(months)}) for p in OLD
    ).write_parquet(sets / "monthly.parquet")
    (folder / "models.yaml").write_text("2021-12: {since: 2019-01-01, until: 2022-01-01}\n")
    (folder / "gold").mkdir()
    (folder / "live").mkdir()
    write(Release("001", "2021-12", 0.5), folder / "live")
    monkeypatch.chdir(folder)
    assert CliRunner().invoke(app, ["model", "train"]).exit_code == 0


def _cycle(today):
    return CliRunner().invoke(app, ["monitor", "cycle", "--today", today, "--releases", "live", "--out", "cycle.json"])


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    folder = tmp_path_factory.mktemp("trained")
    with pytest.MonkeyPatch.context() as monkeypatch:
        _project(folder, monkeypatch)
    return folder


@pytest.fixture
def project(trained, tmp_path, monkeypatch):
    copytree(trained, tmp_path / "project")
    monkeypatch.chdir(tmp_path / "project")
    return tmp_path / "project"


def test_a_worse_model_leads_to_a_new_release_that_the_canary_can_try(project, monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))

    result = _cycle("2022-08-01")

    assert result.exit_code == 0, result.output
    found = json.loads((project / "cycle.json").read_text())
    assert (found["verdict"], found["new"], found["replaced"]) == ("retrain", "2022-06", True)
    made = read(project / "live/002.yaml")
    assert (made.model, made.expected.against) == ("2022-06", "001")
    assert "2022-06: {since: 2021-01-01, until: 2022-07-01}" in (project / "models.yaml").read_text()
    assert (project / "models/2022-06").is_dir()
    assert (tmp_path / "output").read_text() == "release=002\n"


def test_a_person_is_told_by_a_failing_command_when_retraining_would_not_help(project, monkeypatch):
    monkeypatch.setattr("triage.monitor.rules.CHANGED", 1_000)

    result = _cycle("2022-08-01")

    assert result.exit_code == 1
    assert "A person has to look" in result.output


def test_nothing_is_trained_while_the_model_is_fine(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch, changed=END)

    result = _cycle("2022-08-01")

    assert result.exit_code == 0, result.output
    assert json.loads((tmp_path / "cycle.json").read_text())["verdict"] == "fine"
    assert [path.name for path in (tmp_path / "live").iterdir()] == ["001.yaml"]
