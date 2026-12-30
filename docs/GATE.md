# The gate

Every new release is compared with the live one on complaints with known answers. If it is worse, the pull request fails
and the release never reaches the cluster.

```sh
uv run triage release gate releases/002.yaml
```

## What it checks

Both releases answer the same 8,829 complaints: about 1,000 for each product, with CFPB's own labels. They come from the
twelve months before the newer model's training ended, because later ones would not have a label yet. No model has
learned from these complaints or from near copies of them.

| Check | Blocked when |
| --- | --- |
| F1, average of the products | More than 1 point lower than live |
| F1 of each product | More than 3 points lower than live |
| Wrong product and no person reads it | More than 1 point more often than live |
| Risky and no person reads it | One complaint more than live |
| Slowest 5% of answers | Over 100 ms, the same limit as in the canary |

The risky check needs labels that CFPB does not have. A person is labeling 200 complaints for it. Until all are there,
the gate leaves this check out and says so.

## Where the limits come from

They were set and committed before the gate judged its first release. A limit has to be wider than luck, so I trained
the same recipe five times, each time on a random 80% of the data, and compared the five models
(`scripts/gate_luck.py`):

- **Which complaints are in the test.** This moves the average F1 by 0.2 points. With these limits, a release that is
  just as good is blocked less than 0.1% of the time. One that is really 1.5 points worse is blocked 99% of the time.
- **Which rows the model learned from.** The five models are within 0.6 points of each other.

## What it did

| Release | Result | Why |
| --- | --- | --- |
| 002, the retrained model | May go to the canary | F1 0.792 instead of 0.746, and better on all nine products |
| Bad on purpose: labels shuffled before training | Blocked | F1 0.023 instead of 0.792 |
| Bad on purpose: trained on almost only credit reporting | Blocked | F1 0.131 instead of 0.792 |
| Bad on purpose: confidence threshold 0.2 instead of 0.5 | Blocked | F1 is the same, but 15.5% of complaints get a wrong product that no person reads, instead of 9.8% |

The first two are easy to catch. The third is why the gate looks at more than F1: a threshold does not change which
product the model names, only who checks it.

These results are from [this run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/52813022028), saved in `reports/gate.json`.

Every pull request that touches a release, a model or the service runs all four on GitHub, and the canary only starts if
they end this way (`.github/workflows/release.yml`).

## What it found: a bug in the training

On its first run on GitHub, the gate gave release 001 an F1 of 0.743. On my laptop the same release had 0.729, with the
same data and the same code. That is more than the gate's own limit.

The training stopped too early. It took 35 steps where it needs about 180, and gave no warning. Where it stopped
depended on tiny differences in the arithmetic, so every computer got another model. Two things caused it: a loose
tolerance, and 32-bit numbers that were too coarse for the last steps.

| Release 001 | Steps | F1 | Same answers when the rows are shuffled |
| --- | --- | --- | --- |
| Before | 35 | 0.729 | 88% |
| After | 178 | 0.746 | 99% |

I chose the new settings by whether two row orders agree, not by the score. A test now trains twice in different orders
and fails with the old settings. My laptop and GitHub now both give 0.746. All
results in this repo were measured again. The limits of the gate did not change.

## What it can't see

- **Bugs in the running service.** The gate calls the model directly. The three bugs in `docs/CANARY.md` pass it, and
  the canary catches them.
- **A change in the risk rules.** They are code, not part of the release file, so both releases use the new ones.
- **What comes next.** The complaints are from the year before the release. A release can be better on them and worse on
  next month's.
