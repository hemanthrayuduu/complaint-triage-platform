from datetime import date

import pytest

from triage.monitor.rules import Reading, first_check, labeled, newest, psi, should_replace, verdict

CALM = Reading(f1=0.78, gate_f1=0.79, mix_change=0.02, sure_change=0.01)


def test_labels_arrive_one_month_late():
    assert labeled(date(2022, 5, 1)) == (date(2022, 1, 1), date(2022, 4, 1))
    assert newest(date(2022, 5, 1)) == (date(2022, 2, 1), date(2022, 5, 1))


def test_a_release_is_first_checked_when_three_labeled_months_came_after_its_training():
    assert first_check(date(2022, 1, 1)) == date(2022, 5, 1)
    assert labeled(first_check(date(2022, 1, 1)))[0] == date(2022, 1, 1)


@pytest.mark.parametrize(
    ("f1", "mix", "sure", "expected"),
    [
        (0.78, 0.02, 0.01, "fine"),
        (0.78, 0.50, 0.50, "fine"),  # the complaints changed, but the model copes
        (0.75, 0.20, 0.01, "retrain"),
        (0.75, 0.02, 0.20, "retrain"),
        (0.75, 0.02, 0.01, "tell a person"),  # worse on the same kind of complaints: new data will not fix that
    ],
)
def test_it_retrains_only_when_quality_fell_and_the_complaints_changed(f1, mix, sure, expected):
    assert verdict(Reading(f1=f1, gate_f1=0.79, mix_change=mix, sure_change=sure)) == expected


def test_the_same_shares_have_no_change_and_a_new_mix_has_a_large_one():
    assert psi([50, 30, 20], [500, 300, 200]) == pytest.approx(0)
    assert psi([50, 30, 20], [20, 30, 50]) > 0.1


def test_a_group_that_appears_or_vanishes_does_not_break_the_measure():
    assert 0.1 < psi([100, 0], [50, 50]) < 10
    assert 0.1 < psi([50, 50], [100, 0]) < 10


def test_a_new_model_has_to_be_clearly_better_to_replace_the_live_one():
    assert should_replace(live_f1=0.74, new_f1=0.76)
    assert not should_replace(live_f1=0.74, new_f1=0.745)
