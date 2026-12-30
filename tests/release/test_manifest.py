from pathlib import Path

import pytest
import yaml

from triage.release.manifest import STEPS, least, manifest
from triage.release.release import Expected, Release

BASE = Path("deploy/rollout.yaml")
SECOND = Release("002", "2025-03", 0.5, Expected("001", 0.922, 0.884))


def test_the_limit_leaves_room_for_luck_and_less_of_it_with_more_complaints():
    assert least(0.9, 100) == pytest.approx(0.9 - 0.02 - 3 * 0.03)
    assert least(0.9, 10_000) == pytest.approx(0.9 - 0.02 - 3 * 0.003)
    assert least(1.0, 100) == pytest.approx(0.98)


def test_the_pod_runs_the_code_model_and_settings_of_the_release():
    pod = manifest(SECOND, BASE, code="triage:abc", models="triage-model")["spec"]["template"]["spec"]

    container = pod["containers"][0]
    assert container["image"] == "triage:abc"
    assert pod["volumes"][0]["image"]["reference"] == "triage-model:2025-03"
    assert container["env"] == [{"name": "RELEASE", "value": "002"}, {"name": "THRESHOLD", "value": "0.5"}]


def test_a_planted_fault_reaches_the_pod():
    pod = manifest(Release("002-slow", "2025-03", 0.5, None, "slow"), BASE, code="triage:abc", models="m")
    env = pod["spec"]["template"]["spec"]["containers"][0]["env"]

    assert {"name": "FAULT", "value": "slow"} in env


def test_every_step_waits_for_enough_complaints_before_it_checks():
    steps = manifest(SECOND, BASE, code="c", models="m")["spec"]["strategy"]["canary"]["steps"]

    assert [s["setWeight"] for s in steps if "setWeight" in s] == [5, 25, 50]
    for number, (weight, complaints) in enumerate(STEPS):
        shift, wait, check = steps[number * 3 : number * 3 + 3]
        assert shift == {"setWeight": weight}
        assert wait["analysis"]["templates"] == [{"templateName": "enough"}]
        assert arguments(wait) == {"release": "002", "complaints": str(complaints)}
        assert check["analysis"]["templates"] == [{"templateName": "checks"}]
        assert arguments(check) == {
            "release": "002",
            "least-same-product": f"{least(0.922, complaints):.4f}",
            "least-same-to-person": f"{least(0.884, complaints):.4f}",
        }


def test_the_first_release_has_nothing_to_be_compared_with():
    assert (
        manifest(Release("001", "2021-12", 0.5), BASE, code="c", models="m")["spec"]["strategy"]["canary"]["steps"]
        == []
    )


def test_no_check_can_wait_forever():
    """Argo refuses a whole release when a step has a check without an end."""
    for template in yaml.safe_load_all(Path("deploy/cluster/checks.yaml").read_text()):
        for metric in template["spec"]["metrics"]:
            assert "interval" not in metric or metric["count"] * int(metric["interval"].rstrip("s")) == 300


def arguments(step):
    return {a["name"]: a["value"] for a in step["analysis"]["args"]}
