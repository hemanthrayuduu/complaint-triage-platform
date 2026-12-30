from triage.model.decide import Decision
from triage.release.expect import expected


class Says:
    def __init__(self, answers):
        self.answers = answers

    def decide(self, texts, threshold):
        return [Decision(product, "", sure, ["not sure"] if sure < threshold else []) for product, sure in self.answers]


def test_expected_is_how_often_the_two_releases_give_the_same_answer():
    live = Says([("card", 0.9), ("card", 0.9), ("mortgage", 0.4), ("mortgage", 0.9)])
    new = Says([("card", 0.9), ("mortgage", 0.9), ("mortgage", 0.9), ("mortgage", 0.9)])

    result = expected("001", (live, 0.5), (new, 0.5), ["a", "b", "c", "d"])

    assert (result.against, result.same_product, result.same_to_person) == ("001", 0.75, 0.75)


def test_each_release_uses_its_own_threshold():
    model = Says([("card", 0.6)] * 4)

    assert expected("001", (model, 0.5), (model, 0.7), ["a"] * 4).same_to_person == 0
