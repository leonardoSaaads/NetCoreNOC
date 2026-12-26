# 542. Kubernetes: a leader and a standby, a chart, and traps taken in the order they happened

Release: v0.31.0

- **Context**: stage 2 of `docs/plans/kubernetes.md` at `0006424`, with the owner's
  choices: a cluster managed **from inside and from outside** the network the NOC watches (an
  attack on the provider must not leave it blind), nodes on cgroup v2, CloudNativePG with three
  instances and a synchronous replica, backups through the Barman Cloud plugin to S3, GCS, Azure or
  an S3-compatible store on the organization's own servers (SeaweedFS: MinIO's community edition
  was retired), secrets from the organization's vault, traps over a UDP load balancer that keeps the
  device's address, and the console through Gateway API — **designed with great care**, and great
  care with the traps that raise a problem and the ones that say it is over. The target: 99.9 %.
- **Decision**:
  1. **A leader and a standby** (`engine/operate/takeover.py`, `store/standby.py`, migration
     0059). The schema's instance lock still decides who leads; with `NETCORENOC_STANDBY=1` a
     second appliance **waits** for it instead of stopping. While it waits it answers `/healthz`
     with 200 and everything else with 503 (`crosscutting/standby_http.py`), reports itself in
     `appliance_instance`, and **hands over what its own spool still holds** (`spool_handoff`, in
     the transaction that moves its cursor past it — once, and never replayed by itself again).
     It also waits out a database not up yet and a schema the migration Job has not created
     (`takeover.open_store`): a pod that exited on a first install would never be Ready, and an
     orchestrator that waits for it would never run the Job. After a database failover the
     standby does not try the lock for 30 s, so the leader keeps it.
  2. **The leader watches its own lead**: a heartbeat row, and a **step-down** (the process exits,
     its orchestrator restarts it as a standby) when it lost the lock or has not reached the
     database for `NETCORENOC_WATCHDOG_S` (the chart: 60 s, longer than a CloudNativePG
     failover). A partitioned pod must not go on receiving traps nobody classifies. The new leader
     ends what the previous one left running (agent runs, model searches) and drains what was
     handed over into its own spool. **Settings → System → Availability** shows the instances and
     hands over on purpose, after a step-up.
  3. **Traps in the order they happened** (`store/alarms.py`). A proxy's spool drained after its
     link came back, a standby's spool handed over, a batch replayed after a database failover:
     traps arrive out of order. A raise older than the alarm's last trap — a clear included, which
     sets `last_seen` to its own time — only counts; a clear older than the last raise does not
     close the alarm. Both compare times on **the receiver's clock**: a hand-clear (the
     appliance's clock) is never compared, so a proxy whose clock runs behind can never swallow a
     real new fault — at worst an alarm reopens, visibly. Each spool has its own cursor
     (`engine/operate/spoolid.py`), so two pods' volumes are never confused.
  4. **Both pods are Ready; a label says who leads.** Readiness is `/healthz`. The leader labels
     its own pod `netcorenoc-role=leader` and the others `standby` (only while its heartbeat is
     fresh); a standby labels itself `standby`. The Services select the label. A standby that was
     never Ready would stall a StatefulSet's rolling update and make the PodDisruptionBudget refuse
     every drain — the pattern CloudNativePG and Patroni use for the same reason. The pod's token
     may only `get` and `patch` the StatefulSet's own pods and `patch` their `resize`, by name
     (`crosscutting/kube.py`: no client library, the token re-read on every call).
  5. **The pods' size, edited in place** (the owner's choice). Settings → System → Availability
     saves CPU and memory (step-up, audited `instance.resize`); the leader applies them to every
     pod through `pods/resize` (in-place resize is GA since Kubernetes 1.35), keeping the
     Guaranteed QoS class, and re-applies them every 10 s (`engine/operate/pods.py`). The
     StatefulSet is not patched: the chart's value is the size a new pod starts at.
  6. **Behind a proxy**: `NETCORENOC_TRUSTED_PROXIES` names the proxies whose `X-Forwarded-For`
     and `X-Forwarded-Proto` are believed (normalised CIDRs, refused by name), so a sign-in is
     throttled and audited by the client's address, and the second-factor cookie is `Secure`
     behind TLS. uvicorn keeps an idle connection 75 s, longer than the Gateway's 60 s, so the
     proxy, never the appliance, closes one first. The URL helpers moved to `crosscutting/dburl.py`.
  7. **The chart** (`deploy/helm/netcorenoc`, Helm 4, Kubernetes 1.35+). A StatefulSet of two
     pods (parallel start, required anti-affinity, zone spread, restricted Pod Security, a volume
     each, retained); the key files and the runtime role's password **never generated by the
     chart** — External Secrets (immutable target, kept when the vault entry vanishes) or Secrets
     made with SOPS or Sealed Secrets; a CloudNativePG `Cluster` (no superuser, TLS-only `pg_hba`,
     the runtime role managed by the operator) with an `ObjectStore` and a nightly
     `ScheduledBackup` through the plugin; the migration Job as the schema's owner in a hook; the
     trap Service (`externalTrafficPolicy: Local`, source ranges; MetalLB on own servers); the
     PodDisruptionBudget; NetworkPolicies; and a ServiceMonitor on the leader's Service (a
     standby answers 503), a PodMonitor, the repository's alert rules with the SLO's budget, and a
     Probe. `values.schema.json` refuses a misspelt value.
  8. **Gateway API, two ways in** (`templates/gateway.yaml`, `templates/tls.yaml`): an internal
     and an external Gateway, each with its own load balancer, address, hostname and cert-manager
     certificate, one HTTPS listener and no plain-HTTP port; routes from the release's namespace
     only; `/api/events` never cut, everything else at 300 s; HSTS. With Envoy Gateway: TLS 1.2+,
     encoded slashes refused, slow requests cut (ClientTrafficPolicy); only the listed networks
     reach a route — required for the external one (SecurityPolicy); a connection refused retried,
     and the external way in rate-limited (BackendTrafficPolicy); the client's address kept
     (EnvoyProxy, `externalTrafficPolicy: Local`). The Gateway speaks TLS to the appliance and
     verifies it (BackendTLSPolicy, the release's own CA by default).
  9. **What the failover drills found, and the fixes** (the lab: `deploy/helm/lab`, three zones).
     *Make before break*: the old leader keeps its receiver until its successor's label holds the
     trap Service, and the Services publish addresses not yet Ready, so a switch leaves no moment
     with nobody listening. *Probes on a thread of their own* (`standby_http.ProbeServer`), whose
     socket uvicorn takes over: a takeover's first seconds block the event loop, and a probe that
     waits behind it restarts a healthy pod. *The hand-over drained on its own path*: the standby's
     spool was replayed through the proxy's intake and refused as unknown. *A clear before its
     raise* (migration 0060, `alarm_early_clear`): a clear that ends no alarm is kept for a while,
     and the older raise that arrives after it is stored already cleared. *The varbind profiler*
     scored every pair against every class on each flush, so after a takeover reloaded 8496 rows the
     leader's loop stopped 2.2 s every 7.9 s; it keeps an index per element and reloads at most the
     32 busiest rows per element and class (`varbind_profile.py`, `store/entities.py`). *A frozen
     node kept the lock for good*: its kernel still answers TCP keepalives, so neither the database
     nor the standby saw it go; the leader's writer session now carries `idle_session_timeout` and
     `idle_in_transaction_session_timeout` of `watchdog_s` (`store/db.py`), so the database ends a
     session silent that long and the lock goes with it — the leader is never silent that long while
     alive (its heartbeat), and the CLI's sessions do not carry it. *The Availability page under
     CloudNativePG*: replica lag read from the operator's `Cluster`, backup status from the plugin's
     `ObjectStore`, "N synchronous, a commit waits for K of them" from the quorum it reads
     (`availdb.py`), and `CONNECT` granted to the runtime role where `PUBLIC` lacks it
     (`store/privileges.py`).
  10. **A real restore through the chart** (`database.cnpg.restore`): the cluster bootstraps from
     the archive (`recovery` from the plugin, to a moment or the end of the WAL) instead of an empty
     database, the owner keeps its name with a new generated password, and the chart refuses an
     archive folder equal to the one restored from. A new install, because CloudNativePG reads the
     bootstrap once.
  11. **Measured** (lab, 10 trap pairs a second, a linkDown and its linkUp 0.5 s apart): leader
     pod deleted — direct UDP 4 of 400 raises lost, all in the 0.3 s MetalLB took to move the
     address; through a broker proxy none. Leader's node killed: lock at +2.0 s. Leader's node
     frozen: lock at +60.7 s (before the fence: never, until the node was back). Database primary
     deleted: nothing lost, the writer back at +8.3 s. Point-in-time restore into a new cluster:
     healthy in 61 s, matching its target; through the chart, 70 s. NetworkPolicy, enforced by
     Calico (kindnet cannot on a kernel without `CONFIG_NFT_QUEUE`) with egress restricted: the
     Gateway's proxies and the devices get in, a database pod, the other appliance pod and another
     namespace do not; the appliance reaches DNS, the database and the API server only, and a
     hand-over still relabels the pods.
- **Rejected**: one pod (an outage per node lost); readiness on the lock (above); the chart
  generating secrets (new ones on every GitOps sync, gone on uninstall — and the key files make
  the database readable); Ingress (ingress-nginx retired in March 2026); Gateway API for traps (UDP
  through a proxy loses the device's address, which the allowlist and each element's identity
  need).
- **Consequences**: `runner.py`, `main.py`, `crosscutting/settings.py`, `kube.py`, `dburl.py`,
  `standby_http.py`, `audit.py`, `audit_sections.py`, `rbac/settings_map.py`;
  `engine/operate/takeover.py`, `pods.py`, `spoolid.py`, `intake.py`, `availdb.py`,
  `availability.py`, `listening.py`, `occurrence.py`, `engine.py`, `engine_base.py`;
  `engine/correlate/varbind_profile.py`, `severity.py`; `ingest/worker.py`, `brokerports.py`;
  `store/standby.py`, `lifecycle.py`, `alarms.py`, `errors.py`, `db.py`, `cli.py`, `entities.py`,
  `privileges.py`, `retention.py`; migrations 0059 and 0060; `api/settings/availability.py`,
  `api/access/two_factor.py`; the console's `availcluster.js`; `deploy/helm/` (the chart and its
  lab); `docs/install.md`, `runbook.md`, `configure.md`, `troubleshoot.md`. Tests:
  `tests/store/test_standby.py`, `test_alarm_order.py`, `tests/ops/test_takeover.py`,
  `test_pods.py`, `test_availdb.py`, `tests/ingest/test_spoolid.py`, `test_varbind_profile.py`,
  `test_broker_intake.py`, `tests/correlation/test_state_clear.py`, `tests/repo/test_chart.py`,
  `tests/api/settings/test_availability_api.py`. Two `/api` routes (the hand-over, the pods' size)
  and one console module; the src, console and behaviour pins move.
