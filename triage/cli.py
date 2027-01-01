"""The `triage` command."""

from importlib.metadata import version as installed_version
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)
data = typer.Typer(no_args_is_help=True, help="Build the data sets. `dvc repro` runs these in order.")
app.add_typer(data, name="data")
replay = typer.Typer(no_args_is_help=True, help="Play the archive back in date order.")
app.add_typer(replay, name="replay")

model = typer.Typer(no_args_is_help=True, help="Train the models that releases use.")
app.add_typer(model, name="model")

release = typer.Typer(no_args_is_help=True, help="Write releases and try them on a cluster.")
app.add_typer(release, name="release")

monitor = typer.Typer(no_args_is_help=True, help="Watch the live release and retrain it.")
app.add_typer(monitor, name="monitor")

DATA = Path("data")
MODELS = Path("models")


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


@model.command("train")
def model_train(names: Annotated[list[str] | None, typer.Argument()] = None) -> None:
    """Train the models in models.yaml that are not in models/ yet: all of them, or only NAMES."""
    import polars as pl

    from triage.model.build import train_model
    from triage.model.recipes import plant, recipes
    from triage.model.training import recent_mix, training_rows

    known = recipes()
    for name in names or known:
        recipe, folder = known[name], MODELS / name
        if folder.exists():
            typer.echo(f"models/{name} is there already.")
            continue
        rows = training_rows(pl.read_parquet(DATA / "sets/pool.parquet"), since=recipe.since, until=recipe.until)
        fit, check = (plant(part, recipe.plant) for part in rows) if recipe.plant else rows
        mix = recent_mix(pl.read_parquet(DATA / "sets/monthly.parquet"), until=recipe.until)
        part = MODELS / f"{name}.part"
        train_model(fit, check, mix).save(part)
        part.rename(folder)
        typer.echo(f"Trained models/{name} on {len(fit)} complaints.")


@app.command()
def serve(
    folder: Path,
    release: str = typer.Option(..., envvar="RELEASE"),
    threshold: float = typer.Option(..., envvar="THRESHOLD"),
    fault: str = typer.Option("", envvar="FAULT", help="A planted bug, to test the canary."),
    host: str = "0.0.0.0",
    port: int = 8000,
) -> None:
    """Answer complaints with the model in FOLDER."""
    import uvicorn

    from triage.model.decide import Model
    from triage.serve.app import create_app

    uvicorn.run(create_app(Model.load(folder), release, threshold, fault), host=host, port=port, log_level="warning")


@release.command("new")
def release_new(
    name: str,
    model: str = typer.Option(..., help="A folder in models/."),
    live: str = typer.Option(..., help="The release it will replace."),
    month: str = typer.Option(..., help="Real traffic to measure on, after both models' training. Such as 2025-04."),
    threshold: float = 0.5,
    fault: str = "",
    folder: Path = Path("releases"),
) -> None:
    """Measure how often a new release should agree with the live one, and write its file."""
    import polars as pl

    from triage.model.decide import Model
    from triage.release.expect import expected
    from triage.release.release import Release, read, write

    now = read(Path("releases") / f"{live}.yaml")
    texts = (
        pl.scan_parquet(DATA / "sets/replay.parquet")
        .filter(pl.col("received").dt.strftime("%Y-%m") == month)
        .select("text")
        .collect()["text"]
    )
    old, new = (Model.load(MODELS / m) for m in (now.model, model))
    measured = expected(live, (old, now.threshold), (new, threshold), texts)
    path = write(Release(name, model, threshold, measured, fault or None), folder)
    typer.echo(f"Measured on {len(texts)} complaints. Wrote {path}.")


