# Complaint triage platform: version 1 design

Status: approved by the owner on December 29, 2026.

## Context

The platform is the project and the classifier is only its workload. It has to show that a bad release is caught and rolled back by itself, and that quality lost to drift is won back by retraining.

**Owner's choices**
- Scope: phases 1-4 plus 7. The drafting agent (6), GPU model (5) and second cloud (8) get their own plans later.
- Cluster: free temporary cluster in GitHub Actions for every pull request, real AKS only for short recorded runs.
- Test labels: AI suggests, the owner confirms. Changed on December 31: an AI makes them, see the end of this page.

**Finished when**
1. A bad pull request is blocked by the gate.
2. A planted bad release rolls back with nobody touching it, on video.
3. One full drift, retrain, gate, promote cycle runs by itself.
4. The README reports detection and rollback time, macro F1 before, during and after drift, and planted releases caught.

## Findings that shaped the design

| Finding | Change |
| --- | --- |
| CFPB's archive files already hold product, issue, dates and complaint ID next to the text | No join, no third-party package. The files are frozen, so hashes make the rebuild exact |
| The Azure subscription is limited to a few regions and to 6 CPUs, and can't get more. In Canada Central its limit is above zero only for small burstable machines, which AKS does not accept for its system nodes | Spain Central, which allows one `Standard_D4s_v4` node (4 CPUs, 16 GB). That is the size of the GitHub machine the canary already runs on |
| ingress-nginx is archived | Traefik splits the canary traffic |
| The development machine has 8 GB of memory | No local cluster. Data and training run locally, cluster tests on GitHub runners |

## Design

```
CFPB files -> data build -> train -> release bundle -> gate -> canary 5% -> 25% -> 50% -> live
                              ^                          |          |                      |
                              |                       blocked    rolls back                v
                              +---- drift AND quality drop <---- monitoring <---- replay, month by month
```

**Data.** Files for May 2018 to April 2026, about 1.2 GB zipped, read without unpacking. Train on 2019-2021, replay from January 2022 to April 2026.
- Nine stable products. The build stops on any product name it does not know.
- Near duplicates are grouped, and a group never sits in both training and test data.
- DVC runs the steps and records hashes.
- The public repo holds complaint IDs, labels and hashes, not complaint text.

**Model.** TF-IDF with logistic regression, calibrated confidence, sampled evenly by product. It predicts product and issue; only product is gated. Fraud, legal threats, hardship and low confidence go to a person.

**Release.** One file, `releases/NNN.yaml`, names the model version and hash, category map, confidence threshold, risk rules, test set version and code image. `models.yaml` lists the complaints each model learns from. The data is fixed by hashes, so a model is trained again instead of stored, and MLflow is not needed.

**Test sets**
- *Gold, 200 complaints labeled by an AI:* product and a risky yes/no. 500 were chosen, and the first 200 in random order are labeled. At any replay month the gate uses only complaints received before it, so nothing leaks from the future.
- *Large held-out set, about 1,000 per product, CFPB labels:* for overall F1 and per-product checks. The labels exist already, and 200 are too few for this.

**Gate, candidate against live**

| Check | Blocks when |
| --- | --- |
| Macro F1, large set | More than 1 point lower. `docs/GATE.md` has the measured luck behind the limits |
| F1 per product, large set | Any product drops more than 3 points |
| Risky complaints not sent to a person, AI labels | More than 3 more (first: any increase). Reported with the number of risky complaints, because there are few |
| Wrong product and no person reads it, large set | More than 1 point more often. Added because a threshold that is too low does not change F1 |
| Slowest 5% response time | Over 100 ms |

**Canary (Argo Rollouts with Prometheus).** Checks errors, latency, and agreement with live on product and on whether a person is needed, after a minimum number of complaints. Both agreements are measured on the same complaints. Expected agreement comes from what was measured for that release before it gets traffic. With a fixed limit, a good retrained model would be rolled back just for being different. Details and limits: `docs/CANARY.md`.

**Drift.** The population stability index measures changes in complaint mix and confidence. CFPB labels stay hidden for one replay month. Retraining starts only when drift and a quality drop appear together. The quality drop is measured on an even sample of labeled complaints, because a month of real traffic has only about 25 complaints of the rarest products. It uses recent labeled months plus a fixed slice of old data.

**Planted bad releases (6).** Three the gate should catch: shuffled labels, one-product training, threshold too low. Three only the canary can catch: text cut short in serving, slow responses, random errors.

