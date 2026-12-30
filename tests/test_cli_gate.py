from datetime import date, timedelta

import polars as pl
import pytest
from letters import complaints, letters
from typer.testing import CliRunner

from triage.cli import app
from triage.labels.store import Label, Labels
from triage.model.classifier import train
from triage.model.decide import Model
from triage.model.issues import train_issues
from triage.release.release import Expected, Release, write


def _model(products, texts, issues):
    classifier = train(texts, products, *letters(100, 2))
    return Model(classifier, train_issues(classifier.features(texts), products, issues))


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A live release, and three complaints sets: too early, in the year that counts, and too late."""
    texts, kinds = complaints(900, 1)
    products, issues = zip(*kinds, strict=True)
    _model(products, texts, issues).save(tmp_path / "models/good")
    _model(products[::-1], texts, issues[::-1]).save(tmp_path / "models/shuffled")
    (tmp_path / "models.yaml").write_text(
        "good: {since: 2020-01-01, until: 2022-01-01}\nshuffled: {since: 2020-01-01, until: 2022-01-01}\n"
    )

    asked, truth = letters(300, 3)
    wrong = ["card" if product == "mortgage" else "mortgage" for product in truth]
    year = [date(2021, 1, 1) + timedelta(n) for n in range(300)]
    sets = tmp_path / "data/sets"
    sets.mkdir(parents=True)
    pl.concat(
        pl.DataFrame({"id": range(first, first + 300), "received": days, "product": answers, "text": asked})
        for first, days, answers in (
            (0, [date(2020, 12, 31)] * 300, wrong),
            (300, year, truth),
            (600, [date(2022, 1, 1)] * 300, wrong),
        )
    ).write_parquet(sets / "held_out.parquet")
    pl.DataFrame({"id": range(200), "received": year[:200], "text": asked[:200]}).write_parquet(sets / "gold.parquet")

    (tmp_path / "gold").mkdir()
    folder = tmp_path / "releases"
    folder.mkdir()
    write(Release("001", "good", 0.5), folder)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _gate(project, release, *options):
    write(release, project / "releases")
    return CliRunner().invoke(app, ["release", "gate", f"releases/{release.name}.yaml", *options])


SAME = Release("002", "good", 0.5, Expected("001", 1, 1))
WORSE = Release("002", "shuffled", 0.5, Expected("001", 0.3, 0.3))


def test_an_equal_release_passes_on_the_year_before_its_training_ended(project):
    result = _gate(project, SAME)

    assert result.exit_code == 0, result.output
    assert "300 complaints from 2021-01-01 to 2021-12-31" in result.output
    assert "Release 002 may go to the canary" in result.output
    assert "0 of 200 complaints are labeled by hand" in result.output


def test_a_worse_release_stops_the_command_and_the_summary_says_why(project):
    result = _gate(project, WORSE, "--summary", "summary.md")

    assert result.exit_code == 1
    assert "Release 002 is blocked" in (project / "summary.md").read_text()


def test_releases_that_are_bad_on_purpose_have_to_be_blocked(project):
    assert _gate(project, WORSE, "--blocked").exit_code == 0
    assert _gate(project, SAME, "--blocked").exit_code == 1


def test_it_has_to_be_measured_against_the_live_release(project):
    write(SAME, project / "releases")

    result = _gate(project, Release("003", "good", 0.5, Expected("001", 1, 1)))

    assert result.exit_code == 1
    assert "003 was measured against 001, but 002 is live" in str(result.exception)


def test_the_risky_check_starts_when_all_hand_labels_are_there(project):
    labels = Labels(project / "gold/labels.csv")
    for id in range(200):
        labels.put(Label(id, None, risky=id < 40))

    result = _gate(project, SAME)

    assert result.exit_code == 0, result.output
    assert "Risky and no person reads it" in result.output
    assert "of 40" in result.output
