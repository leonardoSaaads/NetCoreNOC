# 558. On Kubernetes the site search runs as a Job, in a pod of its own

Release: v0.31.0

- **Context**: the site search (#413) fits in a child process of the leader, so on Kubernetes the
  fit and the trap receiver share the leader pod's CPU limit, and a fit can slow classification
  (the plan's open item: "site training as a Job"). Kubernetes' answer for finite work is a
  `batch/v1` Job: its own requests and limits, `activeDeadlineSeconds`, `backoffLimit`,
  `ttlSecondsAfterFinished`; a ValidatingAdmissionPolicy (CEL, GA since 1.30) can hold a create
  right that RBAC cannot limit by name to one shape.
- **Decision**:
  - The chart renders the search's Job as a template (a ConfigMap, JSON) and mounts it in the
    appliance (`NETCORENOC_SEARCH_JOB`). With it, the leader's runner (`engine/model/search_job.py`)
    creates one Job per run, named `<release>-search-<run>` so a new leader finds the old one's,
    with the run's label, argument and a deadline of the budget plus 15 minutes; it reads the
    template again for each run.
  - The Job runs `python -m netcorenoc search run <id>`: the same `site_search.Runner`, in the pod,
    to the run's end — rows, trials, judgement, `model_version`, the run's status. It never
    activates the model. It reads an admin's stop from the database every two seconds; a
    `SIGTERM` (a drain, a deleted Job) ends the run as `failed`, saying so, and keeps no model
    fitted in a hurry.
  - The leader fails the run when Kubernetes says the Job failed (its reason: a deadline, a lost
    pod), when it ended without writing a result, or when it was deleted by hand; a stopped run's
    Job still active a minute later is deleted (`Background`).
  - The pod: the appliance's image and runtime role, an account of its own with no token and no
    Role, `restricted` security context, requests 250m/1Gi and limits 1 CPU/1Gi, and a preference
    for a node the leader is not on. A NetworkPolicy lets nothing in and, with egress restricted,
    only DNS and the database out.
  - The appliance's Role gains `create`, `get` and `delete` on Jobs; the admission policy refuses
    any Job its account sends that is not the template: the release's image and the search
    command, the search's account without a token, the database's two Secrets and nothing else
    mounted or read into the environment, no host namespace, no privilege.
  - Compose and a chart with `search.job.enabled: false` keep the child process; a template that
    cannot be read is logged and the search runs in-process.
  - **No Kubernetes call under the ingest lock**: the leader's runner makes its API calls in a task
    of its own, and the next tick writes what it found; the first lab run made them under
    `store.lock` every 5 s.
  - **The league's judge recomputes only when something it judges on changed** (labels, members,
    champion, pin, which members are over the latency budget): `choose` is deterministic, and the
    lab measured 21 s of it on 24 000 labels at the leader's 500m, every five minutes — the
    receiver fell 13–30 s behind each time, with or without a search. Its rows are built off the
    event loop, and the shadow fit runs half a period after it, never on the same tick.
  - The Job prefers a node without the leader, then one without the database's primary.
- **Consequences**: the lab — three k3s servers (2 CPUs, 4 GiB), the leader's pod at 500m, 20 traps
  a second through a broker proxy, a search of 24 000 labelled rows and 6 minutes of budget:

  | Phase | Oldest trap waiting | p95 at the end | Over the KPI target | Trials |
  |---|---|---|---|---|
  | traps only, before | 13 s (the judge) | 7.5 s | 0 | — |
  | search in the leader's pod | 104 s | 103 s | 5 782 | 24 |
  | search as a Job | 30 s (the judge) | 1.9 s | 0 | 56 |
  | search as a Job, the judge fixed | 3.4 s | 1.6 s | 0 | 56 |

  The leader stayed near 300m of its 500m while the Job used a whole core on another server
  (noc-1: neither the leader's nor the primary's). The admission policy admitted the template and
  refused ten altered Jobs (another name, image, command, account, a token, the keys' Secret, a
  Secret in the environment, the host's network, privilege, a second container). Tests:
  `tests/model/test_search_job.py` (the leader against a fake API server; the Job's side running the
  real search, a `SIGTERM`, the lock), `tests/model/test_league.py` (the judge recomputes only on a
  change), the chart's render in CI.
