# High availability: an active-passive pair with automatic failover

Status: **a proposal for the owner to evaluate, not implemented** (ADR #534). It reads the
appliance as it is today and lists what a 99 % yearly availability would take.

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
| `/healthz` (the process) and `/readyz` (database, migrations, spool writable) | `api/routes/static.py` | what a VIP or a load balancer checks |
| An agent's run left `running` by a crash ends `timed_out` after its time limit | `engine/noc/agent_loop.py` | the agent is not stuck for ever |
| `netcorenoc backup` (`pg_dump`); `docker-compose.supabase.yml` runs on a managed PostgreSQL | `__main__.py`, compose files | the database half can be bought rather than built |

## 3. The single points of failure

1. **The appliance's host.** Compose restarts the process (`unless-stopped`), not the machine.
2. **PostgreSQL**: one container, one volume.
3. **UDP 162 on one address.** A device that sends to the appliance directly, not through a proxy,
   loses every trap of the outage: UDP has no retry.
4. **The appliance's own spool.** A proxy's batch is acknowledged once it is fsynced to the
   appliance's spool, **before** it is classified (`api/routes/broker_ingest.py`). If that node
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
