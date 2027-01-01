# The classifier

For one complaint the model answers four things:

| Answer | How |
| --- | --- |
| Product, one of nine | TF-IDF on single words and word pairs, with logistic regression |
| How sure it is | The same model's probability, corrected on complaints it was not fitted on |
| Issue, such as "Struggling to pay mortgage" | One smaller model for each product, on the same words |
| Why a person must read it | Word rules for fraud, legal threats, hardship and a person at risk, or a confidence under 0.5 |

It trains in about two minutes on a laptop. A saved model is about 9 MB of word lists and arrays, with no pickle, so
loading one can't run code. One complaint takes about 1 ms.

## Does it get worse over time?

Yes, slowly. `uv run triage replay offline` trains on 2019 to 2021 and scores every quarter after that. The numbers are
macro F1 against CFPB's own labels, averaged over quarters, from `reports/offline.json`.

| | 2022 | 2023 | 2024 | 2025 | Change |
| --- | --- | --- | --- | --- | --- |
| Even test set, same number of each product | 0.760 | 0.742 | 0.732 | 0.720 | -4.0 points |
| Real traffic | 0.710 | 0.708 | 0.689 | 0.689 | -2.1 points |

![Macro F1 by quarter on the even test set. Never retrained: 0.76 at the start of 2022, 0.71 at the end of 2025. Retrained every January: 0.78 at the end of 2025.](images/quality.svg)

## Does retraining help?

Yes. These are April to December 2025, months no model was trained on.

| Trained until | Even test set | Real traffic |
| --- | --- | --- |
| December 2021 | 0.719 | 0.688 |
| December 2022 | 0.752 | 0.705 |
| December 2023 | 0.779 | 0.704 |
| December 2024 | 0.790 | 0.707 |
| March 2025 | 0.791 | 0.708 |

On real traffic the gain is about 2 points, and most of it comes from the first retraining. The fall there is small
enough to be hidden by the noise of a single month, so the alert that starts retraining has to watch an even sample of
labeled complaints.

The complaints did change over these years. For example, "Repossession" did not exist as a vehicle loan issue before
2022, and 26% of vehicle loan complaints since 2024 carry it. How much each change adds to the fall was not measured.

## The other answers

Measured on April to December 2025 with the model trained until March 2025.

**Issue: a hint, not a decision.** On real traffic it is right 53% of the time. Always giving the most common issue of
the predicted product is right 44% of the time. When the product is right, the issue is right 59% of the time. CFPB's
issue names overlap a lot, and people pick them themselves on the form. The issue is shown to the person who handles
the complaint. Nothing is routed or blocked on it.

**Confidence: about 3 points too low.** On real traffic the model says 84% on average and is right 87% of the time. On
the even test set the two are equal, 79%. A second correction for the real mix was tried and did not help, so it was
removed.

**A person reads 37% of real complaints.**

| Reason (one complaint can have several) | Real traffic |
| --- | --- |
| Fraud | 23% |
| Legal threat | 9% |
| Not sure | 8% |
| Hardship | 3% |
| Person at risk | 0.2% |

How many risky complaints the rules miss is not known yet. That is what the 200 hand-labeled complaints are for.

## Choices, and what they were based on

Both were made on July to December 2021, before the replay starts.

**How much the real mix counts.** Training is even across products, but most real complaints are about credit reporting.
Without a correction, a small share of misfiled credit complaints swamps a small product.

| Strength | Real traffic | Even test set |
| --- | --- | --- |
| 0 | 0.725 | 0.798 |
| **0.25** | **0.741** | **0.792** |
| 0.5 | 0.744 | 0.770 |
| 1 | 0.708 | 0.701 |

**What counts as a copy in training.** At most 3 a month of the same letter, or of the same group of near copies?

| Limit | Real traffic | Even test set |
| --- | --- | --- |
| 3 of a group | 0.733 | 0.769 |
| 30 of a group | 0.719 | 0.757 |
| **3 of a letter** | **0.749** | **0.789** |

The second question came up because of a replay result: a model retrained in April 2025 did worse on real traffic than
the old one. One mass letter, with about 420 near copies in three months, was filed under money transfer. So the replay
years did prompt the question, but did not pick the answer. The first table was made before this change and on fewer
rows, so the two tables can't be compared with each other.
