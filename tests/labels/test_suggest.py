import pytest

from triage.labels.store import Labels
from triage.labels.suggest import BATCH, BadAnswer, suggest

COMPLAINTS = [{"id": n, "text": f"My mortgage payment number {n} was lost"} for n in range(1, BATCH + 6)]


def ids_in(prompt):
    return [int(part.split('"')[0]) for part in prompt.split('<complaint id="')[1:]]


class Model:
    """Stands in for the AI. Says mortgage to everything, unless told to answer in another way."""

    def __init__(self, change=lambda answers, call: answers):
        self.prompts, self._change = [], change

    def __call__(self, system, prompt, schema):
        self.prompts.append(prompt)
        answers = [{"id": id, "product": "mortgage", "risky": id == 2} for id in ids_in(prompt)]
        return {"answers": self._change(answers, len(self.prompts))}


def test_every_complaint_gets_a_suggestion(tmp_path):
    suggest(COMPLAINTS, Labels(tmp_path / "s.csv"), Model())

    found = Labels(tmp_path / "s.csv").all()
    assert set(found) == {c["id"] for c in COMPLAINTS}
    assert [id for id, label in found.items() if label.risky] == [2]


def test_a_stopped_run_goes_on_without_asking_again(tmp_path):
    def stop(answers, call):
        if call == 2:
            raise ConnectionError("usage limit")
        return answers

    with pytest.raises(ConnectionError):
        suggest(COMPLAINTS, Labels(tmp_path / "s.csv"), Model(stop))
    again = Model()
    suggest(COMPLAINTS, Labels(tmp_path / "s.csv"), again)

    assert len(again.prompts) == 1
    assert len(Labels(tmp_path / "s.csv").all()) == len(COMPLAINTS)


def test_a_forgotten_complaint_is_asked_about_once_more(tmp_path):
    model = Model(lambda answers, call: answers[1:] if call == 1 else answers)

    suggest(COMPLAINTS[:5], Labels(tmp_path / "s.csv"), model)

    assert ids_in(model.prompts[1]) == [1]
    assert len(Labels(tmp_path / "s.csv").all()) == 5


def test_it_gives_up_when_the_answer_stays_incomplete(tmp_path):
    with pytest.raises(BadAnswer, match="1"):
        suggest(COMPLAINTS[:5], Labels(tmp_path / "s.csv"), Model(lambda answers, call: answers[1:]))


def test_an_answer_about_a_complaint_nobody_asked_about_is_ignored(tmp_path):
    extra = {"id": 999, "product": "card", "risky": False}

    suggest(COMPLAINTS[:5], Labels(tmp_path / "s.csv"), Model(lambda answers, call: [*answers, extra]))

    assert 999 not in Labels(tmp_path / "s.csv").all()


def test_a_long_complaint_is_cut(tmp_path):
    model = Model()

    suggest([{"id": 1, "text": "word " * 5_000}], Labels(tmp_path / "s.csv"), model)

    assert len(model.prompts[0]) < 5_000
