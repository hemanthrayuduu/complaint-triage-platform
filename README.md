# Complaint triage platform

Ships new versions of a machine learning model to a Kubernetes cluster, and takes a bad one back with nobody touching it.

The model reads complaints about banks and lenders, says which product each one is about, and sends the ones it finds
risky to a person. It runs on 3.5 million real complaints published by the US Consumer Financial Protection Bureau (CFPB).

## A bad release rolls itself back

A new release first answers 5% of the complaints. If it fails a check, all traffic returns to the old release. I
planted three bugs to test this, on a real cluster in GitHub Actions:

| Release | Result | Stopped after | Complaints it answered |
| --- | --- | --- | --- |
| Bug: cuts long complaints short | Rolled back | 50 s | 105 |
| Bug: slow answers | Rolled back | 50 s | 109 |
| Bug: one answer in ten fails | Rolled back | 51 s | 109 |
| A good retrained model | Live | | 1,474 |

From [this run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/52813022028), at 40 complaints
a second. [How the canary decides, and what it misses](docs/CANARY.md)

## A worse model never gets that far

Before the canary, a gate compares each new release with the live one on 8,829 complaints with known answers. I made
three bad releases to test it:

| Release | Result | Why |
| --- | --- | --- |
| Trained on shuffled labels | Blocked | F1 0.02 instead of 0.79 |
| Trained on almost only one product | Blocked | F1 0.13 instead of 0.79 |
| Sends too few unsure answers to a person | Blocked | Same F1, but 15.5% wrong answers that nobody reads, instead of 9.8% |

The limits come from measured luck: an equally good release is blocked 0.1% of the time.
[Limits and blind spots](docs/GATE.md)

The newest check asks whether risky complaints reach a person. An AI labeled 200 complaints for it, and no person has
checked those labels. It found that about half of the risky ones reach nobody. It also showed that its own limit is too
tight: the good retrained model passes on GitHub and is blocked on my laptop, because of one complaint.
[What it found](docs/GATE.md#what-the-risky-check-found)

Its first run also exposed a real bug: my training stopped too early, so every computer got a different model.
[What happened](docs/GATE.md#what-it-found-a-bug-in-the-training)

## The model gets worse with time

![Macro F1 by quarter on an even test set. Never retrained: from 0.78 at the start of 2022 to 0.72 at the end of 2025. Retrained every January: 0.78 at the end of 2025.](docs/images/quality.svg)

This is on a test set with the same number of complaints for each product, and retraining wins back 5 points there. On
the real mix, which is mostly credit reporting, quality falls just as much, but retraining wins back less than 1 point.
[Results and choices](docs/MODEL.md)

## How it works

```mermaid
flowchart LR
  data[CFPB's files] --> train[Train] --> gate[Gate]
  gate -->|worse| blocked[Blocked]
  gate -->|passes| canary[Canary: 5%, 25%, 50%]
  canary -->|passes| live[Live]
  canary -->|fails| old[Old release]
  live -.-> drift[Drift and quality drop] -.-> train
```

Dashed lines are not built yet.

- **Data:** one command rebuilds every data set from CFPB's files. GitHub does the same and compares the hashes.
  [More](docs/DATA.md)
- **Model:** TF-IDF and logistic regression, on purpose. It trains in three minutes on a laptop, so the work is in the
  platform.
- **Release:** one small file names the model, the settings, and how often it should agree with the live release.
- **Gate:** compares F1, unread mistakes and speed with the live release. It runs on every pull request.
- **Canary:** Argo Rollouts moves the traffic, Traefik splits it, and Prometheus measures errors, speed and agreement.

## What is next

1. Rules that miss fewer risky complaints, and a limit for that check that is wider than luck
2. Retraining that starts by itself when quality drops
3. A recorded run on Azure Kubernetes Service, set up with Terraform

## Run it

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest -q

uv run dvc repro   # 1.2 GB download, then about four minutes
uv run triage model train 2021-12 2025-03
uv run triage release gate releases/002.yaml
RELEASE=002 THRESHOLD=0.5 uv run triage serve models/2025-03
```

```sh
curl localhost:8000/decide -H 'content-type: application/json' \
  -d '{"id": 1, "text": "They repossessed my car although I had paid the late amount."}'
```

The cluster only runs in GitHub Actions: see [the workflow](.github/workflows/release.yml). Complaint text is never
committed.
