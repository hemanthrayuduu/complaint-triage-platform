"""Turns a release file into the object that Argo Rollouts deploys."""

from math import sqrt
from pathlib import Path

import yaml

from triage.release.release import Release

# Share of traffic in percent, and how many complaints the release must have answered before it is judged.
STEPS = [(5, 100), (25, 500), (50, 1_000)]


def least(expected: float, complaints: int) -> float:
    """The lowest agreement that is still fine: 2 points for change over time, and 3 standard errors for luck."""
    return expected - 0.02 - 3 * sqrt(expected * (1 - expected) / complaints)


def manifest(release: Release, base: Path, code: str, models: str) -> dict:
    """`code` is the service image. `models` is the model image without its tag, which is the model's name."""
    rollout = yaml.safe_load(base.read_text())
    pod = rollout["spec"]["template"]["spec"]
    settings = {"RELEASE": release.name, "THRESHOLD": str(release.threshold), "FAULT": release.fault}
    pod["containers"][0]["image"] = code
    pod["containers"][0]["env"] = [{"name": k, "value": v} for k, v in settings.items() if v]
    pod["volumes"][0]["image"]["reference"] = f"{models}:{release.model}"
    rollout["spec"]["strategy"]["canary"]["steps"] = _steps(release)
    return rollout


def _steps(release: Release) -> list[dict]:
    if not release.expected:
        return []
    steps = []
    for weight, complaints in STEPS:
        limits = {
            "least-same-product": f"{least(release.expected.same_product, complaints):.4f}",
            "least-same-to-person": f"{least(release.expected.same_to_person, complaints):.4f}",
        }
        steps += [
            {"setWeight": weight},
            _analysis("enough", release=release.name, complaints=str(complaints)),
            _analysis("checks", release=release.name, **limits),
        ]
    return steps


def _analysis(template: str, **arguments: str) -> dict:
    args = [{"name": name, "value": value} for name, value in arguments.items()]
    return {"analysis": {"templates": [{"templateName": template}], "args": args}}
