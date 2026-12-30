# Complaint triage platform

Tests, ships, watches and retrains a classifier for consumer finance complaints. The platform is the project; the
classifier is the workload that runs on it.

Work in progress. Done so far:

- [The data](docs/DATA.md): 3.5 million complaints with text, rebuilt from CFPB's own files with the same hashes
- [The classifier](docs/MODEL.md), and how it gets worse from 2022 to 2026 when nobody retrains it
- [The canary](docs/CANARY.md): on a real cluster, three releases with planted bugs were rolled back about 50 seconds
  after their first complaint, and a good one went live

Next are the gate that checks a release before it gets traffic, the screens, and automatic retraining. The plan is in
[docs/superpowers/specs](docs/superpowers/specs/2026-12-29-complaint-triage-platform-design.md).
