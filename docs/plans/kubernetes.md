# Kubernetes: the production path for 99.9 %

**Status:** stage 2 **built** (ADR #542, unreleased): the standby mode and its watchdog, the chart
(`deploy/helm/netcorenoc`) and its three-zone lab (`deploy/helm/lab`), where the failovers below were
measured. Since ADR #543 it is **the default installation** (`README.md`, `docs/install.md`);
Compose (`docker-compose.yml`) stays the single-host path. Stage 3 — review and deeper tests — is
section 7, with what each item became.

## 1. The target

99.9 % of a year is **8.8 hours down at most**. Down means: traps not received, or received and not
classified; the console unreachable; the NOC's loops (cases, agents, mail, routines) stopped.
Compose on one host reaches 99 % (ADR #540: restart, outside probe, backups with PITR, a rehearsed
restore). 99.9 % needs a second node for the database **and** for the appliance, and a failover
measured in seconds rather than a restore measured in hours.

## 2. What Kubernetes replaces, and what it does not

| Today (Compose) | On Kubernetes | Kept from the code |
|---|---|---|
| `postgres` service, one volume | **CloudNativePG** `Cluster`: 3 instances, synchronous replica, automatic failover, `-rw` Service | the multi-host DSN follower (`store/failover.py`) is not needed behind `-rw`, and stays for other managers |
| `db-secret` generates passwords | CNPG-generated role secrets, or **External Secrets** from the organisation's vault | `NETCORENOC_DATABASE_PASSWORD_FILE` reads a mounted Secret unchanged |
| `backup` service (`pg_receivewal`, `pg_basebackup`, `pg_dump`) | **Barman Cloud plugin** (CNPG-I) to object storage: WAL archive, base backups, `ScheduledBackup`, PITR | `backup_run` records: the plugin's status replaces the sidecar's rows; Settings → Availability reads it |
| `restart: unless-stopped`, one host | a **StatefulSet** of 2 replicas, `PodDisruptionBudget`, topology spread across nodes | the instance lock (a session advisory lock) stays the leader election |
| the spool on a named volume | a **PVC per pod** (`volumeClaimTemplates`) | the spool and its replay, unchanged |
| `secret.key` / `secrets.key` on volumes | two Kubernetes Secrets (or External Secrets), mounted read-only | `NETCORENOC_SECRET_KEY_FILE`, `NETCORENOC_SECRETS_KEY_FILE` |
| Compose healthchecks | `startupProbe` and `livenessProbe` on `/healthz`, `readinessProbe` on `/readyz` | both endpoints, unchanged |
| `deploy/monitoring/` (Prometheus files) | `ServiceMonitor` and `PrometheusRule` (kube-prometheus-stack) | `/api/metrics` and the 18 alert rules, converted |
| TLS in the process or a reverse proxy | Gateway API with cert-manager | `NETCORENOC_TLS_*` for clusters without an ingress |
| site training and the offline reports run inside the appliance's process | a **Job** with its own CPU and memory, so a model fit never throttles the receiver — site training since ADR #558 (104 s → 3.4 s of oldest wait in the lab); the reports still in the appliance | `engine/model/search_job.py`; `engine/model/*_fit.py`, `engine/report/` unchanged |
| UDP 162 published on the host | `Service` type `LoadBalancer`, `externalTrafficPolicy: Local` (keeps the device's source address, which the allowlist and the element's identity need: `ingest/receiver.py`) | the receiver, unchanged |

## 3. The appliance, active-passive (built)

Carried over from the high-availability plan (ADR #540), phases 3 and 4. How each was built, where it
differs from the plan, is in ADR #542:

- **Standby mode.** Instead of refusing when the instance lock is held, a pod waits for it. While it
  waits it binds no trap port and runs no loop; `/readyz` answers 503, so the Service sends it
  nothing. Holding the lock, it starts everything.
- **Watchdog.** A leader that cannot reach the database for longer than the failover time stops
  receiving and stops its loops, so a partitioned pod cannot keep acting.
- **The spool across a failover.** Acknowledge a proxy's batch only once it is classified (a proxy
  then resends after a failover; batch numbers make a resend harmless), or let a pod that comes back
  as a standby forward what its spool still holds to the leader.
- **Takeover hygiene.** The new leader ends at once every run the old one left `running`.
- **Settings → High availability**, read-only: this pod (leader or standby, since when), the other,
  the database's primary and lag, the last failover, measured availability, the last backup and
  restore drill; one action, *Hand over to the standby*, behind a step-up. Never *force promote*.
- **Settings → System → limits, editable.** Stage 1 shows every effective setting and the container's
  CPU and memory limits read from cgroup v2. Editing them belongs here: a Kubernetes API call with a
  `Role` that may patch only this StatefulSet's resources, audited, behind a step-up.

Targets: failover in 30 to 90 seconds; nothing committed lost; no proxied trap lost; direct UDP traps
lost only for the seconds of the switch. **Met** in the lab: a deleted leader replaced in about 1.5 s,
a lost node in 2 s, a frozen one in `watchdogSeconds` (60 s); a database failover lost nothing; through
a broker proxy no trap was lost; direct UDP lost only the switch's seconds. Built differently from
the list above: both pods are Ready and a label says who leads (a standby never Ready stalls a
rolling update and every drain); the standby hands its spool over through the database; the page is
Settings → System → Availability; the pods are resized in place (`pods/resize`), not by patching the
StatefulSet.

## 4. Deliverables

1. `deploy/helm/netcorenoc/` — one chart (Helm 4, published as an OCI artifact, installed by
   digest). Every situation `docker-compose.yml` comments in place is a value here: managed database
   instead of CloudNativePG, TLS, high trap port, broker ports, Ollama, resources, replicas.
2. `values.yaml` documented line by line, the way `docker-compose.yml` is: each option commented
   with the situation it is for.
3. The standby mode and watchdog (section 3), with tests.
4. A failover lab: kind or k3d with three nodes; kill the leader pod, then its node; fail
   PostgreSQL over; check the standby leads within the target, no proxied trap is lost and no case
   opens twice. The signal flow (trap → situation → NOC case → alert) checked end to end, through a
   broker proxy.
5. `docs/install.md` gains the Kubernetes path; `docs/runbook.md` its failover and restore.

## 5. Choices for the owner (stage 2), and what they chose

1. **Cluster**: managed (EKS, GKE, AKS) or self-hosted (k3s, Talos, RKE2). The NOC should not run on
   the infrastructure it monitors.
2. **Object storage for backups**: S3, GCS, Azure Blob or MinIO.
3. **Secrets**: External Secrets with the organisation's vault, or Kubernetes Secrets encrypted at
   rest (Sealed Secrets or SOPS in Git).
4. **UDP load balancer**: the cloud's, or MetalLB on bare metal.
5. **Ingress**: Gateway API (Envoy Gateway, Cilium, NGINX Gateway Fabric) with cert-manager.
   Not ingress-nginx: retired in March 2026, no fixes since.

Chosen: a cluster managed **from inside and from outside** the network the NOC watches (an attack
on the provider must not leave it blind: two Gateways, each with its own address); nodes on cgroup
v2; CloudNativePG with three instances and a synchronous replica; the Barman Cloud plugin from the
start, to S3, GCS or Azure, or SeaweedFS on the organization's own servers; External Secrets from
the vault (SOPS or Sealed Secrets otherwise), never secrets generated by the chart; traps over a
UDP load balancer that keeps the device's address (MetalLB on own servers), a broker proxy for
remote networks; Gateway API with Envoy Gateway and cert-manager; the pods resized in place.

## 6. Open, carried over from earlier plans

- Write commands for agents and playbooks (`operator` and `root` levels, with approval or a change
  window): read-only today (#462, #463).
- Whether a scoped editor who is a credential custodian sees only the credentials in their scope.
- The vault's light learning the credential from a successful login (#457).

## 7. Stage 3: review and deeper tests

What each item became (ADR #543; the lab's tables are in
[`deploy/helm/lab/README.md`](../../deploy/helm/lab/README.md)):

- **A managed cluster** (EKS, GKE or AKS) with the two ways in, each reachable when the other is
  cut — **open**: it needs an account at a provider. Production on three nodes of your own is
  documented ([`docs/install.md`](../install.md)).
- **The signal flow across failures, end to end** — **done**: a fibre cut through a broker proxy,
  the situation confirmed and escalated, the NOC's agent on Gemini 3.5 Flash-Lite working the
  case while the leader's pod and the database's primary were deleted. It found and fixed: runs
  cut by a stop never answered, a run's outcome lost in a database failover, a stopping appliance
  closing the store under its runs, a 500 during a failover, three BGP sessions read as one
  alarm. No case opened twice, no agent post repeated after a resume. The customer's email was not
  part of the lab.
- **An upgrade under traffic, and the nodes one zone at a time** — **done**: three `helm upgrade`s
  under 5 traps a second, none dropped; each zone drained, its node restarted and uncordoned in
  turn. The drain of the primary's zone found a deadlock with the object store on the same node
  ([runbook §8](../runbook.md#upgrading-the-nodes-one-zone-at-a-time)), and 2 of 7 500 traps were
  lost inside the appliance while the first zone drained — **open**, not explained yet. A real Kubernetes minor
  version upgrade needs a cluster that offers one (kind's nodes are replaced, not upgraded).
- **Site training as a Job** — **done** ([ADR #558](../adr/DECISIONS.md)): the leader creates a
  `batch/v1` Job per search run from the chart's template; the Job runs the search to its end and
  registers the model, which stays an admin's to activate, so there is nothing for the leader to
  reload. On three k3s servers at 20 traps a second the oldest trap waited 104 s with the fit in the
  leader's pod and 3.4 s with it in the Job, once the league's judge stopped recomputing unchanged
  labels. **The offline reports** (`engine/report/`) stay in the appliance — **open**.
- **The chart as an OCI artifact, installed by digest; a CI job in kind** — **done**: pushed to a
  registry, installed and upgraded by digest, a wrong digest refused; the release workflow
  packages the chart; the `kind` job (`deploy/helm/lab/ci.sh`) installs it with Calico, checks the
  policies both ways and deletes the leader's pod.
- **A longer soak** — **compressed**: an hour of traffic with a hand-over every 10 minutes and the
  database's primary deleted once: 18 000 of 18 000 traps counted, the leader's memory flat
  (276–302 MiB), each spool pruned after its hand-over (the lab's README). A day with a hand-over
  every hour remains for a machine that can run a day — **deferred**: round 9 started it twice on
  the three k3s servers, and twice the lab's cloud machine stopped minutes later, the three
  servers with it, for up to two hours. Each time the cluster was Ready about 2 minutes after the
  machine came back, and every trap the site's proxy had received was stored (7 415 of 7 415; the
  proxy kept on disk the ones it could not deliver meanwhile).
