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
| Risky and no person reads it | More than 3 complaints more than live |
| Slowest 5% of answers | Over 100 ms, the same limit as in the canary |

The risky check needs labels that CFPB does not have, so an AI labeled 200 complaints (`gold/labels-ai.csv`). The gate
uses those received before the newer model's training ended.

**No person has checked these labels.** Claude Opus 5.6 read all 200 and followed `gold/GUIDE.md`. It did not see CFPB's
labels, or the answers a smaller Claude model had given earlier. The two agreed on "risky" for 183 of 200 (91.5%) and on
the product for 181 (90.5%). Opus then read the 17 disagreements again, knowing the other answer, and changed 6 of its
own to risky. The file marks those 6 with `blind: no`. Two models from one company can share the same mistakes, so this
agreement is not proof that the labels are right.

## Where the limits come from

They were set and committed before the gate judged its first release. Only the limit of the risky check was
changed later, and [why](#what-the-risky-check-found) is written below.

A limit has to be wider than luck, so I trained the same recipe five times, each time on a random 80% of the data, and
compared the five models (`scripts/gate_luck.py`):

- **Which complaints are in the test.** This moves the average F1 by 0.2 points. With these limits, a release that is
  just as good is blocked less than 0.1% of the time. One that is really 1.5 points worse is blocked 99% of the time.
- **Which rows the model learned from.** The five models are within 0.6 points of each other.

## What it did

| Release | Result | Why |
| --- | --- | --- |
| 002, the retrained model | May go to the canary | F1 0.791 instead of 0.746, and better on all nine products |
| Bad on purpose: labels shuffled before training | Blocked | F1 0.023 instead of 0.791 |
| Bad on purpose: trained on almost only credit reporting | Blocked | F1 0.127 instead of 0.791 |
| Bad on purpose: confidence threshold 0.2 instead of 0.5 | Blocked | F1 is the same, but 12.4% of complaints get a wrong product that no person reads, instead of 7.5%, and 32 risky ones go unread instead of 28 |

The first two are easy to catch. The third is why the gate looks at more than F1: a threshold does not change which
product the model names, only who checks it.

These results are from
[this run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/53077569610), saved in
`reports/gate.json`.

Every pull request that touches a release, a model or the service runs all four on GitHub, and the canary only starts if
they end this way (`.github/workflows/release.yml`).

## What the risky check found

**The rules missed about half of the risky complaints.** They knew "victim of fraud" but not "fraudulent", "unauthorized"
or "this is not my account". This did not depend on who labeled them: with the smaller model's labels, no person read 51
of 100, and with only the complaints both call risky, 41 of 85.

I widened the rules using 148 complaints from 2021 that are not among the 200, and then measured them once on the 200.
The same AI that wrote the rules had read the 200 to label them, so this test is not fully independent. On 152 other
complaints from 2022 to 2025, with the smaller model's labels, the result is about the same.

| With release 002 | Old rules | New rules |
| --- | --- | --- |
| Risky complaints that a person reads, of the 200 | 55 of 105 | 75 of 105 |
| The same on the 152 others | 39 of 69 | 55 of 69 |
| Calm complaints that a person reads too, of the 200 | 18 of 95 | 25 of 95 |
| Real complaints that a person reads, April to December 2025 | 35% | 50% |

More work for people is the price. It was chosen on purpose: reading one too many costs a minute, missing one costs more.

**The first limit was a coin flip.** It allowed not one unread risky complaint more than live. With the old rules,
release 002 passed on GitHub (45 against 45 of 93) and was blocked on my laptop (45 against 44). Both releases use the
same rules, so only small differences in how sure the model is decided it. By an estimate from the five models above,
37% of equally good releases would have been blocked.

The limit is now 3 more, so luck blocks 0.5% (`reports/gate_limits.json`). It was loosened after it had blocked a
release, which is a bad moment to do so. Two things speak for it: it was set from luck and not from that release's
result, and the low threshold is still caught by it, with 4 more.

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
