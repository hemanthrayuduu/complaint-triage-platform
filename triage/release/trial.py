"""Applies a release to the cluster and reports what happened to it. Argo Rollouts makes the decision, not this code."""

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from triage.release.cluster import Cluster
from triage.release.manifest import manifest
from triage.release.release import Release

BASE = Path("deploy/rollout.yaml")
SCRAPED = 6  # seconds until Prometheus has seen the last answers


@dataclass(frozen=True)
class Trial:
    release: str
    outcome: str  # "live" or "rolled back"
    seconds_to_decide: float  # from its first traffic
    seconds_to_roll_back: float | None  # from the decision until it gets no traffic
    highest_share: int  # percent of traffic
    answered: int
    broke: list[dict]


def apply(cluster: Cluster, release: Release, code: str, models: str) -> str | None:
    """Returns the hash of what was applied before, so that `watch` can tell the two apart."""
    live = cluster.live()
    if live and (not release.expected or release.expected.against != live):
        raise ValueError(f"Release {release.name} has to be measured against the live release, {live}, first.")
    before = cluster.rollout()["status"]["currentPodHash"] if live else None
    cluster.apply(manifest(release, BASE, code, models))
    return before


def watch(
    cluster: Cluster,
    release: Release,
    before: str | None = None,
    limit: float = 600,
    now: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Trial:
    begin, traffic, decided, highest = now(), None, None, 0
    while now() - begin < limit:
        rollout = cluster.rollout()
        status = rollout.get("status", {})
        if status.get("observedGeneration") != str(rollout["metadata"]["generation"]):
            sleep(1)
            continue
        for condition in status.get("conditions", []):
            if condition["type"] == "InvalidSpec" and condition["status"] == "True":
                raise RuntimeError(f"Argo Rollouts refused release {release.name}: {condition['message']}")
        if status.get("currentPodHash") == before:
            sleep(1)
            continue
        share = status.get("weights", {}).get("canary", {}).get("weight", 0)
        highest = max(highest, share)
        if share and traffic is None:
            traffic = now()
        if status.get("abort"):
            decided = now() if decided is None else decided
            if share == 0:
                return _report(
                    cluster, release, "rolled back", status, traffic, decided, now() - decided, highest, sleep
                )
        elif status.get("phase") == "Healthy" and status.get("stableRS") == status.get("currentPodHash"):
            return _report(cluster, release, "live", status, traffic, now(), None, highest, sleep)
        sleep(1)
    raise TimeoutError(f"Release {release.name} was neither live nor rolled back after {limit} seconds")


def table(trials: list[Trial]) -> str:
    lines = [
        "| Release | Outcome | Failed check | Decided after | Back on the old release | Complaints it answered |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for t in trials:
        broke = "; ".join(f"{b['check']}: {b['needed']}" for b in t.broke) or "none"
        back = "" if t.seconds_to_roll_back is None else f"{t.seconds_to_roll_back:.0f} s later"
        lines.append(f"| {t.release} | {t.outcome} | {broke} | {t.seconds_to_decide:.0f} s | {back} | {t.answered} |")
    return "\n".join(lines)


def _report(cluster, release, outcome, status, traffic, decided, back, highest, sleep) -> Trial:
    sleep(SCRAPED)
    return Trial(
        release=release.name,
        outcome=outcome,
        seconds_to_decide=round(decided - (decided if traffic is None else traffic), 1),
        seconds_to_roll_back=None if back is None else round(back, 1),
        highest_share=highest,
        answered=round(cluster.answered(release.name)),
        broke=[fault for run in cluster.analysis_runs(status["currentPodHash"]) for fault in _broke(run)],
    )


def _broke(run: dict) -> list[dict]:
    """The checks of one analysis that failed, with what was measured and what was needed."""
    arguments = {a["name"]: a.get("value", "") for a in run["spec"].get("args", [])}
    conditions = {m["name"]: m.get("successCondition", "") for m in run["spec"]["metrics"]}
    broke = []
    for result in run.get("status", {}).get("metricResults", []):
        if result["phase"] in ("Failed", "Error"):
            measured = _number(result.get("measurements", [{}])[-1].get("value"))
            needed = re.sub(r"{{\s*args\.([\w-]+)\s*}}", lambda m: arguments[m[1]], conditions[result["name"]])
            needed = needed.replace("result[0]", str(measured))
            broke.append({"check": result["name"], "measured": measured, "needed": needed})
    return broke


def _number(value: str | None) -> float | None:
    try:
        return round(float(json.loads(value or "[]")[0]), 4)
    except (ValueError, IndexError, TypeError):
        return None
