import pytest
from letters import complaints, letters

from triage.model.classifier import train
from triage.model.issues import train_issues


@pytest.fixture(scope="module")
def models():
    texts, kinds = complaints(900, 1)
    products, issues = zip(*kinds, strict=True)
    classifier = train(texts, products, *letters(100, 2))
    return classifier, train_issues(classifier.features(texts), products, issues)
