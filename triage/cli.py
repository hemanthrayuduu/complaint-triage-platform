"""The `triage` command."""

from importlib.metadata import version as installed_version

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)


@app.callback()
def main() -> None:
    """Tests, ships, watches and retrains a complaint classifier."""


@app.command()
def version() -> None:
    """Show the installed version."""
    typer.echo(installed_version("complaint-triage-platform"))
