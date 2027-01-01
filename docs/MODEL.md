# The classifier

For one complaint the model answers four things:

| Answer | How |
| --- | --- |
| Product, one of nine | TF-IDF on single words and word pairs, with logistic regression |
| How sure it is | The same model's probability, corrected on complaints it was not fitted on |
| Issue, such as "Struggling to pay mortgage" | One smaller model for each product, on the same words |
| Why a person must read it | Word rules for fraud, legal threats, hardship and a person at risk, or a confidence under 0.5 |

It trains in under three minutes on a laptop. A saved model is about 9 MB of word lists and arrays, with no pickle, so
loading one can't run code. One complaint takes about 1 ms.

## Does it get worse over time?

Yes, slowly. `uv run triage replay offline` trains on 2019 to 2021 and scores every quarter after that. The numbers are
macro F1 against CFPB's own labels, averaged over quarters, from `reports/offline.json`.

| | 2022 | 2023 | 2024 | 2025 | Change |
| --- | --- | --- | --- | --- | --- |
| Even test set, same number of each product | 0.780 | 0.763 | 0.748 | 0.739 | -4.1 points |
| Real traffic | 0.746 | 0.734 | 0.714 | 0.707 | -3.9 points |

![Macro F1 by quarter on the even test set. Never retrained: 0.78 at the start of 2022, 0.72 at the end of 2025. Retrained every January: 0.78 at the end of 2025.](images/quality.svg)

## Does retraining help?

On the even test set, yes. On real traffic, hardly. These are April to December 2025, months no model was trained on.

| Trained until | Even test set | Real traffic |
| --- | --- | --- |
| December 2021 | 0.740 | 0.704 |
| December 2022 | 0.754 | 0.708 |
| December 2023 | 0.778 | 0.702 |
| December 2024 | 0.787 | 0.708 |
| March 2025 | 0.791 | 0.711 |

On the even test set the newest model is 5 points better than the oldest. On real traffic it is 0.7 points better, which
could be luck: some products have only about 200 complaints there. What is certain on real traffic is smaller and
simpler: the newest model names the right product 0.8 points more often (87.1% instead of 86.3%), and 0.5 points fewer
complaints get a wrong product that no person reads.

A single month of real traffic has too few complaints of the rare products to show a fall, so the alert that starts
retraining has to watch an even sample of labeled complaints.

**These numbers were corrected on December 30.** Training used to stop after 35 of the roughly 180 steps it needs. The
old model was undertrained, so retraining looked better than it is: 7 points on the even test set and 2 on real traffic.
[How the gate exposed it](GATE.md#what-it-found-a-bug-in-the-training)

The complaints did change over these years. For example, "Repossession" did not exist as a vehicle loan issue before
2022, and 26% of vehicle loan complaints since 2024 carry it. How much each change adds to the fall was not measured.

## The other answers

Measured on April to December 2025 with the model trained until March 2025.

**Issue: a hint, not a decision.** On real traffic it is right 52% of the time. Always giving the most common issue of
the predicted product is right 44% of the time. When the product is right, the issue is right 59% of the time. CFPB's
issue names overlap a lot, and people pick them themselves on the form. The issue is shown to the person who handles
the complaint. Nothing is routed or blocked on it.

**Confidence: about 2 points too low.** On real traffic the model says 85% on average and is right 87% of the time. On
the even test set the two are equal, 79%. A second correction for the real mix was tried and did not help, so it was
removed.

**A person reads 50% of real complaints.**

| Reason (one complaint can have several) | Real traffic |
| --- | --- |
| Fraud | 40% |
| Legal threat | 9% |
| Not sure | 6% |
| Hardship | 3% |
| Person at risk | 0.3% |

**The rules find 69 of the 105 complaints that an AI labeled as risky.** With the unsure ones, release 002 sends 75 of
them (71%) to a person. Before the rules were widened it was 55, and people read 35% of real complaints. `docs/GATE.md`
says how the labels were made and how the rules were changed.

## Choices, and what they were based on

Both were made on July to December 2021, before the replay starts. They were made before the training was fixed and were
not repeated, so the scores in these two tables are from unfinished models.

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
