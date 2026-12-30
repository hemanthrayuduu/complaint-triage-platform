from typer.testing import CliRunner

from triage.cli import app


def test_label_says_what_is_missing_instead_of_failing_later(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(app, ["label"])

    assert result.exit_code == 1
    assert "dvc repro" in result.output
