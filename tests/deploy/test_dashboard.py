"""The dashboard is only text to Grafana, so a wrong name in it would just show an empty chart."""

import json
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from triage.release.manifest import STEPS, least
from triage.release.release import read
from triage.replay.send import Sender
from triage.serve.app import create_app

BOARD = json.loads(Path("deploy/cluster/dashboard.json").read_text())
PANELS = {panel["title"].split(":")[0]: panel for panel in BOARD["panels"]}


def limit(title):
    return PANELS[title]["fieldConfig"]["defaults"]["thresholds"]["steps"][-1]["value"]


def test_every_chart_asks_for_metrics_that_exist():
    service = TestClient(create_app(None, release="001", threshold=0.5))
    counted_outside = Sender(None, "", "").registry.collect()
    families = [*counted_outside, *text_string_to_metric_families(service.get("/metrics").text)]
    exist = {f"{f.name}_{end}" for f in families for end in ("total", "bucket", "count")}

    asked = {
        name for panel in BOARD["panels"] for t in panel["targets"] for name in re.findall(r"triage_\w+", t["expr"])
    }

    assert len(asked) == 7
    assert asked <= exist


def test_the_limits_are_the_ones_the_canary_uses():
    _, checks = yaml.safe_load_all(Path("deploy/cluster/checks.yaml").read_text())
    conditions = {m["name"]: m["successCondition"] for m in checks["spec"]["metrics"]}
    expected = read(Path("releases/002.yaml")).expected
    first = STEPS[0][1]

    assert conditions["errors"] == f"result[0] <= {limit('Failed answers')}"
    assert conditions["answers-within-100-ms"] == f"result[0] >= {limit('Answers within 100 ms')}"
    assert limit("Same product") == pytest.approx(least(expected.same_product, first), abs=0.005)
    assert limit("Same need for a person") == pytest.approx(least(expected.same_to_person, first), abs=0.005)


def test_the_titles_say_the_limits():
    titles = [panel["title"] for panel in BOARD["panels"] if ": at " in panel["title"]]

    assert [int(re.search(r"(\d+)%$", t)[1]) / 100 for t in titles] == [limit(t.split(":")[0]) for t in titles]


def test_grafana_offers_the_refresh_interval_or_it_would_silently_not_refresh():
    assert BOARD["refresh"] in BOARD["timepicker"]["refresh_intervals"]
