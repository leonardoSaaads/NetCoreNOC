# Runbook: watch, back up, restore, fail over, upgrade, rotate

What an operator does so the appliance stays inside **99 % a year** (87.6 hours down at most):
phases 1 and 2 of [`plans/high-availability.md`](plans/high-availability.md), as built (ADR #540).
**Settings → System → Availability** answers the questions below from inside the appliance —
each check `OK`, `Act now` (also on the banner), `Not set up` or unknown — and each broker's
**Availability** screen says whether its network is still sending.

| Target | Value | Where it is measured |
|---|---|---|
| Restore on a fresh host (RTO, single database) | under **4 hours** | a quarterly drill, recorded (§3) |
| Data a restore may lose (RPO) | the last **seconds** | WAL streamed and flushed as written (§2) |
| A database failover, HA pair (§4) | about **30 s** to a new primary, **under 40 s** to traps classified again | the lab runs in ADR #540 |
| Traps lost in a failover | **none** proxied or spooled | the same runs: 1 200 of 1 200, none twice |

## 1. Watch it from outside

A monitor on the appliance's own host goes down with it. Run one elsewhere:

* **Prometheus** with [`deploy/monitoring/`](../deploy/monitoring/): `prometheus.yml` scrapes
  `/api/metrics` (a **viewer** service token, unscoped, in a 0400 file) and probes `/readyz`
  through the Blackbox exporter (`blackbox.yml`); `alerts.yml` pages on what stops traps
  (`NetCoreNOCNotReady`, `…SpoolRefusing`, `…TrapsDropped`, `…DatabaseStandby`,
  `…ClusterWithoutLeader`, `…FailsafeActive`, the fast error-budget burn) and opens a ticket for
  what will (backups and drills overdue, a failover, no synchronous standby, a slow burn).
  `promtool check rules deploy/monitoring/alerts.yml` before loading it.
* **Or any uptime checker** (Gatus, Uptime Kuma, a cloud probe) on `https://<console>/readyz`
  every 30–60 s: 200 is ready, 503 is not (a standby database, the spool refusing writes, the
  schema behind).

Then set **Outside monitor silent after** on Settings → System → Availability (for example
`300` s). The appliance records every call to `/healthz`, `/readyz` and `/api/metrics` from another
address, and warns when they stop: a monitor that silently died is the outage nobody hears about.

## 2. Back up

### The backup service (Docker Compose)

`docker compose up -d` starts `backup` beside the database (`deploy/backup/netcorenoc-backup.sh`).
It keeps, in the `netcorenoc-backup` volume:

* `wal/` — every WAL segment, streamed by `pg_receivewal` through the slot `netcorenoc_wal` and
  **flushed as it arrives** (`--synchronous`): a restore can stop at any moment up to the last
  seconds. The slot keeps on the server what the receiver has not taken, up to
  `max_slot_wal_keep_size` (4 GB), so a dead receiver never fills the database's disk;
* `base/` — a **full** base backup every `NETCORENOC_BACKUP_FULL_EVERY_DAYS` (7) days and an
  **incremental** one each other night (`pg_basebackup --incremental`, PostgreSQL 17+), each checked
  with `pg_verifybackup`;
* `dump/` — a logical dump each night (`pg_dump -Fc`, listed back with `pg_restore --list`): the
  copy any PostgreSQL version reads, and the one to take a single table from.

It runs at `NETCORENOC_BACKUP_AT` (02:30 UTC) and keeps `NETCORENOC_BACKUP_KEEP_DAYS` (14) days.
Each run is recorded in the appliance's database; the **Backups** check turns to *Act now* when
the newest good one is older than its threshold (26 h by default). The service connects as
`netcorenoc_backup`, which may read every table, stream WAL and record its runs — and write
nothing else.

The first base backup is taken when the service starts with none; after that, one a night.

```sh
docker compose logs backup --since 24h          # what ran, what was verified
docker compose exec backup ls /backup/base /backup/dump
docker compose exec backup sh /usr/local/bin/netcorenoc-backup once   # one now (before a change)
```

### On a host (systemd)

`deploy/backup/` has the units: `netcorenoc-walreceiver.service` (the WAL stream, restarted when it
stops) and `netcorenoc-backup.timer` (the nightly run). The header of
`netcorenoc-backup.service` has the three install commands; `/etc/netcorenoc/backup.env` holds
`PGHOST`, `PGUSER`, `PGDATABASE`, `BACKUP_DIR` and `BACKUP_PASSWORD_FILE`. The client tools must be
the server's major version (18). Run `deploy/postgres/20-netcorenoc-backup.sql` once as the
cluster's superuser to create the role, and set `NETCORENOC_DB_BACKUP_ROLE=netcorenoc_backup` for
`db migrate`, which lets it record its runs.

pgBackRest, WAL-G or Barman instead? Record each of their runs so the checks see them:

```sh
python -m netcorenoc availability record base-backup --tool pgbackrest \
  --started 2026-12-10T02:30:00+00:00 --bytes 123456789 --detail 'repo1 full, s3'
```

### Off-site

The backup volume is on the database's host: a lost host takes it too. Copy it off every night —
to object storage with versioning and an object lock, or to another site — with a tool you already
run (`restic`, `rclone`, `aws s3 sync`), from a read-only mount of the volume:

```sh
docker run --rm -v netcorenoc-backup:/backup:ro -v "$PWD/offsite.env:/env:ro" <your-sync-image> ...
```

### The two key files, kept apart

The database never holds `secret.key` or `secrets.key`, and no backup above copies them: a dump
restored without them has unreadable personal data, no password that signs in and no device
credential (ADR #453, #455). Copy each **once**, to two different places, neither beside the
backups — [`operate.md`](operate.md#8-backups-upgrades-and-checks) has the commands. Then prove each
copy still opens this database, and record that it does:

```sh
docker compose exec -T netcorenoc python -m netcorenoc availability check-key secret /dev/stdin \
  < ./netcorenoc-secret.key        # and `secrets` for the vault's key
```

It compares the file's identifier with the one the database recorded, never the key itself, and
records a `key_check`. The secrets key can be checked once the vault holds a credential.

## 3. Restore

### To a moment (point-in-time recovery)

`netcorenoc-restore` (in the backup service's image, and `deploy/backup/netcorenoc-restore.sh`)
builds a new data directory from the newest full base backup before the target, the incrementals
after it (`pg_combinebackup`) and the WAL the receiver kept. It never writes over a database:

```sh
# 1. A new, empty volume, and the restore into it (the target is UTC; omit --time for the latest)
docker volume create netcorenoc-restored
docker run --rm -v netcorenoc-restored:/r alpine sh -c 'mkdir -p /r/18 && chown -R 70:70 /r'
docker run --rm -u 70 --entrypoint sh \
  -v netcorenoc-backup:/backup:ro -v netcorenoc-restored:/var/lib/postgresql \
  -v "$PWD/deploy/backup/netcorenoc-restore.sh:/restore.sh:ro" \
  netcorenoc-postgres:18.7 /restore.sh /var/lib/postgresql/18/docker \
  --from /backup --time '2026-12-10 11:07:56+00' --verify

# 2. Start PostgreSQL on it: it replays WAL to the target, then opens on a new timeline
docker run -d --name netcorenoc-restored -u 70 -v netcorenoc-restored:/var/lib/postgresql \
  --tmpfs /var/run/postgresql:uid=70,gid=70 netcorenoc-postgres:18.7 postgres -D /var/lib/postgresql/18/docker
docker logs netcorenoc-restored 2>&1 | grep -E 'recovery stopping|archive recovery complete'
```

To serve it, stop the appliance, point the Compose `postgres` service's volume at the restored one
(or copy it over the old volume after keeping that aside), remove the `restore_command` lines the
tool added to `postgresql.auto.conf`, and start. Restore `secret.key` and `secrets.key` **before**
the appliance's first start on a new host: it refuses a key that did not seal its database.

### From a nightly dump

[`operate.md`](operate.md#8-backups-upgrades-and-checks): drop the schema, `pg_restore`, start.
A dump is the night's state, not a moment.

### The quarterly drill

A backup never restored is a hope. Every quarter, restore onto a **fresh** host — not the one that
took it — with the keys from where they are kept, sign in, open a situation and a case, and time
it from the first command. The restore tool prints the command that records the drill; run it on
the restored appliance:

```sh
python -m netcorenoc availability record restore-drill --tool pg_combinebackup \
  --started <printed> --finished "$(date +%s)" --detail 'full+incr chain to <target> on host-b'
```

The **Restore drill** check turns to *Act now* 92 days after the last good one. In the lab a chain
of one full and one incremental restored and recovered to its target in about 2 s; a real
database is minutes, which leaves the 4-hour target for the host, the image and the keys.

## 4. The HA pair

`docker-compose.ha.yml` replaces the single `postgres` with **Patroni 4.1** over three **etcd 3.6**
members: `pg1` and `pg2`, one primary and one **synchronous** standby (a commit is on both before it
returns), `failsafe_mode` (an etcd outage alone does not demote a healthy primary), `pg_rewind` (an
old primary rejoins as a standby), and the backup's slot kept on both members. The appliance's URL
names both hosts with `target_session_attrs=read-write`, and so do `db migrate` and the backup.

### Move to the HA pair

1. Take a dump (§2) and keep the keys at hand.
2. `docker compose down` (the volumes stay), then start the pair empty:
   `docker compose -f docker-compose.yml -f docker-compose.ha.yml up --build -d`. Patroni
   initialises `pg1`, runs the two role files, `pg2` follows; `db-migrate` creates the schema.
3. Restore the dump into it: `docker compose -f docker-compose.yml -f docker-compose.ha.yml stop
   netcorenoc`, then `pg_restore` through the current primary as in
   [`operate.md`](operate.md#8-backups-upgrades-and-checks) (`docker exec -i netcorenoc-pg1 …` —
   use the leader's name from `patronictl list`), and start the appliance.

Always pass both files from then on (or set `COMPOSE_FILE=docker-compose.yml:docker-compose.ha.yml`
in `.env`). Docker Compose 2.24 or newer.

### Every day

```sh
docker exec netcorenoc-pg1 patronictl -c /tmp/patroni list
```

One `Leader`, one `Sync Standby` `streaming` with no lag, on the same timeline. Settings →
Availability → **Database failover** shows the same from the appliance's side: the hosts, the one
written to, the synchronous standby, the standbys' lag (the backup's WAL receiver shows its *flush*
lag: it replays nothing), every switch and every stalled primary it cut loose.

### A planned switchover (patching a host, a member's upgrade)

```sh
docker exec -it netcorenoc-pg1 patronictl -c /tmp/patroni switchover --leader pg1 --candidate pg2
```

The appliance follows within seconds; traps keep arriving into the spool meanwhile.

### Test the failover

Each quarter with the drill, or after changing the pair: send traps (or let them arrive), then
`docker kill` the leader — or `docker pause` it, which is harder: a frozen primary answers nothing
and closes nothing. In the lab (ADR #540), with 1 200 traps over 60 s:

| | new primary | traps classified again | traps |
|---|---|---|---|
| leader killed | +28 to +33 s | +36 s | 1 200 of 1 200, none twice |
| leader frozen | +25 s | +28 to +31 s | 1 200 of 1 200, none twice |

Then `docker start` (or `unpause`) the old leader: Patroni rewinds it and it returns as the
synchronous standby. If it cannot (`patronictl list` shows it stopped), rebuild it from the leader:
`patronictl -c /tmp/patroni reinit netcorenoc <member>`.

### Production: three hosts

One Docker host is one host: the file survives a member's process or container, not the machine.
In production run `pg1`, `pg2` and the three etcd members on **three hosts** (the third holds only
etcd), with the same `deploy/ha/` files and:

* **etcd under TLS** — client and peer certificates (`ETCD_CERT_FILE`, `ETCD_PEER_*`, and
  `etcd3.protocol: https` with `cacert`/`cert`/`key` in `patroni.yml`);
* **a watchdog** — `watchdog.mode: required` with `softdog` loaded, so a primary whose Patroni hung
  is rebooted before its lease ends (`deploy/ha/patroni.yml` says why it is off in a container);
* the Patroni REST API (8008) reachable only by the members, HAProxy and the monitor.

### A managed PostgreSQL instead

A provider's highly available PostgreSQL is the other phase-2 path: use its **session** endpoint
(Supabase: the pooler on port 5432, not 6543), never a transaction pooler — the appliance's
instance lock is a session advisory lock. `docker-compose.supabase.yml` and
[`configure.md`](configure.md#a-managed-postgresql-supabase-and-others).

## 5. A proxy in front of every broker

A broker whose traps reach the appliance through its remote proxy loses nothing while the
appliance or its database is away: the proxy keeps them on its own disk and sends them, oldest
first, when it is back (ADR #494). Choose the proxy in the new-broker wizard's first step (*How
its traps arrive*); the broker's home then gives an admin the install command in **Its proxy**, and
its **Availability** screen shows the proxy's last batch, what it holds and what it dropped. Set
**Warn after silence** there to hear about a network that stopped sending.

## 6. Upgrade

* **The appliance**: a dump, then `git pull && docker compose up -d --build` (with the HA file
  too). Migrations run once, by `db-migrate`; [`MIGRATION.md`](../MIGRATION.md) says what each
  version needs.
* **PostgreSQL, a minor version** (18.7 → 18.8), on the pair: rebuild the image with the new tag,
  recreate the **standby** first, `switchover` to it, then recreate the old primary. Single
  database: recreate it; a minute of downtime the spool absorbs.
* **PostgreSQL, a major version**: a dump restored into the new version, as in *Move to the HA
  pair*. `pg_upgrade` works on a single database; on the pair Patroni re-initialises the standby
  from the upgraded primary.
* **Patroni or etcd**: one member at a time, standby first; `patronictl list` between each.

## 7. Rotate

| What | How | Interruption |
|---|---|---|
| A database role's password | `ALTER ROLE … PASSWORD` as the superuser, then write the new value to its file in the `netcorenoc-secrets` volume and restart the services that read it (`netcorenoc`, `backup`; on the pair, each member, standby first, for `replicator`, `rewinder` and `postgres`) | seconds per service |
| Patroni's REST password | the file `patroni_api_password`, then restart each member | none for the database |
| A service token (the monitor's, a client's) | People & access → Service tokens: issue the new one, switch the client, revoke the old | none |
| A proxy's token | the broker's **New token…**: the old one stops at once, so put the new one in the proxy's token file right after | the proxy buffers meanwhile |
| The console's TLS certificate | replace `NETCORENOC_TLS_CERT` / `NETCORENOC_TLS_KEY`, restart | seconds |
| `secret.key`, `secrets.key` | **not supported yet**: every sealed value and password hash is bound to them. If a copy leaked, restrict access to the database and its backups — the keys are useless without them — and see the open decision in ADR #540 | — |
