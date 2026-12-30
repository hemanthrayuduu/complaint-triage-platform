import pytest

from triage.release.release import Expected, Release
from triage.release.trial import Trial, apply, table, watch

SECOND = Release("002", "2025-03", 0.5, Expected("001", 0.922, 0.884))


def status(weight, **more):
    state = {"observedGeneration": "2", "stableRS": "old", "currentPodHash": "new", "phase": "Progressing"}
    return {"metadata": {"generation": 2}, "status": state | {"weights": {"canary": {"weight": weight}}} | more}


FAILED_CHECK = {
    "spec": {
        "args": [{"name": "release", "value": "002"}, {"name": "least-same-product", "value": "0.8215"}],
        "metrics": [
            {"name": "errors", "successCondition": "result[0] <= 0.02"},
            {"name": "same-product", "successCondition": "result[0] >= {{args.least-same-product}}"},
        ],
    },
    "status": {
        "phase": "Failed",
        "metricResults": [
            {"name": "errors", "phase": "Successful", "measurements": [{"value": "[0]"}]},
            {"name": "same-product", "phase": "Failed", "measurements": [{"value": "[0.7912]"}]},
        ],
    },
}


class Cluster:
    """Answers with one state per second, then keeps giving the last one."""

    def __init__(self, *states, live="001", runs=(), answered=104.0):
        self.states, self.live_release, self.runs, self.answered_count = list(states), live, list(runs), answered
        self.applied, self.time = [], 0

    def live(self):
        return self.live_release

    def apply(self, manifest):
        self.applied.append(manifest)

    def rollout(self):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]

    def analysis_runs(self, pod_hash):
        assert pod_hash == "new"
        return self.runs

    def answered(self, release):
        return self.answered_count

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.time += seconds


def follow(cluster, **settings):
    return watch(cluster, SECOND, now=cluster.now, sleep=cluster.sleep, **settings)


def test_a_bad_release_is_reported_with_the_check_that_failed_and_how_long_it_took():
    cluster = Cluster(
        status(0),
        status(5),
        *[status(5)] * 40,
        status(5, abort=True, phase="Degraded"),
        status(0, abort=True, phase="Degraded"),
        runs=[FAILED_CHECK],
    )

    assert follow(cluster) == Trial(
        release="002",
        outcome="rolled back",
        seconds_to_decide=41,
        seconds_to_roll_back=1,
        highest_share=5,
        answered=104,
        broke=[{"check": "same-product", "measured": 0.7912, "needed": "0.7912 >= 0.8215"}],
    )


def test_a_good_release_goes_live():
    cluster = Cluster(
        status(5), status(25), status(50), status(100), status(0, stableRS="new", phase="Healthy"), answered=3000
    )

    trial = follow(cluster)

    assert (trial.outcome, trial.highest_share, trial.seconds_to_roll_back, trial.broke) == ("live", 100, None, [])


def test_the_state_of_the_release_before_is_not_mistaken_for_this_one():
    stale = status(0, stableRS="new", phase="Healthy", observedGeneration="1")

    assert follow(Cluster(stale, stale, status(5, abort=True), status(0, abort=True))).outcome == "rolled back"


def test_the_rollback_of_the_release_before_is_not_mistaken_for_this_one():
    bad_one = status(0, currentPodHash="bad", abort=True, phase="Degraded")

    trial = follow(Cluster(bad_one, bad_one, status(5), status(0, stableRS="new", phase="Healthy")), before="bad")

    assert trial.outcome == "live"


def test_a_release_that_argo_refuses_is_an_error_at_once():
    refused = [{"type": "InvalidSpec", "status": "True", "message": "steps[1] runs indefinitely"}]
    cluster = Cluster(status(0, currentPodHash="old", phase="Degraded", conditions=refused))

    with pytest.raises(RuntimeError, match="runs indefinitely"):
        follow(cluster, before="old")
    assert cluster.time < 5


def test_a_release_that_never_settles_is_an_error():
    with pytest.raises(TimeoutError, match="002 was neither live nor rolled back after 600 seconds"):
        follow(Cluster(status(5)), limit=600)


def test_a_release_measured_against_another_one_is_refused():
    for release in (Release("003", "2025-03", 0.5), Release("003", "2025-03", 0.5, Expected("002", 0.9, 0.9))):
        cluster = Cluster(status(0), live="001")

        with pytest.raises(ValueError, match="against the live release, 001"):
            apply(cluster, release, code="c", models="m")

        assert cluster.applied == []


def test_the_first_release_needs_no_measurement():
    cluster = Cluster(status(0), live=None)

    before = apply(cluster, Release("001", "2021-12", 0.5), code="c", models="m")

    assert before is None
    assert len(cluster.applied) == 1


def test_applying_a_release_says_what_ran_before():
    assert apply(Cluster(status(0, currentPodHash="bad")), SECOND, code="c", models="m") == "bad"


def test_the_table_says_what_broke():
    bad = Trial(
        "002-slow", "rolled back", 41.0, 1.2, 5, 104, [{"check": "fast", "measured": 0.0, "needed": "0.0 >= 0.95"}]
    )

    assert table([bad, Trial("002", "live", 130.0, None, 100, 3000, [])]).splitlines()[2:] == [
        "| 002-slow | rolled back | fast: 0.0 >= 0.95 | 41 s | 1 s later | 104 |",
        "| 002 | live | none | 130 s |  | 3000 |",
    ]
