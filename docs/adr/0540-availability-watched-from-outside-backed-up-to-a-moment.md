# 540. Availability: watched from outside, backed up to a moment, and a database pair the appliance follows

Release: v0.31.0

- **Context**: the owner's request: phases 1 and 2 of `docs/plans/high-availability.md`, researched
  against December 2026 practice, with availability in the settings so the appliance itself can
  check and act. The appliance already restarted what crashed (the supervisor), sampled its CPU,
  memory, disk and processes, answered `/healthz` and `/readyz`, kept every accepted trap in a
  spool until classified (#450) and refused a second writer (#453). It could not say whether it
  **could be recovered** (no record of a backup or a restore), whether anyone **outside** was
  watching, or whether its database could fail over — one PostgreSQL, and a URL of one host. The
  plan's open question, *does asyncpg follow a multi-host URL?*, was answered by reading its code:
  yes (`target_session_attrs`, asyncpg #1071 / PR #1053), but a host that is silent
  rather than refused costs the full `timeout` each, and nothing reconnects a connection whose
  server went away.
- **Decision**:
  1. **Checks inside, in the settings** (`engine/operate/availability.py`): disk, spool, the newest
     good backup, the last restore drill, point-in-time recovery, the database's failover set-up,
     an outside monitor's last call, and each broker's silence. Each is `ok`, `warn` (also a
     banner line), `off` (not set up) or `unknown`. Their thresholds are an admin's, bounded, `0`
     turning a check off, audited (`/api/availability/thresholds`); a broker's silence alert is
     its own (`broker.silence_alert_s`, five minutes to seven days, off by default). Settings →
     System → **Availability** and each broker's **Availability** show them; the refresh runs
     once a minute under the supervisor, and on demand.
  2. **Watched from outside**: the appliance records each call to `/healthz`, `/readyz` and
     `/api/metrics` from another address and warns when they stop (a dead monitor is the outage
     nobody hears). `/api/metrics` is Prometheus text for a viewer token — the trap pipeline, the
     spool, the database's role and switches, backups, drills and every check.
     `deploy/monitoring/` is a Prometheus beside it: Blackbox on `/readyz`, multi-window
     burn-rate alerts on a 99 % SLO (the SRE workbook's 14.4× / 1 h and 6× / 6 h pairs), and
     alerts on backups, drills, the spool, the standby, and the Patroni cluster. `/readyz` answers
     503 while the appliance is connected to a standby: it can classify nothing there.
  3. **What could be restored is recorded** (migration `0058`): `backup_run`, append-only like the
     audit log, written by the appliance's own `backup`, by `availability record` (any tool:
     pgBackRest, WAL-G, Barman), and by the backup service through `record_backup_run` —
     `SECURITY DEFINER`, `recorded_by` the session's role, executable only by the role
     `NETCORENOC_DB_BACKUP_ROLE` names. `availability check-key` proves a key file kept apart is
     this database's by its identifier, never its value, and records that it did.
  4. **Backups with PostgreSQL's own tools**: `pg_receivewal` through a slot, **flushing each write**
     (`--synchronous`) — without it a 16 MB segment is fsynced only when it closes, and the lab
     showed 7 minutes and 3 MB not yet durable; a full `pg_basebackup` weekly and an
     **incremental** one nightly (PostgreSQL 17+, `summarize_wal`), each `pg_verifybackup`ed; a
     `pg_dump` nightly; and `netcorenoc-restore`, which combines the chain (`pg_combinebackup`) and
     recovers to a moment. Chosen over pgBackRest 2.60, WAL-G 3.0 and Barman 3.19 because the
     incremental backup they existed for is now in the server, and the database's own image already
     carries the tools: nothing else to install, patch or scan. A repository with retention
     policies, encryption and object storage is still theirs; their runs are recorded the same way.
     The slot is bounded (`max_slot_wal_keep_size` 4 GB) so a dead receiver cannot fill the disk.
  5. **The appliance follows the primary** (`store/failover.py`): it tries the URL's hosts one at a
     time for `NETCORENOC_DB_CONNECT_TIMEOUT_S` each and keeps the one that accepts writes; its
     connections set `TCP_USER_TIMEOUT` (`NETCORENOC_DB_TCP_USER_TIMEOUT_S`) and keepalives, so a
     silent server is given up in 30 s, not the kernel's 15 minutes (the advice cloud providers give
     for failover, e.g. AWS RDS). After a reconnect the readers are replaced, and the spool
     **replays what the old primary acknowledged but never shipped** — the batches commit
     asynchronously by design (#452), and the spool's cursor is committed in the batch's own
     transaction, so the database's cursor says exactly what it holds.
  6. **The pair** (`docker-compose.ha.yml`, `deploy/ha/`): Patroni 4.1.5 over three etcd 3.6
     members, one synchronous standby (`synchronous_mode`, not strict, so a lost standby does not
     stop writes), `failsafe_mode`, `pg_rewind`, the backup's slot permanent on both members, scram
     everywhere; HAProxy on Patroni's `/primary` for clients that cannot name two hosts. Every
     container runs as a non-root user with a read-only root, no capability and
     `no-new-privileges`; etcd is on an internal network; Patroni's packages are hash-pinned
     (`--require-hashes`) and copied from a Python image, with no package manager in the build;
     the passwords are generated into files and never reach an environment or a command line. The
     managed alternative is a provider's HA PostgreSQL in **session** mode (Supabase's pooler on
     5432): a transaction pooler would break the session advisory lock.
  7. **Found by the lab, fixed before it shipped.** A failover test that killed the leader lost
     **4 of 1 200** traps and took 62 s; one that froze it (`docker pause`) left the appliance
     stuck until the old primary woke. Each cause has a test that fails without its fix:
     - `rollback()` reconnected inside the engine's `except`, raised `NoServerError` while no host
       was writable yet, crashed the engine, and the supervisor's rewind set the in-flight records
       aside as poison. A rollback with no server to reach is now nothing to do; the next
       statement reconnects.
     - The supervisor took a lost database for a defect: a traceback each restart and an
       exponential wait to 30 s. A storage error is now **transient** — one log line (then every
       12th), a wait capped at 4 s, reset after a healthy minute — and sets nothing aside.
     - A failed transaction could leave the engine's memory ahead of the database; it is reloaded
       before the next one.
     - Another task's error could reconnect the shared writer, so the engine never saw a reconnect
       and never replayed: the spool now asks before **every** batch (answered at once when nothing
       reconnected).
     - A **frozen** primary answers nothing and closes nothing. A `command_timeout` was rejected:
       the retention `DELETE`s are not chunked and may legitimately run long. Instead a guard looks
       every 5 s: if the writer has been on the **same statement** at two looks **and** another
       host answers read-write, that connection is cut and the writer follows; a long statement on
       the real primary is never touched.
  8. **The console's values** read as text: `.set-value` was `inline-flex`, which trims the spaces
     around each text run and squeezes runs into columns, and `htm` drops the whitespace of a text
     run that starts with a newline — four new rows read `Primary· PostgreSQL` and
     `44m ago· pg_dump`, and a scan found four older ones (`policy.What`, `Defaultbroker's`,
     `3labelled`, `scorer.writebut`). A second template guard catches a value or inline element
     glued to the word after it; the comment blanking both guards share no longer eats `<//>`.
- **Measured** in the lab (one Docker host; 1 200 traps over 60 s each run, linkDown on 40 ports):

  | Run | Leader | New primary | Traps classified again | Traps |
  |---|---|---|---|---|
  | A1, before the fixes | killed | +28 s | +62 s | 1 196 of 1 200 (4 set aside) |
  | A2, A3 | killed | +28 s, +33 s | +36 s, +36 s | 1 200 of 1 200, none twice |
  | B2, before the guard | frozen | +24 s | after it woke (+90 s) | 1 196 of 1 200 |
  | B3, B4 | frozen | +26 s, +25 s | +28 s, +31 s | 1 200 of 1 200, none twice |

  The old primary rejoined through `pg_rewind` as the synchronous standby each time; the backup's
  receiver followed to the new primary on the same slot. A point-in-time restore (a full and an
  incremental base backup, then WAL) recovered to its target and opened on a new timeline in 2 s.
- **Open, the owner's to decide**: rotating `secret.key` and `secrets.key` (every sealed value and
  password hash is bound to them; today a leaked key means protecting the database and its
  backups); in production, the three hosts, etcd under TLS and a watchdog the lab could not have;
  chunking the retention deletes so a statement timeout could back the guard; and phases 3
  (two appliances) and 4 (a High availability page). *Since*: the rotation is ADR #544, the three
  hosts ADR #543, the batched sweep ADR #545; phases 3 and 4 stay open.
