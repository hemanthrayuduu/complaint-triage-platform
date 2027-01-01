"""Applies a release to the cluster and reports what happened to it. Argo Rollouts makes the decision, not this code."""

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from pathlib import Path

from triage.release.cluster import Cluster
from triage.release.manifest import manifest
from triage.release.release import Release

BASE = Path("deploy/rollout.yaml")
SETTLED = 12  # seconds until the last answers are given and Prometheus has seen them


@dataclass(frozen=True)
class Trial:
    """Times come from the complaints the release answered, so they show what customers noticed."""

    release: str
    outcome: str  # "live" or "rolled back"
    seconds_to_decide: float | None  # from its first complaint
    seconds_to_roll_back: float | None  # from the decision to its last complaint
    highest_share: int  # percent of traffic
    answered: int
    broke: list[dict]
    first_answer: float | None = None  # seconds since 1970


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
    now: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> Trial:
    begin, highest = now(), 0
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
        share = status.get("canary", {}).get("weights", {}).get("canary", {}).get("weight", 0)
        highest = max(highest, share)
        if status.get("abort") and share == 0:
            decided = datetime.fromisoformat(status["abortedAt"]).timestamp()
            return _report(cluster, release, "rolled back", status, begin, decided, highest, sleep)
        if status.get("phase") == "Healthy" and status.get("stableRS") == status.get("currentPodHash"):
            return _report(cluster, release, "live", status, begin, now(), highest, sleep)
        sleep(1)
    raise TimeoutError(f"Release {release.name} was neither live nor rolled back after {limit} seconds")


def table(trials: list[Trial]) -> str:
    lines = [
        "| Release | Outcome | Failed check | Decided after | Last complaint after that | Complaints it answered |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for t in trials:
        broke = "; ".join(f"{b['check']}: {b['needed']}" for b in t.broke) or "none"
        decided, back = (
            "" if seconds is None else f"{seconds:.0f} s" for seconds in (t.seconds_to_decide, t.seconds_to_roll_back)
        )
        lines.append(f"| {t.release} | {t.outcome} | {broke} | {decided} | {back} | {t.answered} |")
    return "\n".join(lines)


def _report(cluster, release, outcome, status, begin, decided, highest, sleep) -> Trial:
    sleep(SETTLED)
    counts = [(begin, 0.0), *cluster.answered(release.name, since=begin)]
    rises = [when for (_, less), (when, more) in pairwise(counts) if more > less]
    return Trial(
        release=release.name,
        outcome=outcome,
        seconds_to_decide=round(decided - rises[0], 1) if rises else None,
        seconds_to_roll_back=round(max(0, rises[-1] - decided), 1) if rises and outcome == "rolled back" else None,
        highest_share=highest,
        answered=round(counts[-1][1]),
        broke=[fault for run in cluster.analysis_runs(status["currentPodHash"]) for fault in _broke(run)],
        first_answer=rises[0] if rises else None,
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