@release.command("gate")
def release_gate(
    files: list[Path],
    blocked: Annotated[bool, typer.Option("--blocked", help="They are bad on purpose: fail if one passes.")] = False,
    out: Annotated[Path | None, typer.Option(help="Also save every check in this JSON file.")] = None,
    summary: Annotated[Path | None, typer.Option(help="Also add the tables to this Markdown file.")] = None,
) -> None:
    """Compare each release with the live one on complaints with known answers. Fails if one of them is worse."""
    import json
    from dataclasses import asdict
    from datetime import timedelta
    from functools import cache

    from triage.labels.store import WANTED, Labels
    from triage.model.decide import Model
    from triage.model.recipes import recipes
    from triage.release.gate import checks, known_before, live_before, measure, table
    from triage.release.release import read

    known, folder = recipes(), Path("releases")
    labels = Labels(Path("gold/labels-ai.csv")).all()
    risky_ids = [id for id, label in labels.items() if label.risky]
    if len(labels) < WANTED:
        risky_ids = []
        typer.echo(f"The risky check is left out: {len(labels)} of {WANTED} complaints are labeled.")

    @cache
    def measured(model: str, threshold: float, until):
        rows, risky = known_before(until, DATA / "sets", risky_ids)
        typer.echo(
            f"Model {model} answers {len(rows)} complaints from {until.replace(year=until.year - 1)} "
            f"to {until - timedelta(days=1)}."
        )
        return measure(Model.load(MODELS / model), threshold, rows["text"], rows["product"], risky)

    results, wrong = [], []
    for new in map(read, files):
        live = read(folder / f"{live_before(new.name, folder)}.yaml")
        if not new.expected or new.expected.against != live.name:
            against = new.expected.against if new.expected else "nothing"
            raise ValueError(f"{new.name} was measured against {against}, but {live.name} is live")
        until = max(known[release.model].until for release in (live, new))
        found = checks(*(measured(release.model, release.threshold, until) for release in (live, new)))
        results.append({"release": new.name, "live": live.name, "checks": [asdict(check) for check in found]})
        report = table(new.name, live.name, found)
        typer.echo(report)
        if summary:
            with summary.open("a") as file:
                file.write(report + "\n\n")
        if all(check.passed for check in found) == blocked:
            wrong.append(new.name)
    if out:
        out.write_text(json.dumps(results, indent=1) + "\n")
    if wrong:
        typer.echo(f"{'These should have been blocked' if blocked else 'Blocked'}: {', '.join(wrong)}", err=True)
        raise typer.Exit(1)


@release.command("try")
def release_try(
    files: list[Path],
    code: str = typer.Option(..., help="The service image."),
    models: str = typer.Option("triage-model", help="The model image without its tag."),
    out: Path = Path("canary.json"),
    summary: Annotated[Path | None, typer.Option(help="Also add the table to this Markdown file.")] = None,
) -> None:
    """Apply releases to the cluster one by one. Fails unless good ones go live and planted bad ones roll back."""
    import json
    from dataclasses import asdict

    from triage.release.cluster import Cluster
    from triage.release.release import read
    from triage.release.trial import apply, table, watch

    cluster, trials, wrong = Cluster(), [], []
    for release in map(read, files):
        before = apply(cluster, release, code, models)
        trials.append(trial := watch(cluster, release, before))
        typer.echo(json.dumps(asdict(trial)))
        out.write_text(json.dumps([asdict(t) for t in trials], indent=1) + "\n")
        if (trial.outcome == "rolled back") != bool(release.fault):
            wrong.append(release.name)
    typer.echo(table(trials))
    if summary:
        with summary.open("a") as file:
            file.write(table(trials) + "\n")
    if wrong:
        typer.echo(f"These releases did not end as they should: {', '.join(wrong)}", err=True)
        raise typer.Exit(1)


@release.command("simulate")
def release_simulate(
    file: Path, traffic: Path = Path("traffic/traffic.parquet"), out: Path = Path("reports/canary_limits.json")
) -> None:
    """How often would the agreement checks stop this release, and the same one with its text cut short?"""
    import json

    import numpy as np
    import polars as pl

    from triage.model.decide import Model
    from triage.release.release import read
    from triage.release.simulate import simulate

    new = read(file)
    live = read(Path("releases") / f"{new.expected.against}.yaml")
    texts = pl.read_parquet(traffic)["text"]
    old_model, new_model = Model.load(MODELS / live.model), Model.load(MODELS / new.model)
    before = old_model.decide(texts, live.threshold)
    results = {}
    for name, cut in {"as it is": None, **{f"text cut to {n} characters": n for n in (200, 300, 500, 1_000)}}.items():
        after = new_model.decide(texts.str.slice(0, cut), new.threshold)
        same_product = np.array([a.product == b.product for a, b in zip(before, after, strict=True)])
        same_person = np.array([a.to_person == b.to_person for a, b in zip(before, after, strict=True)])
        results[name] = {
            "same_product": round(float(same_product.mean()), 3),
            "same_to_person": round(float(same_person.mean()), 3),
            **simulate(same_product, same_person, new.expected),
        }
    out.write_text(json.dumps({"release": new.name, "complaints": len(texts), "ends": results}, indent=1) + "\n")
    typer.echo(out.read_text())


@replay.command("traffic")
def replay_traffic(out: Path, since: str = typer.Option(...), until: str = typer.Option(...)) -> None:
    """Write the complaints that the cluster receives, in date order. They hold text, so they stay out of git."""
    from datetime import date

    import polars as pl

    period = pl.col("received").is_between(date.fromisoformat(since), date.fromisoformat(until), closed="left")
    rows = pl.read_parquet(DATA / "sets/replay.parquet").filter(period).sort("received", "id").select("id", "text")
    out.parent.mkdir(parents=True, exist_ok=True)
    rows.write_parquet(out)
    typer.echo(f"{len(rows)} complaints are ready to send.")


