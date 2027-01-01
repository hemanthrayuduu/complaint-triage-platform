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

**2. What does the new model learn from?** The newest 18 months with labels, and a fixed fifth of 2019 to 2021. This is
the same recipe as for release 002.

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

## What happened: one cycle on a real cluster

On GitHub the clock was set to July 1, 2023, with release 001 live. Nobody touched it after that
([run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/53080015336), `reports/retraining_cycle.json`).

1. **Check:** F1 on March to May was 0.763, which is 3.3 points below the release's 0.795 in the gate. The predicted
   products had moved by 0.12. Both are over their limits.
2. **Train:** a new model learned from December 2021 to May 2023, plus the fixed fifth of 2019 to 2021.
3. **Judge:** it passed the gate, and had 0.781 instead of 0.763 on the same months.
4. **Release:** the canary sent it 5%, 25% and 50% of the traffic, and it was live after 124 seconds and 1,534
   complaints.

Checking, training and judging took 4 minutes.

## What happened: every month from 2022 to 2026

The same rules, played month by month without a cluster, so without the canary (`uv run triage monitor replay`,
`reports/retraining.json`).

| First of the month | F1, and the release's own score | What the rules did |
| --- | --- | --- |
| July 2023 | 0.764, was 0.797 | Replaced the model. The new one had 0.781 |
| February 2025 | 0.753, was 0.794 | Replaced the model. The new one had 0.781 |
| June 2025 | 0.755, was 0.793 | Trained a model, but it was only 0.8 points better, so the live one stayed |
| January 2026 | 0.760, was 0.793 | Replaced the model. The new one had 0.796 |
| 9 other months | 3 points or more lower, but "not changed" | Told a person |
| 30 other months | Less than 3 points lower | Nothing |

Average F1 of the quarters, by the model that was live:

| | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- |
| **Even test set:** never retrained | 0.780 | 0.763 | 0.748 | 0.739 |
| These rules | 0.780 | 0.772 | 0.762 | 0.782 |
| Retrained every January | 0.780 | 0.772 | 0.773 | 0.783 |
| **Real traffic:** never retrained | 0.746 | 0.734 | 0.714 | 0.707 |
| These rules | 0.746 | 0.742 | 0.708 | 0.713 |
| Retrained every January | 0.746 | 0.737 | 0.710 | 0.713 |

2026 is left out, because CFPB changed what it published (`docs/DATA.md`).

## What I learned

- **The cycle works by itself, and it helps on the even test set:** 4 points in 2025. On real traffic it makes almost no
  difference, as `docs/MODEL.md` already showed.
- **A calendar would have done just as well.** Retraining every January gives the same quality, and 1 point more in 2024.
- **The rule "the complaints must have changed" mostly caused delays.** F1 was 3 points down in January 2023, and the new
  model came in July. The next time it took from March 2024 to February 2025. The mix of products says little about how
  people write within a product, and that is where the model gets worse.
- **Nine times a person was told that something broke.** The code had not changed, so there was nothing for them to fix.

Next time I would retrain as soon as quality falls, and keep the change measure only as a hint for the person who looks.
The rules above stay as they were written, because changing them now would fit them to the years they were tested on.
