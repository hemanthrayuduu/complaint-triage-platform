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

They were set and committed before the gate judged its first release. A limit has to be wider than luck, and there are
two kinds of luck. I trained the same recipe five times, each time on a random 80% of the data, to tell them apart
(`scripts/gate_luck.py`):

- **Which complaints are in the test.** This moves the average F1 by 0.25 points. With these limits, a release that is
  just as good is blocked 0.1% of the time. One that is really 1.5 points worse is blocked 97% of the time.
- **How the training turned out.** One of the five models was 1.3 points worse than the average of the others and 5 points
  worse on personal loans, the smallest product. The gate blocks it, and should: it is a worse model, whatever the
  reason.

## What it did

| Release | Result | Why |
| --- | --- | --- |
| 002, the retrained model | May go to the canary | F1 0.785 instead of 0.729, and better on all nine products |
| Bad on purpose: labels shuffled before training | Blocked | F1 0.023 instead of 0.785 |
| Bad on purpose: trained on almost only credit reporting | Blocked | F1 0.150 instead of 0.785 |
| Bad on purpose: confidence threshold 0.2 instead of 0.5 | Blocked | F1 is the same, but 16.0% of complaints get a wrong product that no person reads, instead of 9.7% |

The first two are easy to catch. The third is why the gate looks at more than F1: a threshold does not change which
product the model names, only who checks it.

Every pull request that touches a release, a model or the service runs all four on GitHub, and the canary only starts if
they end this way (`.github/workflows/release.yml`).

## What it can't see

- **Bugs in the running service.** The gate calls the model directly. The three bugs in `docs/CANARY.md` pass it, and
  the canary catches them.
- **A change in the risk rules.** They are code, not part of the release file, so both releases use the new ones.
- **What comes next.** The complaints are from the year before the release. A release can be better on them and worse on
  next month's.
