# The canary

A new release first answers a small share of real complaints. If a check fails, all traffic goes back to the old release
without anyone doing anything.

```
5% of traffic   -> 100 complaints   -> checks
25%             -> 500 complaints   -> checks
50%             -> 1,000 complaints -> checks -> live
```

Traefik splits the traffic, Prometheus counts, and Argo Rollouts decides. A release is one file in `releases/`. It names
the model and its settings, and the model is its own image, so new code and a new model can be released separately.

## The checks

| Check | Rolls back when |
| --- | --- |
| Errors | More than 2% of answers fail |
| Speed | More than 5% of answers take over 100 ms |
| Same product as the live release | The share is lower than expected |
| Same need for a person as the live release | The share is lower than expected |
| Enough complaints | They do not arrive within five minutes |

**What is expected comes from the release file.** Release 002 has a newer model, so it should differ from 001 sometimes.
Before it gets any traffic, both answer a month of real complaints that neither learned from: 81.8% get the same product
and 96.0% the same need for a person. The first number is low because one mass letter made up about a quarter of that
month. The old release often gets it wrong, and the new one gets it right.

The canary allows 2 points less than that, plus three standard errors for luck. A fixed limit such as 95% would roll
back every good retrained model.

**The comparison happens outside the service.** For each complaint the new release answers, the sender asks the live
release too. A bug in the new release can't hide itself this way.

## Tried on a cluster

Every pull request that changes the service, the model or a release starts a throwaway Kubernetes cluster on GitHub. It
puts release 001 live and then tries four more. Three are builds of 002 with a planted bug. These results are from
[one run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/53077569610), saved in
`reports/canary.json`.

| Release | Result | Failed check | Stopped after | Last complaint after that | Complaints it answered |
| --- | --- | --- | --- | --- | --- |
| Cuts text to 200 characters | Rolled back | Same need for a person: 78.6%, needs 88.1% | 50 s | 4 s | 110 |
| Takes 0.3 s longer | Rolled back | Within 100 ms: 0%, needs 95% | 52 s | 4 s | 112 |
| Fails one time in ten | Rolled back | Errors: 13.5%, at most 2% | 50 s | 4 s | 109 |
| 002, a good release | Live | None | 124 s | | 1,519 |

Times are measured from the complaints themselves and are exact to about 2 seconds. "Stopped after" starts at the first
complaint the release answered.

**The time depends on the traffic.** The cluster gets 40 complaints a second, so a release at 5% needs 50 seconds to
answer 100. With less traffic it would take longer, but still about 100 complaints would be affected.

**A dashboard shows it live.** Every cluster gets Grafana with the traffic of each release and the four checks. This is
[another run](https://github.com/hemanthrayuduu/complaint-triage-platform/actions/runs/53088958256) of the same
four releases:

![Dashboard of one run. Three releases with a planted bug each get 5% of the complaints and lose them again when a check fails. Release 002 then goes from 5% to 25%, 50% and 100%.](images/dashboard.png)

To film a run, start the workflow by hand with `gh workflow run release.yml -f record=true`.

## How good are the two agreement checks?

`uv run triage release simulate releases/002.yaml` plays them 2,000 times on 24,000 complaints from May to December 2025
(`reports/canary_limits.json`).

| Release 002 | Rolled back |
| --- | --- |
| As it is, a good release | 0.4% |
| Text cut to 200 characters | 100% |
| Text cut to 300 characters | 100% |
| Text cut to 500 characters | 100% |
| Text cut to 1,000 characters | 73% |

**A mild bug can get through.** A cut at 1,000 characters is missed about a quarter of the time, because the start of a
complaint usually says what it is about. Tighter limits would catch more of these, and would also stop more good
releases.

**The first design was wrong.** It compared the share of complaints that go to a person with a share measured a month
earlier. That share moves by itself from month to month, and an early version of this simulation showed that 17% of good
releases would have been rolled back. Comparing both releases on the same complaints removed the problem.
