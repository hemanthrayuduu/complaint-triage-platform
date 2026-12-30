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
Before it gets any traffic, both answer a month of real complaints that neither learned from: 92.2% get the same product
and 88.4% the same need for a person. The canary allows 2 points less than that, plus three standard errors for luck.
A fixed limit such as 95% would roll back every good retrained model.

**The comparison happens outside the service.** For each complaint the new release answers, the sender asks the live
release too. A bug in the new release can't hide itself this way.

## How good are the two agreement checks?

`uv run triage release simulate releases/002.yaml` plays them 2,000 times on 24,000 complaints from May to December 2025
(`reports/canary_limits.json`).

| Release 002 | Rolled back |
| --- | --- |
| As it is, a good release | 0.1% |
| Text cut to 200 characters | 100% |
| Text cut to 300 characters | 100% |
| Text cut to 500 characters | 7% |
| Text cut to 1,000 characters | 0.2% |

**A mild bug gets through.** Half of all complaints are longer than 731 characters, and still a cut at 500 changes few
answers: the start of a complaint usually says what it is about. Tighter limits would catch more of these, and would
also stop more good releases.

**The first design was wrong.** It compared the share of complaints that go to a person with a share measured a month
earlier. That share moves by itself from month to month, and an early version of this simulation showed that 17% of good
releases would have been rolled back. Comparing both releases on the same complaints removed the problem.
