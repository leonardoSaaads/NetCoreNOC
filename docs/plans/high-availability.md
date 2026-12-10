# High availability: an active-passive pair with automatic failover

Status: **phases 1 and 2 are built** (ADR #540, December 2026); phases 3 and 4 remain proposals.
The plan below is kept as it was written (ADR #534); what was built, and measured, is here:

| Phase 1 and 2 item | As built | Where |
|---|---|---|
| An outside probe on `/healthz` and `/readyz` | Prometheus + Blackbox (or any uptime checker) from another host; the appliance records each outside call and warns when they stop | `deploy/monitoring/`, Settings → System → Availability |
| Alerts on disk, spool backlog and the appliance's warnings | `/api/metrics` (Prometheus text, a viewer token), 5 recording and 18 alert rules, multi-window burn-rate SLO alerts among them; the same checks inside, on the banner | `api/settings/metrics.py`, `deploy/monitoring/alerts.yml` |
| Nightly backup, WAL archiving for PITR, the two keys apart | a `backup` service: WAL streamed and flushed as written (`pg_receivewal --synchronous`, a slot), a full base backup weekly and an incremental one nightly (PostgreSQL 17+), a dump nightly, each verified and recorded; the keys checked by identifier (`availability check-key`) | `deploy/backup/`, `docker-compose.yml` |
| A restore rehearsed quarterly, timed, under 4 h | `netcorenoc-restore` to any moment; each drill recorded; the check warns after 92 days | `deploy/backup/netcorenoc-restore.sh`, [`../runbook.md`](../runbook.md#3-restore) |
| A proxy in front of every broker | already there (ADR #494); each broker's Availability shows its proxy and warns after a silence it sets | the broker's Availability screen |
| A runbook | restore, the drill, the HA pair, upgrades, rotation | [`../runbook.md`](../runbook.md) |
| Phase 2: Patroni, three etcd, a synchronous standby | Patroni 4.1.5 over etcd 3.6, `synchronous_mode`, `failsafe_mode`, `pg_rewind`, the backup's slot permanent | `docker-compose.ha.yml`, `deploy/ha/` |
| The appliance follows the primary | a multi-host URL with `target_session_attrs=read-write`, verified with asyncpg 0.32: per-host connect timeout, `TCP_USER_TIMEOUT`, a writer stuck on a frozen primary cut, lost commits replayed from the spool | `store/failover.py` |

**Measured** in the lab, 1 200 traps sent over 60 s each time: the leader **killed**, a new
primary in 28–33 s and traps classified again at 36 s; the leader **frozen** (`docker pause`), a
new primary in 25 s and traps classified again in 28–31 s. Every run: 1 200 of 1 200 traps, none
counted twice. A point-in-time restore of a full and an incremental base backup recovered to its
target in 2 s. Single-host still: phase 2 in production wants three hosts, etcd under TLS and a
watchdog ([`../runbook.md`](../runbook.md#production-three-hosts)).

## 1. The target

99 % of a year is **87.6 hours down at most** (3 days, 15 hours, 36 minutes). Down means any of:
traps not received, or received and not classified; the console unreachable; the NOC's loops
(cases, agents, mail, routines) stopped.

**99 % does not require a second node.** One appliance that restarts itself, is watched from
outside, and can be restored from a tested backup on new hardware in under four hours stays inside
the budget through two hardware failures, its upgrades and its patching. An active-passive pair is
what makes the number **robust** — one failure costs about a minute instead of hours — and what
makes 99.9 % (8.8 hours) reachable later. Both are below, in that order.

## 2. What the appliance already has

| Property | Where | Why it matters for a pair |
|---|---|---|
| One writer per schema, enforced by PostgreSQL: a session advisory lock taken at `open()`; a second appliance refuses to start | `store/lifecycle.py` | leader election, already in the database |
| A writer that reconnects and finds the lock taken **stops** rather than write beside the other | `store/lifecycle.py` (`rollback`) | self-fencing, already written |
| Sessions, cases, feeds, runs, routines, mail cursors and the audit chain live in PostgreSQL | `migrations/` | a standby needs nothing from the old node but its spool and its keys |
| The broker proxies keep traps on disk (1 GiB by default) while the appliance cannot be reached | `proxy/forwarder.py` | a short outage loses nothing proxied |
| `/healthz` (the process) and `/readyz` (database, migrations, spool writable) | `api/web/static.py` | what a VIP or a load balancer checks |
| An agent's run left `running` by a crash ends `timed_out` after its time limit | `engine/noc/agent_loop.py` | the agent is not stuck for ever |
| `netcorenoc backup` (`pg_dump`); `docker-compose.supabase.yml` runs on a managed PostgreSQL | `__main__.py`, compose files | the database half can be bought rather than built |

## 3. The single points of failure

1. **The appliance's host.** Compose restarts the process (`unless-stopped`), not the machine.
2. **PostgreSQL**: one container, one volume.
3. **UDP 162 on one address.** A device that sends to the appliance directly, not through a proxy,
   loses every trap of the outage: UDP has no retry.
4. **The appliance's own spool.** A proxy's batch is acknowledged once it is fsynced to the
   appliance's spool, **before** it is classified (`api/brokers/broker_ingest.py`). If that node
   dies, what its spool held is on its disk, not the standby's — seconds of traps normally,
   minutes in a storm.
5. **`secret.key` and `secrets.key`**, on the node's volume. A standby without the same two keys
   cannot read people's names, addresses, credentials or second factors.
6. **The address the proxies and the console use.** A proxy that names the primary buffers until
   the primary returns, even when a standby is up.

## 4. What to build, in order

### Phase 1 — 99 % with one node (operations, no code)

- An outside probe on `/healthz` and `/readyz`, and alerts on disk, spool backlog and the
  appliance's own warnings.
- Nightly `netcorenoc backup`, WAL archiving for point-in-time recovery (pgBackRest or WAL-G), and
  the two key files backed up apart from the database ([`../configure.md`](../configure.md)
  already says why). A restore on a fresh host **rehearsed every quarter**, its time recorded:
  the target is under four hours.
- A proxy in front of every broker, so that an outage buffers traps instead of losing them.
- A runbook: restore, upgrade, rotate the keys.

### Phase 2 — the database

- **Managed** (the simplest): a PostgreSQL service with a standby in another zone, used in
  **session** mode — the instance lock is a session advisory lock, which a transaction-mode pooler
  breaks.
- **Self-hosted**: Patroni with a three-member etcd, or pg_auto_failover; one **synchronous**
  standby, so a committed case, post or run is never lost in a failover. The trap batches commit
  without waiting for WAL (ADR #452); after a failover the last of them are replayed from the
  spool, which is why phase 3 must carry the spool across too.
- The appliance must follow the primary: a VIP or HAProxy from the cluster manager, or a
  multi-host DSN with `target_session_attrs=read-write` (to be verified with asyncpg).

### Phase 3 — the appliance, active-passive

- **Two nodes**, the same image, the same database, **the same two keys** from a secret store,
  never from the database.
- **A standby mode** (code): instead of refusing when the instance lock is held, a node waits for
  it, trying every few seconds. While it waits it binds no trap port and runs no loop; `/readyz`
  answers 503 and `/healthz` says *standby*. Once it holds the lock it starts everything.
- **A watchdog** (code): a leader that cannot reach the database for longer than the failover
  time stops receiving and stops its loops, so a partitioned node cannot keep acting.
- **One address**: keepalived (VRRP) moving a virtual IP to the node whose `/readyz` answers 200 —
  the leader, and only it — or a load balancer that speaks UDP and HTTP with the same check. The
  proxies and every device that sends directly use that address.
- **The spool across a failover** — the decision this phase needs. Either acknowledge a proxy's
  batch only once it is classified (simplest; a proxy then resends more after a failover, and the
  batch numbers already make a resend harmless), or let a node that comes back as a standby send
  what its spool still holds to the leader through the same ingest route. Replicated block
  storage (DRBD) is possible and not recommended.
- **Takeover hygiene** (code): the new leader ends at once every run the old one left `running`,
  rather than after its time limit; timers and the mail loop resume from the database.
- **Measured, not assumed**: a lab job that kills the leader (`kill -9`, then the host), cuts it
  from the database, and fails PostgreSQL over — each time checking that the standby leads within
  the target, that no proxied trap is lost and that no case is opened twice.

Targets: failover in **60 to 90 seconds**; nothing committed lost; no proxied trap lost; direct UDP
traps lost only for the seconds of the switch.

### Phase 4 — Settings → High availability

A **read-only** page for an admin, beside System:

- this node — leader or standby, since when; the other node — last heartbeat (a small
  `ha_node` table the leader and the standby write, which is a migration);
- the database — primary or replica as the appliance sees it, and the replication lag where the
  role may read it;
- the last failover, when and why; the availability measured this year against the 99 % target;
  the last backup and the last rehearsed restore;
- one action, **Hand over to the standby** (a planned switchover, behind a step-up): the leader
  releases the lock and becomes the standby. Never *force promote* from the console — fencing
  belongs to the cluster manager, and a button that can make two leaders is the failure this
  design exists to prevent.

Node names, the peer and the virtual address stay in the environment and Compose, as every other
deployment setting does: the page shows them, it does not set them.

## 5. Effort, roughly

| Phase | Kind | Size |
|---|---|---|
| 1 | operations and documents | days |
| 2 | operations, a Compose profile | one to two weeks |
| 3 | code (standby mode, watchdog, spool, takeover) and the failover lab | two to three weeks |
| 4 | a page, a route, a migration | about a week |
