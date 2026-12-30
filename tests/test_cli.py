from importlib.metadata import version

from typer.testing import CliRunner

from triage.cli import app


def test_version_is_the_installed_one():
    result = CliRunner().invoke(app, ["version"])

    assert result.exit_code == 0
    assert result.output.strip() == version("complaint-triage-platform")
