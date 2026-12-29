import pytest
from letters import complaints

from triage.model.decide import Model


@pytest.fixture(scope="module")
def model(models):
    return Model(*models)


def test_a_clear_and_harmless_complaint_needs_nobody(model):
    decision = model.decide(["mortgage escrow payment late servicer escrow payment"], threshold=0.5)[0]

    assert (decision.product, decision.issue) == ("mortgage", "Paying")
    assert decision.reasons == []
    assert not decision.to_person


def test_a_risky_one_goes_to_a_person_however_sure_the_model_is(model):
    decision = model.decide(["mortgage escrow payment late servicer, I am a victim of identity theft"], threshold=0.0)[
        0
    ]

    assert decision.reasons == ["fraud"]
    assert decision.to_person


def test_an_unsure_one_goes_to_a_person(model):
    decision = model.decide(["zzz"], threshold=0.9)[0]

    assert decision.reasons == ["not sure"]
    assert decision.to_person


def test_a_saved_model_decides_the_same(model, tmp_path):
    texts, _ = complaints(50, 6)
    model.save(tmp_path)

    again = Model.load(tmp_path).decide(texts, threshold=0.5)

    for before, after in zip(model.decide(texts, threshold=0.5), again, strict=True):
        assert (after.product, after.issue, after.to_person) == (before.product, before.issue, before.to_person)
        assert after.confidence == pytest.approx(before.confidence, rel=1e-5)
