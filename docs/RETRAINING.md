# Retraining

The live model is checked on the first day of every month. If it got worse because the complaints changed, a new model
is trained, judged and put live. Nobody has to do anything.

**These rules were written and committed before the first run.** I had already seen the quality curve in `docs/MODEL.md`,
so I knew that the model gets worse, but not what these rules would do.

## The rules

**1. Is a new model needed?**

| Quality on the newest labeled months | Complaints | What happens |
| --- | --- | --- |
| Less than 3 points below the release's own score in the gate | | Nothing |
| 3 points or more below it | Changed | A new model is trained |
| 3 points or more below it | Not changed | A person is told. New data will not fix this: something broke |

- **Quality** is macro F1 on a sample with about the same number of each product. A month of real traffic has only about
  25 complaints of the rarest products, too few to see a fall.
- **Three months count together**, about 2,000 complaints. Labels arrive one month late, so on May 1 these are January to
  March.
- **Changed** means that the predicted products of real traffic, or how sure the model is, moved by more than 0.1 on the
  population stability index since the release's first three months. This needs no labels, so it uses the newest months.
- A release is first checked when three labeled months have passed since its training ended.

**2. What does the new model learn from?** The newest 18 months with labels, and a fixed fifth of 2019 to 2021. This is the
same recipe as for release 002.

**3. May it replace the live one?** Only if all three agree:

- the gate passes (`docs/GATE.md`)
- it is at least 1 point better than the live model on the same newest labeled months
- the canary passes (`docs/CANARY.md`)

If not, the live model stays, and the next try is three months later at the earliest.

## How often luck decides

Measured on the year before each release's training ended, by drawing three months' worth of complaints 400 times
(`scripts/retraining_luck.py`, `reports/retraining_luck.json`).

| | Release 001 | Release 002 |
| --- | --- | --- |
| F1 in the gate | 0.797 | 0.792 |
| Luck moves the F1 of three months by | 1.1 points | 0.8 points |
| A drop of 3 points by luck, in one check | 0.25% | 0% |
| Largest change of the complaints by luck | 0.006 | 0.005 |

That is at most one false alarm in about 30 years. A model that is only as good as the live one looks at least 1 point
better in 3.5% of the comparisons.