**Screens.** One labeling page (React). Grafana shows the canary and drift. A release control screen comes last, if there is time.

**Left out of version 1:** Service Bus, KEDA, Azure ML, Key Vault, LangGraph, vLLM. Nothing here needs them yet.

## Build steps, one pull request each

| # | Build | Done when |
| --- | --- | --- |
| 1 | Repo, design doc, CI | Checks pass on an empty package |
| 2 | Data build (`triage/data/`) | Two builds give identical hashes; counts match the source files |
| 3 | Model and offline replay (`triage/model/`, `triage/replay/`) | Product, issue, risk reasons and confidence come out for one complaint; F1 is plotted from 2022 to 2025. **Checkpoint, see below** |
| 4 | Labeling page and suggestions (`triage/labels/`, `gold/`) | 200 are labeled |
| 5 | Service, cluster, canary (`triage/serve/`, `deploy/`) | Good releases go live and the three canary-type bad ones roll back in GitHub Actions |
| 6 | Release file and gate (`triage/release/`, `releases/`) | A deliberately bad pull request is blocked and stays open as the example; the three gate-type bad releases fail |
| 7 | Drift and retraining | One cycle runs by itself on the temporary cluster |
| 8 | Terraform, Grafana dashboard and one AKS run (`infra/`) | Same demo on AKS, recorded, then everything removed |
| 9 | README, failure write-up, short video | Every number links to the run it came from |
| 10 | Only if there is time: release control screen (`web/`) | It shows what is live, whether the canary is healthy, and what broke |

**Changed on December 29, after step 3.** The canary now comes before the gate, because it does not need the labels and
labeling takes days. Whether the Azure subscription can run AKS at all is checked before the canary is built, not at
step 9. Steps 5 and 6 swapped numbers.

**Changed on December 29, after step 5 and a review of what was left.** The owner agreed to a smaller version 1: 200 labels instead
of 500, no inbox screen, and a video instead of a demo site. The gate uses CFPB's own labels for F1, so labeling does not
hold it up. The labels are for what CFPB does not record: whether a risky complaint reaches a person. The Azure run
stays, because the development machine can't run a cluster and the video needs one.

**Changed in step 5.** The canary no longer compares the share of complaints that go to a person with an earlier
month. In a simulation that would have rolled back 17% of good releases.

**Changed on December 31, step 4.** The owner chose to have an AI make all 200 labels. No person has checked them, and every
page that uses them says so. The labeling page stays for anyone who wants to check them; its answers go to a separate
file.

**Changed on December 31, step 6.** The owner agreed to wider risk rules, although people then read about half of all
complaints instead of a third, and to a risky limit of 3 more instead of none. `docs/GATE.md` has the reasons.

**Changed in step 7.** Evidently was planned for measuring drift, but its newest version does not start with the current
pandas. The index it would have reported is five lines of code. The rules and results are in `docs/RETRAINING.md`.

**Checkpoint after step 3.** A simple classifier may barely get worse over time. If macro F1 falls by less than about 3 points, the owner sees the curve before the retraining step is built. Limits are not adjusted to create a better story.

## Rules

- Merges to `main` are the owner's call. Work arrives as pull requests.
- The first 50 test complaints are labeled without a suggestion, so the README can say how often the owner and the AI agree.
- Azure runs are short, in their own resource group, with a budget alert, and removal runs even when the demo fails.
- GitHub signs in to Azure through a managed identity. No cloud password is stored.

## Checking it works

- **Each pull request:** `uv run ruff check .`, `uv run pytest -q`, `npm test`, `npm run build`, then the gate on 50 complaints.
- **Data:** GitHub rebuilds everything from CFPB's files on another kind of computer and compares the result with `dvc.lock`; a test proves no duplicate group crosses the split.
- **Gate:** the live release against itself passes; each of the three gate-type bad releases fails for the right reason.
- **Canary:** in GitHub Actions, a good release reaches 100%, and each canary-type bad release returns to the old one without a manual step. Times come from cluster events.
- **Drift:** replay across the drift period, then confirm alert, retrain, gate and promotion in order, with F1 on both all complaints and unseen templates.
- **AKS:** after removal, list the resource group and confirm it is gone.

## After version 1

A small open model tuned with LoRA on a GPU, compared with this classifier on quality and cost. The release file already
has room for an adapter and base model version. The drafting agent and a second cloud follow, each with its own design.
