import pytest

from triage.model.scores import f1_by_label, macro_f1


def test_f1_for_each_label():
    truth = ["a", "a", "a", "b", "b", "c"]
    answers = ["a", "a", "b", "b", "b", "a"]

    found = f1_by_label(truth, answers)

    assert found == {"a": pytest.approx(4 / 6), "b": pytest.approx(4 / 5), "c": 0.0}


def test_a_label_that_is_only_ever_guessed_does_not_count():
    assert macro_f1(["a", "a"], ["a", "z"]) == pytest.approx(2 / 3)


def test_macro_f1_weighs_every_label_the_same():
    truth = ["big"] * 98 + ["small"] * 2

    assert macro_f1(truth, ["big"] * 100) == pytest.approx((196 / 198 + 0) / 2)
