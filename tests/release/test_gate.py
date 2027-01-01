from dataclasses import replace

import pytest

from triage.release.gate import Answer, Scores, checks, live_before, score, table

PRODUCTS = ["mortgage", "card", "student_loan"]
GOOD = Scores(
    macro_f1=0.8, f1={"mortgage": 0.9, "card": 0.7}, wrong_unseen=0.10, slow_ms=20.0, risky=30, risky_unseen=2
)


def blocked(new: Scores, live: Scores = GOOD) -> list[str]:
    return [check.name for check in checks(live, new) if not check.passed]


def test_the_live_release_passes_against_itself():
    assert blocked(GOOD) == []


def test_a_small_loss_can_be_luck_and_a_large_one_cannot():
    assert blocked(replace(GOOD, macro_f1=0.795)) == []
    assert blocked(replace(GOOD, macro_f1=0.78)) == ["F1, average of the products"]


def test_one_product_can_not_be_given_up_for_the_average():
    worse = replace(GOOD, macro_f1=0.82, f1={"mortgage": 0.99, "card": 0.65})

    assert blocked(worse) == ["F1, card"]


def test_more_wrong_answers_that_nobody_reads_are_blocked():
    assert blocked(replace(GOOD, wrong_unseen=0.13)) == ["Wrong product and no person reads it"]


def test_three_more_risky_complaints_without_a_person_can_be_luck_and_four_cannot():
    assert blocked(replace(GOOD, risky_unseen=5)) == []
    assert blocked(replace(GOOD, risky_unseen=6)) == ["Risky and no person reads it"]


def test_without_labels_the_risky_check_is_left_out_not_passed():
    unlabeled = replace(GOOD, risky=0, risky_unseen=0)

    assert "Risky and no person reads it" not in [check.name for check in checks(unlabeled, unlabeled)]


def test_slow_answers_are_blocked_even_when_live_is_slow_too():
    slow = replace(GOOD, slow_ms=140.0)

    assert blocked(slow, live=slow) == ["Slowest 5% of answers"]


def test_better_is_never_blocked():
    better = Scores(0.9, {"mortgage": 0.95, "card": 0.85}, 0.05, 5.0, 30, 0)

    assert blocked(better) == []


def test_scores_are_counted_from_the_answers():
    truth = ["mortgage", "mortgage", "card", "card"]
    answers = [Answer("mortgage", False), Answer("card", False), Answer("card", True), Answer("mortgage", True)]

    found = score(truth, answers, slow_ms=12.0, risky=[Answer("card", True), Answer("card", False)])

    assert found.f1 == {"card": 0.5, "mortgage": 0.5}
    assert found.macro_f1 == 0.5
    assert found.wrong_unseen == 0.25  # two are wrong, and a person reads one of them
    assert (found.risky, found.risky_unseen) == (2, 1)


def test_the_live_release_is_the_newest_one_before_it(tmp_path):
    for name in ("001.yaml", "002.yaml", "004.yaml"):
        (tmp_path / name).touch()
    (tmp_path / "planted").mkdir()

    assert live_before("002", tmp_path) == "001"
    assert live_before("004", tmp_path) == "002"
    assert live_before("003-low-threshold", tmp_path) == "002"
    with pytest.raises(ValueError, match="001 is the first"):
        live_before("001", tmp_path)


def test_the_table_names_what_blocked_it():
    found = checks(GOOD, replace(GOOD, macro_f1=0.7))

    lines = table("003", "002", found).splitlines()

    assert lines[0] == "**Release 003 is blocked.** Compared with 002, the live one."
    assert "| F1, average of the products | 0.800 | 0.700 | at least 0.790 | **no** |" in lines
    assert "| F1, card | 0.700 | 0.700 | at least 0.670 | yes |" in lines
    assert table("003", "002", checks(GOOD, GOOD)).startswith("**Release 003 may go to the canary.**")
