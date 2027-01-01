# Runbook: watch, back up, restore, upgrade, rotate

What an operator does so the appliance stays inside **99 % a year** (87.6 hours down at most) on
one host (ADR #540). 99.9 % — a second node for the database and the appliance — is the Kubernetes
path ([`install.md`](install.md)).
**Config → Availability** answers the questions below from inside the appliance —
each check `OK`, `Act now` (also on the banner), `Not set up` or unknown — and each broker's
**Availability** screen says whether its network is still sending.

| Target | Value | Where it is measured |
|---|---|---|
| Restore on a fresh host (RTO, single database) | under **4 hours** | a quarterly drill, recorded (§3) |
| Data a restore may lose (RPO) | the last **seconds** | WAL streamed and flushed as written (§2) |
| A database failover, managed or Kubernetes (§4) | about **30 s** to a new primary, **under 40 s** to traps classified again | the lab runs in ADR #540 |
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

Then set **Outside monitor silent after** on Config → Availability (for example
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
postgres=$(docker inspect --format '{{.Config.Image}}' netcorenoc-postgres)   # the image in use
# 1. A new, empty volume, and the restore into it (the target is UTC; omit --time for the latest)
docker volume create netcorenoc-restored
docker run --rm -v netcorenoc-restored:/r alpine sh -c 'mkdir -p /r/18 && chown -R 70:70 /r'
docker run --rm -u 70 --entrypoint sh \
  -v netcorenoc-backup:/backup:ro -v netcorenoc-restored:/var/lib/postgresql \
  -v "$PWD/deploy/backup/netcorenoc-restore.sh:/restore.sh:ro" \
  "$postgres" /restore.sh /var/lib/postgresql/18/docker \
  --from /backup --time '2026-12-10 11:07:56+00' --verify

# 2. Start PostgreSQL on it: it replays WAL to the target, then opens on a new timeline
docker run -d --name netcorenoc-restored -u 70 -v netcorenoc-restored:/var/lib/postgresql \
  --tmpfs /var/run/postgresql:uid=70,gid=70 "$postgres" postgres -D /var/lib/postgresql/18/docker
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

## 4. A database that fails over

Compose runs one PostgreSQL: it restarts, and a lost host is a restore (§3). For a database that
fails over by itself, use one that is built for it and point the appliance at its writable
endpoint:

* **A managed PostgreSQL** — its **session** endpoint (Supabase: the pooler on port 5432, not 6543),
  never a transaction pooler: the appliance's instance lock is a session advisory lock. The
  `[managed-db]` lines of `docker-compose.yml` and
  [`configure.md`](configure.md#a-managed-postgresql-supabase-and-others).
* **Kubernetes with CloudNativePG** — its `-rw` Service ([`install.md`](install.md)).
* **Your own primary and standbys** with no single address — every host in the URL with
  `target_session_attrs=read-write` ([`configure.md`](configure.md#several-hosts-following-a-failover-adr-540)).

Whichever it is, the appliance follows the new primary: traps accepted meanwhile wait in the spool
and are classified once, the commits the old primary never shipped are replayed from the spool, and
Config → Availability → **Database failover** shows the hosts, the one written to and every
switch. In the lab (ADR #540), with 1 200 traps over 60 s and the primary killed or frozen: a new
primary in 25 to 33 s, traps classified again within 36 s, 1 200 of 1 200, none twice.

## 5. A proxy in front of every broker

A broker whose traps reach the appliance through its remote proxy loses nothing while the
appliance or its database is away: the proxy keeps them on its own disk and sends them, oldest
first, when it is back (ADR #494). Choose the proxy in the new-broker wizard's first step (*How
its traps arrive*); the broker's home then gives an admin the install command in **Its proxy**, and
its **Availability** screen shows the proxy's last batch, what it holds and what it dropped. Set
**Warn after silence** there to hear about a network that stopped sending.

## 6. Upgrade

* **The appliance on Kubernetes**: an on-demand `Backup` (§8), then `helm upgrade` with your
  values; the migration Job runs first, then the standby is replaced and the leader hands over
  ([`install.md`](install.md#upgrading)).
* **The appliance with Compose**: a dump, then the installer again (from a clone: `git pull &&
  docker compose up -d --build`).
  Migrations run once, by `db-migrate`; [`MIGRATION.md`](../MIGRATION.md) says what each version
  needs.
* **PostgreSQL, a minor version** (18.7 → 18.8): rebuild the image with the new tag and recreate
  it; a minute of downtime the spool absorbs.
* **PostgreSQL, a major version**: a dump restored into the new version (or `pg_upgrade`).

## 7. Rotate

| What | How | Interruption |
|---|---|---|
| A database role's password | `ALTER ROLE … PASSWORD` as the superuser, then write the new value to its file in the `netcorenoc-secrets` volume and restart the services that read it (`netcorenoc`, `backup`) | seconds per service |
| A service token (the monitor's, a client's) | People & access → Service tokens: issue the new one, switch the client, revoke the old | none |
| A proxy's token | the broker's **New token…**: the old one stops at once, so run the command it shows, or `netcorenoc-proxy token`, on the proxy's host right after; nothing to restart | the proxy buffers meanwhile |
| The console's TLS certificate | replace `NETCORENOC_TLS_CERT` / `NETCORENOC_TLS_KEY`, restart | seconds |
| `secret.key`, `secrets.key` | a new key on the first line, the old one kept on the second; restart; `admin rekey`; later remove the old line and restart again — below (ADR #544) | two restarts (Kubernetes: two hand-overs) |

### Rotate `secret.key` or `secrets.key`

A key file holds **one key per line**: the first is the key in use, the lines after it previous
keys, read-only (at most four in all; a line beginning with `#` is a comment). Everything new is
sealed under the first key; a value sealed under a previous one still opens. Rotate when a copy of
a key may have leaked, when someone who held it leaves, or on your own schedule (NIST SP 800-57
calls it the key's cryptoperiod). Rotate one file or both; the steps are the same.

1. **Back up** the database and both key files, as in §2 — the backup made before the rotation
   needs the old keys, so they stay with it.
2. **Put a new key on the first line**, the old key on the second. A new key is 32 random bytes in
   base64: `head -c 32 /dev/urandom | base64`.

   *Compose*, inside the appliance's volume (`secret.key` here; `secrets.key` is
   `/var/lib/netcorenoc-vault/secrets.key`):

   ```sh
   docker compose exec netcorenoc sh -c 'f=/home/netcorenoc/secret.key; umask 077;
     { head -c 32 /dev/urandom | base64; cat "$f"; } > "$f.new" && mv "$f.new" "$f"'
   ```

   *Kubernetes*: the same two lines in the vault's entries the chart's ExternalSecret reads — the
   new key first. The keys Secret is **immutable**, so a changed key never reaches a pod unasked:
   delete it, and External Secrets writes it again from the vault (running pods keep the files
   they started with):

   ```sh
   kubectl -n noc delete secret netcorenoc-keys
   kubectl -n noc annotate externalsecret netcorenoc-keys force-sync=$(date +%s) --overwrite
   ```

   With `keys.existingSecret`, replace that Secret the same way.
3. **Restart every appliance process** with the new files: `docker compose up -d --force-recreate
   netcorenoc` (and the backup service, if it reads them), or `kubectl -n noc rollout restart
   statefulset/netcorenoc` (the standby first, then a hand-over). The appliance logs `previous key(s)
   held` and notes when the new key took over. Until it has, `admin rekey` refuses.
4. **Re-seal** what the old key sealed, beside the running appliance:

   ```sh
   docker compose exec netcorenoc python -m netcorenoc admin rekey
   kubectl -n noc exec <leader> -- python -m netcorenoc admin rekey
   ```

   It checks the audit chain first and stops on a break; re-seals personal data, authenticators,
   the settings' secrets and the NOC's credentials, a batch at a time; appends a checkpoint to the
   audit log, sealed under the new key (`vault.rekey`); and prints what still needs the old key.
   Run it again if it says anything is left; `--status` only counts. It is safe while people work:
   a value changed meanwhile is already under the new key and is left as it is.
5. **Two things cannot be re-sealed**, and the report counts them. A **password** is keyed with
   the secret key: the owner's next sign-in rewrites it. A **recovery code** is a digest of a code
   nobody stored: its owner makes a new set (Your account → Two-factor sign-in → *New recovery
   codes*). Both work while the old key is in the file.
6. **Remove the old line** when `admin rekey --status` says nothing sealed needs it and the
   passwords and codes it lists are rewritten, or you accept issuing `admin reset-password` to
   those people (on Kubernetes, in the vault, then the Secret as in step 2). Restart again (step
   3). Keep the retired key **with the backups made before the rotation** until they age out of
   retention: a restore to a moment before step 4 needs it.

`availability check-key` accepts a file in the middle of a rotation: it passes when any of its keys
is this database's.

## 8. Kubernetes

The chart's shape (ADR #542): two appliance pods, one **leader** holding the schema's instance lock
and one **standby** waiting for it; a CloudNativePG cluster of three instances, one replica
synchronous; backups through the Barman Cloud plugin. Which pod leads:

```sh
kubectl -n noc get pods -l app.kubernetes.io/component=appliance -L netcorenoc-role
```

Config → Availability shows the same, with the database cluster, the last backup and
the last restore drill.

### When the leader stops

Nothing to do. Measured in the lab ([`deploy/helm/lab`](../deploy/helm/lab/README.md)):

| What happened | The standby leads after | Traps lost |
|---|---|---|
| the leader's pod deleted or restarted (an upgrade, a drain) | about 1.5 s | direct UDP: a fraction of a second while the load balancer's address moves; through a broker proxy: none |
| the leader's node switched off or killed | about 5 s | direct UDP: about 1.5 s |
| the leader's node cut from the network (ADR #623) | about 15 s | direct UDP: that long; through a broker proxy: none |
| the leader **hung**, its connections alive | `appliance.watchdogSeconds` (60 s) | direct UDP: that long; through a broker proxy: none |
| the database's primary lost | no switch: the leader reconnects (3 s for its pod, 30 s for its node) | none: the spool holds them |
| one node with **both** the leader and the primary | about 80 s, or 45 s with [a shorter grace](install.md#how-soon-a-dead-server-is-noticed) | direct UDP: that long; through a broker proxy: none |

The old leader keeps receiving until its successor holds the trap Service, then lets go; what it
received and never classified is handed over through the database and classified once. A leader
that does not answer the network loses its session in the database, and the lock with it, within 11 s;
one that answers and does nothing, after `watchdogSeconds`; if it wakes, it finds the lock taken and
restarts as the standby. A trap that arrives late — a
proxy's spool, a hand-over — never reopens an alarm a later clear closed, and a clear that arrives
before its raise closes it when the raise comes.

**Hand over on purpose** (before maintenance on the leader's node): Config → Availability → *Hand over*, behind a step-up, or `kubectl -n noc delete pod <leader>`. A
`kubectl drain` does the same, one pod at a time (the PodDisruptionBudget keeps one).

### A node that is gone for good

The standby leads without help, but the pods the dead node held — the old leader, a database
instance — stay `Terminating` with their volumes attached, so neither comes back elsewhere. Only
once the node is **really off** (powered down, or its VM deleted; a frozen node may wake):

```sh
kubectl taint nodes <node> node.kubernetes.io/out-of-service=nodeshutdown:NoExecute
```

Kubernetes then deletes those pods and detaches their volumes (non-graceful node shutdown, GA since
1.28). Remove the taint once the node is back or replaced. A pod whose volume is local to that node
stays `Pending` until the node returns: for the database, `kubectl cnpg destroy <cluster> <instance>`
lets CloudNativePG rebuild the instance on another node from the primary.
Source: [Kubernetes, node shutdowns](https://kubernetes.io/docs/concepts/cluster-administration/node-shutdown/).

### Upgrading the nodes, one zone at a time

`kubectl drain <node> --ignore-daemonsets --delete-emptydir-data`, upgrade it, `kubectl uncordon
<node>`, and the next zone only once every pod is ready again. The PodDisruptionBudgets keep one
appliance pod and the database's quorum; a drain of the primary's node waits for CloudNativePG's
switchover. In the lab, three zones drained and restarted in turn under 40 traps a second, through the
broker proxy: none of 5 105 traps lost, the console away 10 to 21 s in each zone that held the leader or
the primary ([measured](../deploy/helm/lab/README.md#k3s-three-servers-on-k3d-adr-546-547)).

**Keep the object store off the nodes you drain with the database**, or outside the cluster. A
switchover waits for the old primary's last WAL to reach the archive; in the lab the store's only
pod sat on the primary's node with a local volume, was evicted, could not start elsewhere, and the
drain waited for a switchover that waited for the archive — until the node was uncordoned. If a
drain of the primary's node hangs, `kubectl -n noc get pods` shows the store's pod `Pending`:
uncordon the node, move the store, then drain again.

### The database fails over

CloudNativePG promotes the synchronous replica, so no committed trap is lost, and moves its `-rw`
Service; the appliance follows it. Check afterwards: `kubectl -n noc get cluster` shows every
instance ready, and Config → Availability's *Database failover* says how many standbys a commit
waits for. `kubectl cnpg promote` switches over on purpose.

**It does not promote when the primary and a replica are both gone** (`failoverQuorum`, ADR #623): a
commit is confirmed by one of the two replicas, and the one that is left may be the other. Traps go on
being received and wait in the spool. Bring either node back and it goes on by itself. Only if neither
will return, `kubectl cnpg promote -n noc netcorenoc-db <instance>` accepts that the last commits may
be missing. Source: [CloudNativePG, failover quorum](https://cloudnative-pg.io/docs/1.30/failover).

**A replica that never becomes ready again**, which *Database failover* names, has a history that parted
from the primary's: it was the primary, or was ahead, when it went. CloudNativePG cannot always rewind
it. Save what it has if it matters, then rebuild it from the primary with the command the check copies:
`kubectl cnpg destroy -n noc netcorenoc-db <instance>`.

### Kubernetes: the backup archive

The plugin archives every WAL segment to the bucket and takes a base backup every night
(`ScheduledBackup`). Alert `NetCoreNOCWALArchiveFailing` means segments are not reaching it: a
restore would stop at the last one that did. Look at the plugin's sidecar in the primary's pod
(`kubectl -n noc logs <primary> -c plugin-barman-cloud`) — usually credentials, the endpoint's CA or
a full bucket — and at `kubectl -n noc get objectstore -o yaml` (`status`).

**After re-creating the database cluster**, give its archive a new name — the plugin refuses a
folder that holds another cluster's WAL (*Expected empty archive*) — and back up at once:

```sh
helm upgrade netcorenoc oci://ghcr.io/leonardosaaads/charts/netcorenoc --version <yours> \
  -n noc -f values.yaml \
  --set database.cnpg.backup.serverName=netcorenoc-db-2
kubectl -n noc create -f - <<'YAML'
apiVersion: postgresql.cnpg.io/v1
kind: Backup
metadata: {generateName: netcorenoc-db-now-}
spec:
  cluster: {name: netcorenoc-db}
  method: plugin
  pluginConfiguration: {name: barman-cloud.cloudnative-pg.io}
YAML
```

**The key files are not in the archive.** `secret.key` and `secrets.key` live in the vault (or the
Secret `netcorenoc-keys`); keep a copy apart from the bucket, and check it opens the database:
`kubectl -n noc exec <leader> -- python -m netcorenoc availability check-key secret <copy>`.

### Restore drill, and a real restore

Restore into a **new** cluster beside the running one, to a moment, from the archive:

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata: {name: netcorenoc-db-drill, namespace: noc}
spec:
  instances: 1
  imageName: ghcr.io/cloudnative-pg/postgresql:18.7-standard-trixie   # the cluster's own
  storage: {size: 10Gi}
  bootstrap:
    recovery:
      source: origin
      recoveryTarget: {targetTime: "2026-12-13 11:32:10+00"}   # omit for the latest
  externalClusters:
    - name: origin
      plugin:
        name: barman-cloud.cloudnative-pg.io
        parameters: {barmanObjectName: netcorenoc-db-backup, serverName: netcorenoc-db}
```

Time it from `kubectl apply` until `kubectl -n noc get cluster netcorenoc-db-drill` is healthy,
compare what matters (`SELECT count(*) FROM netcorenoc.alarm`, the schema's version), then record it
and delete the drill:

```sh
kubectl -n noc exec <leader> -- python -m netcorenoc availability record restore-drill \
  --tool cloudnative-pg --started <epoch> --finished <epoch> --detail 'PITR to <target>, new cluster'
kubectl -n noc delete cluster netcorenoc-db-drill
```

In the lab a point-in-time restore was healthy in 61 s and matched its target.

**A real restore** (the database lost or damaged) is a new install whose cluster the chart builds
from the archive (`database.cnpg.restore`). Write down the folder it restores from (the old
`database.cnpg.backup.serverName`, or the cluster's name when it was empty) and the moment, then:

```sh
helm uninstall netcorenoc -n noc        # the cluster and its volumes go; the bucket and your Secrets stay
helm install netcorenoc oci://ghcr.io/leonardosaaads/charts/netcorenoc --version <yours> \
  -n noc -f values.yaml --wait --timeout 20m \
  --set database.cnpg.restore.enabled=true \
  --set database.cnpg.restore.serverName=netcorenoc-db \
  --set database.cnpg.restore.targetTime='2026-12-13 11:32:10+00' \
  --set database.cnpg.backup.serverName=netcorenoc-db-2
```

The chart refuses a `backup.serverName` equal to the folder restored from: the new cluster would
write over the archive it came from. The owner gets a new generated password (`<cluster>-app`), the
runtime role keeps its password (the same Secret or vault entry), and the same key files open the
restored rows. Keep the four values in `values.yaml` afterwards: CloudNativePG reads the bootstrap
only once, and leaving them keeps the spec unchanged. Through the chart, the lab's restore was
healthy in 70 s with its replica.

### Resize the pods

Config → Availability → *Pod size*: CPU and memory, saved behind a step-up and applied
to both pods in place (`pods/resize`), with no restart; the leader re-applies them every 10 s, and a
pod created later starts at the chart's `resources` and is resized at once. Requests equal limits,
so the pods stay in the Guaranteed QoS class. Raise the chart's value too, so a new node's pod
starts the right size.
