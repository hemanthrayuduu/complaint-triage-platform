# The classifier

TF-IDF on single words and word pairs, with logistic regression over nine products. It trains in about a minute on a
laptop. A saved model is a word list and arrays, with no pickle, so loading one can't run code.

## Does it get worse over time?

Yes, slowly. `uv run triage replay offline` trains on 2019 to 2021 and scores every quarter after that. The numbers are
macro F1 against CFPB's own labels, averaged over quarters, from `reports/offline.json`.

| | 2022 | 2023 | 2024 | 2025 | Change |
| --- | --- | --- | --- | --- | --- |
| Even test set, same number of each product | 0.760 | 0.742 | 0.732 | 0.720 | -4.0 points |
| Real traffic | 0.710 | 0.708 | 0.689 | 0.689 | -2.1 points |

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
