import numpy as np
from letters import TOPICS, complaints, letters

from triage.model.classifier import train
from triage.model.issues import Issues, train_issues


def test_it_finds_the_issue_within_a_product(models):
    classifier, issues = models
    texts, kinds = complaints(200, 3)

    found = issues.predict(classifier.features(texts), [product for product, _ in kinds])

    assert np.mean([a == issue for a, (_, issue) in zip(found, kinds, strict=True)]) > 0.95


def test_the_issue_always_belongs_to_the_given_product(models):
    classifier, issues = models
    texts, _ = complaints(100, 4)

    assert set(issues.predict(classifier.features(texts), ["card"] * 100)) <= {"Fees", "Closing"}


def test_a_product_with_one_issue_gives_that_one(models):
    classifier, issues = models

    assert issues.predict(classifier.features(["anything"]), ["student_loan"]) == ["Servicer"]


def test_an_issue_seen_only_a_few_times_is_left_out():
    texts, kinds = complaints(900, 1)
    texts, kinds = [*texts, "card odd thing"], [*kinds, ("card", "Odd")]
    products, names = zip(*kinds, strict=True)
    classifier = train(texts, products, *letters(100, 2))

    assert "Odd" not in train_issues(classifier.features(texts), products, names).names


def test_saved_issues_give_the_same_answers(models, tmp_path):
    classifier, issues = models
    texts, kinds = complaints(100, 5)
    products = [product for product, _ in kinds]
    issues.save(tmp_path)

    assert Issues.load(tmp_path).predict(classifier.features(texts), products) == issues.predict(
        classifier.features(texts), products
    )


def test_training_does_not_stop_before_it_has_learned():
    """Real complaints are long and one issue is the most common. With a loose limit it only ever gave that one."""
    random = np.random.default_rng(1)
    words = np.array(
        [a + b + c for a in "bcdfghjklm" for b in "aeiou" for c in ("rat", "len", "mos", "tip", "dun", "gav")]
    )
    names = random.choice(["Usual", "Second", "Third"], 1_500, p=[0.5, 0.3, 0.2])
    clue = {"Usual": "written", "Second": "phoned", "Third": "threatened"}
    texts = [" ".join([*random.choice(words, 80), clue[name]]) for name in names]
    classifier = train(texts[:1_000], [list(TOPICS)[n % 3] for n in range(1_000)], *letters(100, 2))
    issues = train_issues(classifier.features(texts[:1_000]), ["card"] * 1_000, names[:1_000])

    found = issues.predict(classifier.features(texts[1_000:]), ["card"] * 500)

    assert np.mean(np.array(found) == names[1_000:]) > 0.75  # it was 0.49, the share of "Usual"
