"""The `triage` command."""

from importlib.metadata import version as installed_version
from pathlib import Path

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)
data = typer.Typer(no_args_is_help=True, help="Build the data sets. `dvc repro` runs these in order.")
app.add_typer(data, name="data")
replay = typer.Typer(no_args_is_help=True, help="Play the archive back in date order.")
app.add_typer(replay, name="replay")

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


@replay.command("offline")
def replay_offline(out: Path = Path("reports/offline.json"), workers: int = 2) -> None:
    """Score one model that is never retrained, and models retrained later, quarter by quarter."""
    import json
    from datetime import date

    import polars as pl

    from triage.replay.offline import Plan, offline

    plans = [
        Plan("never retrained", date(2019, 1, 1), date(2022, 1, 1)),
        Plan("retrained January 2023", date(2021, 7, 1), date(2023, 1, 1)),
        Plan("retrained January 2024", date(2022, 7, 1), date(2024, 1, 1)),
        Plan("retrained January 2025", date(2023, 7, 1), date(2025, 1, 1)),
        Plan("retrained April 2025", date(2023, 10, 1), date(2025, 4, 1)),
    ]
    pool = pl.read_parquet(DATA / "sets/pool.parquet")
    tests = {name: pl.read_parquet(DATA / f"sets/{name}.parquet") for name in ("held_out", "replay")}
    results = offline(pool, pl.read_parquet(DATA / "sets/monthly.parquet"), tests, plans, workers)
    out.write_text(json.dumps(results, indent=1) + "\n")
    for result in results:
        typer.echo(f"{result['name']}, trained on {result['trained_on']}")
        for name in tests:
            typer.echo(f"  {name:9}" + " ".join(f"{p['start'][2:7]}={p['macro_f1']:.3f}" for p in result[name]))


@replay.command("chart")
def replay_chart(report: Path = Path("reports/offline.json"), out: Path = Path("docs/images/quality.svg")) -> None:
    """Draw quality over the years from the last offline replay."""
    import json

    from triage.replay.chart import quality_chart

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(quality_chart(json.loads(report.read_text())))
