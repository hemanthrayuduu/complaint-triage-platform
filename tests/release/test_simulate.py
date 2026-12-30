import numpy as np

from triage.release.release import Expected
from triage.release.simulate import simulate


def answers(share, count=20_000, seed=0):
    return np.random.default_rng(seed).random(count) < share


def test_a_release_that_agrees_as_expected_nearly_always_goes_live():
    result = simulate(answers(0.92), answers(0.93, seed=1), Expected("001", 0.92, 0.93), rounds=500)

    assert result["live"] > 0.98


def test_one_that_agrees_far_less_is_caught_at_the_first_step():
    result = simulate(answers(0.70), answers(0.93, seed=1), Expected("001", 0.92, 0.93), rounds=500)

    assert result["rolled back at 5%"] > 0.99


def test_a_small_loss_takes_more_complaints_to_see():
    result = simulate(answers(0.92), answers(0.86, seed=1), Expected("001", 0.92, 0.93), rounds=500)

    assert result["rolled back at 5%"] < result["rolled back at 25%"] + result["rolled back at 50%"]
    assert sum(result.values()) == 1