@replay.command("send")
def replay_send(
    file: Path,
    gateway: str = typer.Option(..., help="Where customers' complaints go."),
    live: str = typer.Option(..., help="The live release, asked again to compare a new one with it."),
    per_second: float = 40,
    port: int = 9000,
) -> None:
    """Send complaints to the cluster, over and over, and publish how a new release compares with the live one."""
    import asyncio
    from itertools import cycle

    import httpx2
    import polars as pl
    from prometheus_client import start_http_server

    from triage.replay.send import AT_ONCE, Sender

    complaints = pl.read_parquet(file).to_dicts()

    async def run() -> None:
        limits = httpx2.Limits(max_connections=AT_ONCE)
        async with httpx2.AsyncClient(timeout=10, limits=limits) as client:
            sender = Sender(client, gateway, live)
            start_http_server(port, registry=sender.registry)
            await sender.play(cycle(complaints), per_second)

    asyncio.run(run())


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


@monitor.command("replay")
def monitor_replay(out: Path = Path("reports/retraining.json")) -> None:
    """Play the retraining rules month by month from January 2022, starting with release 001."""
    import json
    from datetime import date

    import polars as pl

    from triage.model.decide import THRESHOLD, Model
    from triage.monitor.cycle import play
    from triage.monitor.watch import answer
    from triage.monitor.workshop import Workshop, model_name
    from triage.replay.curve import by_period

    sets, start = DATA / "sets", date(2022, 1, 1)
    even, traffic = (pl.read_parquet(sets / f"{name}.parquet") for name in ("held_out", "replay"))
    first = Model.load(MODELS / model_name(start))
    shop = Workshop(sets, MODELS, Path("gold/labels-ai.csv"), typer.echo)
    months, served = play(first, start, last=date(2026, 5, 1), even=even, traffic=traffic, shop=shop)
    quality = {}
    for name, rows in (("even", even), ("traffic", traffic)):
        never = answer(first, THRESHOLD, rows.filter(pl.col("received") >= start))
        quality[name] = {
            kind: by_period(table, table["answer"], "1q") for kind, table in (("never", never), ("rules", served[name]))
        }
    out.write_text(json.dumps({"months": months, "quality": quality}, indent=1) + "\n")
    for month in months:
        typer.echo(" ".join(f"{k}={round(v, 3) if isinstance(v, float) else v}" for k, v in month.items()))


@monitor.command("cycle")
def monitor_cycle(
    today: Annotated[str, typer.Option(help="The first day of a month. Nothing later than this is used.")],
    releases: Annotated[Path, typer.Option(help="A folder with the live release. A new one is written there.")],
    out: Path = Path("cycle.json"),
) -> None:
    """Check the live release, and if it needs a new model, train it, judge it and write its release file.

    Fails when a person has to look. The canary is the next step, on a cluster.
    """
    import json
    import os
    from datetime import date

    import polars as pl

    from triage.model.decide import THRESHOLD, Model
    from triage.model.recipes import recipes
    from triage.monitor.cycle import Live, attempt, check
    from triage.monitor.rules import LEARN_FROM, months_later
    from triage.monitor.workshop import Workshop
    from triage.release.expect import expected
    from triage.release.release import Release, read, write

    day = date.fromisoformat(today)
    now = read(max(releases.glob("[0-9]*.yaml")))
    even, traffic = (
        pl.read_parquet(DATA / f"sets/{name}.parquet").filter(pl.col("received") < day)
        for name in ("held_out", "replay")
    )
    live = Live(Model.load(MODELS / now.model), recipes()[now.model].until, even, traffic)
    found = check(live, day)
    if found["verdict"] == "retrain":
        result, new = attempt(
            live, day, even, traffic, Workshop(DATA / "sets", MODELS, Path("gold/labels-ai.csv"), typer.echo)
        )
        found |= result
        if result["replaced"]:
            name = f"{int(now.name) + 1:03}"
            unseen = traffic.filter(pl.col("received") >= new.until)["text"]
            measured = expected(now.name, (live.model, now.threshold), (new.model, THRESHOLD), unseen)
            write(Release(name, new.name, THRESHOLD, measured), releases)
            if new.name not in recipes():
                with Path("models.yaml").open("a") as file:
                    file.write(f"{new.name}: {{since: {months_later(new.until, -LEARN_FROM)}, until: {new.until}}}\n")
            if output := os.environ.get("GITHUB_OUTPUT"):
                with Path(output).open("a") as file:
                    file.write(f"release={name}\n")
    out.write_text(json.dumps(found, indent=1) + "\n")
    typer.echo(out.read_text())
    if found["verdict"] == "tell a person":
        typer.echo("A person has to look: quality fell, but the complaints did not change.", err=True)
        raise typer.Exit(1)
