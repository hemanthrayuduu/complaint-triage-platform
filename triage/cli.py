"""The `triage` command."""

from importlib.metadata import version as installed_version
from pathlib import Path

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)
data = typer.Typer(no_args_is_help=True, help="Build the data sets. `dvc repro` runs these in order.")
app.add_typer(data, name="data")

DATA = Path("data")


@app.callback()
def main() -> None:
    """Tests, ships, watches and retrains a complaint classifier."""


@app.command()
def version() -> None:
    """Show the installed version."""
    typer.echo(installed_version("complaint-triage-platform"))


@data.command("fetch")
def data_fetch() -> None:
    """Download CFPB's archive files, about 1.2 GB, and check their hashes."""
    from triage.data.sources import fetch, listed

    typer.echo(f"{len(fetch(listed(), DATA / 'raw'))} files are complete.")


@data.command("tables")
def data_tables(workers: int = 3) -> None:
    """Read the complaints that have text and find the keys of their copies."""
    from triage.data.build import tables

    tables(DATA / "raw", DATA / "complaints", workers)


@data.command("sets")
def data_sets() -> None:
    """Choose the training pool, the test sets and the replay."""
    from triage.data.build import sets

    sets(DATA / "complaints", DATA / "sets", Path("gold/complaints.csv"), Path("reports/data.json"))