- **Sources** (December 2026): asyncpg 0.32 source and issue #1071 / PR #1053
  (`target_session_attrs`); PostgreSQL 18.7 documentation — incremental backup, `pg_combinebackup`
  (`--link` in 18), `pg_receivewal --synchronous`, `max_slot_wal_keep_size`, libpq multi-host
  URLs; pgBackRest 2.60.0, WAL-G 3.0.10 and Barman 3.19 release notes; Patroni 4.1.5 documentation
  (synchronous and quorum modes, `failsafe_mode`, the REST API's `/primary` for HAProxy);
  CloudNativePG 1.30; Supabase's Supavisor (session mode on 5432); AWS RDS guidance on client
  timeouts and dead connections after a failover; Google's SRE workbook, *Alerting on SLOs*;
  Gatus and Uptime Kuma as outside probes.
- **Consequences**: `store/failover.py`, `store/errors.py`, `store/availability.py`,
  `store/availability_cli.py`; `engine/operate/availability.py`; `api/settings/availability.py` and
  `metrics.py`; three console modules; `crosscutting/supervisor.py` (transient errors);
  `deploy/backup/`, `deploy/ha/`, `deploy/monitoring/`, `deploy/postgres/20-netcorenoc-backup.sql`
  and `pg_hba.conf`; `docker-compose.yml` (the `backup` service) and `docker-compose.ha.yml`;
  [`docs/runbook.md`](../runbook.md). Tests: `tests/store/test_failover.py` (the follower, the
  guard), `tests/api/settings/test_availability_api.py`, `tests/ingest/test_intake.py` (the
  replay and the transient stop), `tests/api/core/test_reliability.py` (the supervisor),
  `tests/ops/test_ha_deploy.py` (the overlay's hardening and guarantees), the template guard in
  `tests/ui/test_ui_invariants.py`. Schema 58; the src, console and behaviour pins move.
