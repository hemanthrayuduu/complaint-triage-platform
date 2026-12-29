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


@app.command()
def label(port: int = 8010) -> None:
    """Open the labeling page on this computer. Answers go to gold/labels.csv as you give them."""
    import uvicorn

    from triage.labels.app import create_app

    gold, web = DATA / "sets/gold.parquet", Path("web/dist")
    if not gold.exists():
        typer.echo("The complaints are not built yet. Run: uv run dvc repro")
        raise typer.Exit(1)
    if not (web / "label.html").exists():
        typer.echo("The page is not built yet. Run: npm --prefix web ci && npm --prefix web run build")
        raise typer.Exit(1)
    typer.echo(f"Open http://127.0.0.1:{port}/label.html and press Ctrl+C here when you stop.")
    page = create_app(gold, Path("gold/labels.csv"), Path("gold/suggestions.csv"), web)
    uvicorn.run(page, host="127.0.0.1", port=port, log_level="warning")


@app.command()
def suggest() -> None:
    """Ask the AI for suggestions for the 500 complaints. Uses the Claude plan signed in on this computer."""
    import polars as pl

    from triage.labels.store import Labels
    from triage.labels.suggest import ask_claude
    from triage.labels.suggest import suggest as run

    complaints = pl.read_parquet(DATA / "sets/gold.parquet", columns=["id", "text"]).to_dicts()
    run(complaints, Labels(Path("gold/suggestions.csv")), ask_claude)
    typer.echo("All complaints have a suggestion.")
