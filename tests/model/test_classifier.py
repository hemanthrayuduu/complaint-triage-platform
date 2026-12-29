import numpy as np
import pytest

from triage.model.classifier import Classifier, train

TOPICS = {
    "mortgage": "escrow servicer foreclosure refinance house appraisal closing lender",
    "card": "card charge merchant rewards limit chargeback annual purchase",
    "student_loan": "tuition forbearance school semester degree repayment college loan",
}


def letters(count, seed, topics=TOPICS):
    random = np.random.default_rng(seed)
    labels = random.choice(list(topics), count)
    return [" ".join(random.choice(topics[label].split(), 12)) for label in labels], list(labels)


@pytest.fixture(scope="module")
def model():
    texts, labels = letters(600, 1)
    return train(texts, labels, *letters(200, 2))


def test_it_learns_the_products(model):
    texts, labels = letters(100, 3)

    assert model.predict(texts).labels == labels


def test_confidence_is_the_chance_of_the_answer_it_gives(model):
    answer = model.predict(letters(100, 3)[0])

    assert ((answer.confidence > 1 / len(TOPICS)) & (answer.confidence <= 1)).all()


def test_confidence_drops_when_the_labels_are_noisy():
    """With a third of the labels wrong, the model must not claim to be sure."""
    texts, labels = letters(1_500, 4)
    wrong = np.random.default_rng(5).random(len(labels)) < 1 / 3
    noisy = [
        ("card" if label != "card" else "mortgage") if w else label for label, w in zip(labels, wrong, strict=True)
    ]
    model = train(texts[:1_000], noisy[:1_000], texts[1_000:], noisy[1_000:])

    answer = model.predict(texts[1_000:])
    right = np.mean([a == b for a, b in zip(answer.labels, noisy[1_000:], strict=True)])

    assert answer.confidence.mean() == pytest.approx(right, abs=0.05)


def test_a_text_with_no_known_word_gets_an_unsure_answer(model):
    answer = model.predict(["zzz qqq", ""])

    assert (answer.confidence < 0.6).all()


def test_a_saved_model_gives_the_same_answers(model, tmp_path):
    texts = letters(50, 6)[0]
    model.save(tmp_path / "bundle")

    again = Classifier.load(tmp_path / "bundle").predict(texts)

    assert again.labels == model.predict(texts).labels
    np.testing.assert_allclose(again.confidence, model.predict(texts).confidence, rtol=1e-5)


def test_training_twice_gives_the_same_file(tmp_path):
    texts, labels = letters(300, 1)
    for name in ("one", "two"):
        train(texts, labels, *letters(100, 2)).save(tmp_path / name)

    for file in (tmp_path / "one").iterdir():
        assert file.read_bytes() == (tmp_path / "two" / file.name).read_bytes()


def test_a_saved_model_holds_no_code(model, tmp_path):
    """No pickle: loading a bundle from the registry must not be able to run anything."""
    model.save(tmp_path / "bundle")

    assert {f.suffix for f in (tmp_path / "bundle").iterdir()} == {".json", ".npz"}


def test_knowing_the_real_mix_tips_close_calls_towards_common_products():
    texts, labels = letters(600, 1)
    unclear = ["escrow tuition"] * 5
    plain = train(texts, labels, *letters(200, 2)).predict(unclear)
    mostly_loans = train(texts, labels, *letters(200, 2), mix={"student_loan": 900, "mortgage": 10, "card": 90})
    mostly_homes = train(texts, labels, *letters(200, 2), mix={"student_loan": 10, "mortgage": 900, "card": 90})

    student = mostly_loans.labels.index("student_loan")
    assert mostly_loans.predict(unclear).chances[0, student] > plain.chances[0, student]
    assert mostly_homes.predict(unclear).chances[0, student] < plain.chances[0, student]


def test_a_product_missing_from_the_mix_can_still_be_answered():
    texts, labels = letters(600, 1)
    model = train(texts, labels, *letters(200, 2), mix={"card": 1_000, "mortgage": 5})

    assert model.predict(["tuition school semester degree"]).labels == ["student_loan"]


def test_the_mix_is_saved_with_the_model(tmp_path):
    texts, labels = letters(600, 1)
    model = train(texts, labels, *letters(200, 2), mix={"student_loan": 900, "mortgage": 10, "card": 90})
    model.save(tmp_path)

    np.testing.assert_allclose(
        Classifier.load(tmp_path).predict(texts).chances, model.predict(texts).chances, rtol=1e-5
    )
