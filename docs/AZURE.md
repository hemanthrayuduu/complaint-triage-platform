# The run on Azure

The canary normally runs on a throwaway cluster on GitHub, which is free. This runs the same releases once on a real
cluster in Azure, films the dashboard and removes everything again.

**Not run yet.** The results will be added here.

## What a run does

1. The owner starts the workflow `Azure` and approves it.
2. Terraform creates an image registry and a Kubernetes cluster with one machine (`infra/cluster`).
3. The same scripts as on GitHub start the service, put release 001 live and try four releases. Three have a planted bug.
4. Every two seconds the dashboard is photographed. The pictures and the numbers behind them are kept.
5. A separate job deletes everything, also when the run fails or is cancelled. It fails if anything is left.

## What it costs

Public prices for Spain Central in US dollars, December 2026. A run should take less than an hour.

| What | Price |
| --- | --- |
| Virtual machine, `Standard_D4s_v4` | $0.214 an hour |
| Kubernetes, free tier | $0.050 an hour |
| Load balancer and public address | $0.030 an hour |
| Disk, 64 GB | $0.015 an hour |
| Image registry, Basic | $0.167 a day |
| **One run of an hour** | **about $0.50** |

If the clean-up ever failed and nobody noticed, it would cost about $7.60 a day. A budget sends the owner an email when a
month reaches $3, about a day late.

## Who can do what

- **No password is stored.** GitHub signs in with a token that is valid for one job. Azure only accepts it from this
  repository and from two environments: `azure`, which waits for approval, and `azure-cleanup`, which doesn't.
- **GitHub can only change the group `triage-demo`,** which is empty between runs. It can't give rights to anyone. The
  cluster's identities and their rights are made once during the setup.
- **Nobody can reach the service from the internet.** The sender runs inside the cluster, and the dashboard is filmed
  through a tunnel.

This cluster lives for less than an hour. One that stays would also need sign-in through Entra ID instead of the admin
certificate, a closed list of addresses that may reach the Kubernetes API, more than one machine, and Terraform's state in
a shared, locked place.

## Setup, once

It costs nothing and needs `az`, `gh` and Terraform 1.17. The Azure account has to own the subscription.

```bash
export ARM_SUBSCRIPTION_ID=...  # named here because the default of az may be another one
for service in Network Compute ContainerService ContainerRegistry ManagedIdentity Consumption; do
  az provider register --subscription "$ARM_SUBSCRIPTION_ID" --namespace "Microsoft.$service" --wait
done
terraform -chdir=infra/setup init
terraform -chdir=infra/setup apply
infra/setup/github.sh
```

Then start it with `gh workflow run azure.yml` and approve it on GitHub.

To remove a run by hand, use `infra/cleanup.sh`. To remove the setup too, `terraform -chdir=infra/setup destroy`.
