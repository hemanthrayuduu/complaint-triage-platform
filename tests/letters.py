"""Small made-up complaints whose words give away the answer."""

import numpy as np

TOPICS = {
    "mortgage": "escrow servicer foreclosure refinance house appraisal closing lender",
    "card": "card charge merchant rewards limit chargeback annual purchase",
    "student_loan": "tuition forbearance school semester degree repayment college loan",
}


def letters(count, seed, topics=TOPICS):
    random = np.random.default_rng(seed)
    labels = random.choice(list(topics), count)
    return [" ".join(random.choice(topics[label].split(), 12)) for label in labels], list(labels)


WORDS = {
    ("mortgage", "Paying"): "escrow payment late servicer",
    ("mortgage", "Applying"): "refinance application appraisal denied",
    ("card", "Fees"): "annual fee interest charged",
    ("card", "Closing"): "closed cancel account shut",
    ("student_loan", "Servicer"): "forbearance navient servicer",
}


def complaints(count, seed):
    random = np.random.default_rng(seed)
    kinds = [list(WORDS)[n] for n in random.integers(0, len(WORDS), count)]
    return [" ".join([product, *random.choice(WORDS[product, issue].split(), 8)]) for product, issue in kinds], kinds
