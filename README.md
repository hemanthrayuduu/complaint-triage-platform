# Complaint triage platform

Ships new versions of a machine learning model to a Kubernetes cluster, takes a bad one back, and retrains the model when
it gets worse. Nobody has to touch it.

The model reads complaints about banks and lenders, says which product each one is about, and sends the ones it finds
risky to a person. It runs on 3.5 million real complaints published by the US Consumer Financial Protection Bureau
(CFPB).

## A bad release rolls itself back

A new release first answers 5% of the complaints. If it fails a check, all traffic returns to the old release. I
planted three bugs to test this, on a real cluster in GitHub Actions:

| Release | Result | Stopped after | Complaints it answered |
| --- | --- | --- | --- |
| Bug: cuts long complaints short | Rolled back | 50 s | 110 |
| Bug: slow answers | Rolled back | 52 s | 112 |
| Bug: one answer in ten fails | Rolled back | 50 s | 109 |
| A good retrained model | Live | | 1,519 |

From [this run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/53077569610), at 40 complaints
a second. [How the canary decides, and what it misses](docs/CANARY.md)

![Dashboard of one run. Three releases with a planted bug each get 5% of the complaints and lose them again when a check fails. Release 002 then goes from 5% to 25%, 50% and 100%.](docs/images/dashboard.png)

The same four releases in [another run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/53088958256).
Each red line is a failed check.

## A worse model never gets that far

Before the canary, a gate compares each new release with the live one on 8,829 complaints with known answers. I made
three bad releases to test it:

| Release | Result | Why |
| --- | --- | --- |
| Trained on shuffled labels | Blocked | F1 0.02 instead of 0.79 |
| Trained on almost only one product | Blocked | F1 0.13 instead of 0.79 |
| Sends too few unsure answers to a person | Blocked | Same F1, but 12.4% wrong answers that nobody reads, instead of 7.5% |

The limits come from measured luck: an equally good release is blocked 0.1% of the time.
[Limits and blind spots](docs/GATE.md)

The gate also checks whether risky complaints reach a person. An AI labeled 200 complaints for this, and no person has
checked those labels. The check showed that my rules missed about half of the risky ones. With better rules, 71% of them
reach a person instead of 52%, and people read half of all complaints instead of a third.
[What it found](docs/GATE.md#what-the-risky-check-found)

Its first run also exposed a real bug: my training stopped too early, so every computer got a different model.
[What happened](docs/GATE.md#what-it-found-a-bug-in-the-training)

## The model gets worse with time

![Macro F1 by quarter on an even test set. Never retrained: from 0.78 at the start of 2022 to 0.72 at the end of 2025. Retrained every January: 0.78 at the end of 2025.](docs/images/quality.svg)

This is on a test set with the same number of complaints for each product, and retraining wins back 5 points there. On
the real mix, which is mostly credit reporting, quality falls just as much, but retraining wins back less than 1 point.
[Results and choices](docs/MODEL.md)

## So it retrains itself

On the first day of each month the live model is checked. If it got clearly worse because the complaints changed, a new
model is trained and has to pass the gate and the canary. [One full
cycle](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/53080015336) ran on a real cluster
without anyone stepping in: F1 had fallen to 0.763, the new model had 0.781, and it was live 124 seconds after its first
complaint.

I wrote the rules down before the first run and then played them over four years. They replaced the model three times and
kept its quality up, but they reacted late, and retraining every January would have worked just as well.
[The rules, the results and what I would change](docs/RETRAINING.md)

## How it works

```mermaid
flowchart LR
  data[CFPB's files] --> train[Train] --> gate[Gate]
  gate -->|worse| blocked[Blocked]
  gate -->|passes| canary[Canary: 5%, 25%, 50%]
  canary -->|passes| live[Live]
  canary -->|fails| old[Old release]
  live --> watch[Monthly check] -->|worse, and complaints changed| train
```

- **Data:** one command rebuilds every data set from CFPB's files. GitHub does the same and compares the hashes.
  [More](docs/DATA.md)
- **Model:** TF-IDF and logistic regression, on purpose. It trains in three minutes on a laptop, so the work is in the
  platform.
- **Release:** one small file names the model, the settings, and how often it should agree with the live release.
- **Gate:** compares F1, unread mistakes and speed with the live release. It runs on every pull request.
- **Canary:** Argo Rollouts moves the traffic, Traefik splits it, and Prometheus measures errors, speed and agreement.
- **Monthly check:** compares quality on newly labeled complaints with the release's own score, and measures how much the
  complaints changed.

## What is next

A recorded run on Azure Kubernetes Service. The setup is ready, the run is not done yet. [Plan and costs](docs/AZURE.md)

## Run it

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest -q

uv run dvc repro   # 1.2 GB download, then about four minutes
uv run triage model train 2021-12 2025-03
uv run triage release gate releases/002.yaml
uv run triage monitor replay   # every month from 2022 to 2026, 20 minutes
RELEASE=002 THRESHOLD=0.5 uv run triage serve models/2025-03
```

```sh
curl localhost:8000/decide -H 'content-type: application/json' \
  -d '{"id": 1, "text": "They repossessed my car although I had paid the late amount."}'
```

The cluster only runs in GitHub Actions: see [the workflow](.github/workflows/release.yml). Complaint text is never
committed.
