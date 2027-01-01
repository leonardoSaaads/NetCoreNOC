# Configuration

**Everything is optional.** NetCoreNOC starts with nothing set and works: it needs a trap
destination and nothing else. This page is what each knob does and what turning it costs.

Two mechanisms, and the difference matters:

* **Environment variables** — read once at startup. Changing one needs a restart.
* **Stored settings** — a few values an admin changes in the console at runtime, which then take
  precedence over the environment. **Config → Environment** shows every value the appliance runs
  with — environment variables and stored settings alike — with where each came from (the default,
  the environment, or an admin), and the CPU and memory limits of its container with what it uses.
  *"Why is this value what it is?"* has an answer on screen.

## Environment variables

The database's own variables — where it is, its password, the schema — are under
[Database](#database). The installer sets the ones it does not decide itself with `--env NAME=VALUE`
(or its advanced settings step), checks each before it changes anything, and keeps them in
`/etc/netcorenoc/settings.env` for the next run ([install.md](install.md#the-installer-one-command-adr-547)).

| Variable | Default | What it does, and what it costs |
|---|---|---|
| `NETCORENOC_DATA_DIR` | `.` | The directory the appliance keeps its own files in: the trap spool, `<data dir>/spool`. Put it on a real volume (the image sets `/home/netcorenoc`, the systemd unit `/var/lib/netcorenoc`) |
| `NETCORENOC_TRAP_HOST` | `0.0.0.0` | Trap listener bind address. Bind to the management interface rather than everything |
| `NETCORENOC_TRAP_PORT` | `162` | Trap listener UDP port. 162 needs `CAP_NET_BIND_SERVICE` or root; 1162 needs neither |
| `NETCORENOC_HTTP_HOST` | `0.0.0.0` | Console and API bind address |
| `NETCORENOC_HTTP_PORT` | `8080` | Console and API port |
| `NETCORENOC_ALLOWLIST` | *(accept all)* | Comma-separated source CIDRs allowed to send traps. **Unset means every source is accepted**, and the console shows admins a persistent banner until you set it. Denied datagrams are counted, never silently dropped |
| `NETCORENOC_TLS_CERT` / `NETCORENOC_TLS_KEY` | *(unset)* | Enable built-in TLS. Both must be set. The session cookie gains `Secure` automatically |
| `NETCORENOC_RETENTION_DAYS` | `7` | Pruning horizon for cleared/closed **operational** history. It does **not** govern the feedback dataset — those have their own tiers below |
| `NETCORENOC_AUDIT_RETENTION_DAYS` | `365` | Retention for the audit log. Pruning is admin-triggered only, never automatic |
| `NETCORENOC_LOG_JSON` | *(off)* | Structured JSON logging. Anything other than empty, `0`, `false` or `False` enables it |
| `NETCORENOC_SMTP_PASSWORD` | *(unset)* | The SMTP password for recovery email (v0.30.0). When set it is used and Config → Email's password field is ignored, so the password never enters the database or its backups. The rest of the mail server is configured in the console |
| `NETCORENOC_REARM_S` | `3600` | Seconds an active alarm may be silent before its next trap counts as a **new occurrence** (its clear was probably lost) and opens a new situation. `0` = a repeat always stays in its situation. [`operate.md`](operate.md#4-how-alarms-repeat-clear-and-come-back) |
| `NETCORENOC_KPI_TARGET_S` | `60` | The classification KPI's **target**: seconds from each trap's own arrival to the commit that places it in a situation. A trap past it is counted as late on the Overview's trap pipeline. An admin's value saved on **Config → General** overrides this one, without a restart (#451) |
| `NETCORENOC_KPI_LIMIT_S` | `120` | The KPI's **limit** (at or above the target): a trap past it is counted as a breach and raises a warning. Neither number ever discards a trap — a late trap is still classified (#451) |
| `NETCORENOC_INGEST_PROCESSES` | `1` | `1` receives traps in a **process of their own** that spools each datagram raw, with decoding in another (#449, #450). `0` keeps the receiver in the main process **without the spool**: a trap that arrives while its queue is full is dropped. For development only. Give the container at least two CPUs with `1` |
| `NETCORENOC_SPOOL_DIR` | *(`<data dir>/spool`)* | Where accepted traps wait, on disk, to be classified. Mode 0700; put it on a real volume, on the appliance's own host (#450) |
| `NETCORENOC_SPOOL_MAX_MB` | `2048` | The spool's ceiling. About 200 bytes a trap, so the default holds about ten million waiting traps; past it new traps are counted as dropped and a warning says so. Classified traps are deleted from it as the database makes them durable (#450) |
| `NETCORENOC_STANDBY` | `0` | `1`: a second appliance on the same schema **waits as a standby** instead of stopping, and takes over when the leader stops (ADR #542). While it waits it answers `/healthz` (200) and everything else 503, hands what its own spool still holds to the leader, and waits out a database that is not up yet or a schema not yet migrated. The Helm chart sets it |
| `NETCORENOC_WATCHDOG_S` | `0` | A leader that has not reached the database for this many seconds **stops itself**, so its orchestrator restarts it as a standby and the other pod leads (ADR #542). The database also ends the leader's session when it stays silent that long (`idle_session_timeout`), so a frozen node lets the lock go. Longer than a database failover (the chart sets 60). `0` = never |
| `NETCORENOC_KUBE_PODS` | *(unset)* | Under Kubernetes, the StatefulSet's pod names, comma-separated: the pods the leader labels (`netcorenoc-role=leader` on itself, `standby` on the others, so the Services reach the leader only) and resizes in place from **Config → Availability** (ADR #542). Unset outside a cluster; the chart sets it to the names its Role grants |
| `NETCORENOC_KUBE_DATABASE` | *(unset)* | Under Kubernetes, the CloudNativePG `Cluster` the appliance's database is (the chart sets it with `database.mode: cnpg`). **Config → Availability** then reads it and its Barman Cloud `ObjectStore` from the API: the failover check reports the operator's instances and primary (its `-rw` Service follows a failover, so one host is enough), and the backup check counts the plugin's newest base backup (ADR #542). Read-only, by name, as the chart's Role grants |
| `NETCORENOC_SEARCH_JOB` | *(unset)* | Under Kubernetes, the file holding the site search's Job template (JSON; the chart mounts it from a ConfigMap with `search.job.enabled`). Set, the leader runs each site search as a Job with its own CPU and memory, on a node it is not on where there is one, instead of in its own pod: a fit never takes the trap receiver's CPU. Unset, or unusable (logged), the search runs in the appliance's process, as on Compose (ADR #558) |
| `NETCORENOC_TRUSTED_PROXIES` | *(unset)* | Addresses or CIDRs of the reverse proxies in front of the console (a Gateway's Envoy pods): their `X-Forwarded-For` and `X-Forwarded-Proto` are believed, so a sign-in is throttled and audited by the client's address and the session cookie is `Secure` behind TLS (ADR #542). Unset: no forwarded header is believed |

**Every one of them is validated at startup and refuses by name.** A port outside 1–65535, a
retention that is not a number, an allowlist entry that is not a CIDR, a TLS path that cannot be
read, exactly one of the two TLS variables set, a database URL that is not `postgresql://`, a
password file that cannot be read, a schema name that is not one: the process prints one sentence
naming the variable and exits 2. An empty value is not the same as an unset one —
`NETCORENOC_RETENTION_DAYS=` is a value, and it is refused.

### The host's socket buffer, for storms

Since #450 the receiver only reads the socket and appends each datagram to the spool — no decoding
on that path — so it drains the socket as fast as the kernel fills it. Measured: 20 000 traps at
5 000/s into an 8 MiB buffer, none lost (decoding first, the same storm lost 4 238 in the kernel).
What remains is an **instantaneous** burst larger than the buffer itself, which no reader can
outrun: the kernel drops the excess before any process sees it, the one loss nothing in the
appliance can count. The trap socket asks for 32 MiB; Linux grants at most `net.core.rmem_max`, and
the appliance logs a warning at start-up when it got less. On the host (not in the container — the
setting is not per container):

```sh
sudo sysctl -w net.core.rmem_max=33554432
echo 'net.core.rmem_max=33554432' | sudo tee /etc/sysctl.d/90-netcorenoc.conf
```

`make storm` (`tools/storm_check.py`) measures what this host actually does with a storm, trap by
trap, and exits non-zero if any trap was not kept (#447-#451).

## Database

NetCoreNOC keeps its whole state in **PostgreSQL 18** (17 is accepted), in one schema of one database
(#452). At every start the appliance creates the schema if it is missing — revoking its privileges
from `PUBLIC` — and applies the pending migrations, each in its own transaction and recorded with a
checksum in `schema_migrations`. Docker Compose runs a PostgreSQL for it and needs none of the
variables below; [`install.md`](install.md#the-database-on-the-same-host) creates a role and a
database on a host.

| Variable | Default | What it does, and what it costs |
|---|---|---|
| `NETCORENOC_DATABASE_URL` | `postgresql://netcorenoc@localhost:5432/netcorenoc` | The server, the role and the database. Query parameters go to the driver: `sslmode=require` encrypts, `sslmode=verify-full&sslrootcert=<file>` also verifies the server, `host=/var/run/postgresql` uses a Unix socket. Keep the password out of it — it is an environment variable — and use the file below |
| `NETCORENOC_DATABASE_PASSWORD_FILE` | *(unset)* | A file whose content is the role's password: a Docker or Kubernetes secret, a systemd credential (`LoadCredential=`). Read once at start, surrounding whitespace ignored, never copied into the environment. The log, the CLI's messages and the Settings screen show the URL with the password as `***` |
| `NETCORENOC_DB_SCHEMA` | `netcorenoc` | The schema the tables live in: lower-case letters, digits and `_`. **One appliance per schema**: the appliance holds a session advisory lock on it, and a second one started against the same schema stops at start. Two appliances may share a database in two schemas |
| `NETCORENOC_DB_READERS` | `4` | Connections, 1–64, that the console's reads run on besides the one writer. Each read is its own `REPEATABLE READ READ ONLY` snapshot and never waits for the engine's batch. The appliance holds at most 1 + this many connections |
| `NETCORENOC_DB_STATEMENT_CACHE` | `1024` | Prepared statements the driver (`asyncpg`) keeps per connection; `0` turns the cache off. Lowering it saves server memory and costs a parse per statement |
| `NETCORENOC_DATABASE_OWNER_URL` | *(unset)* | The **schema owner's** URL, when the appliance's own role (`NETCORENOC_DATABASE_URL`) is not the owner. Used at start, and by `db migrate`, to create and migrate the schema and grant the runtime role its privileges; then closed. Unset, the appliance's role must own the schema (it is then warned about) |
| `NETCORENOC_DATABASE_OWNER_PASSWORD_FILE` | *(unset)* | The owner's password, from a file, as for the runtime role |
| `NETCORENOC_DB_RUNTIME_ROLE` | *(unset)* | For `db migrate` run as the owner: the role to grant the runtime privileges to (Compose: `netcorenoc_app`) |
| `NETCORENOC_DB_RUNTIME_URL` | *(unset)* | For `db migrate` run as the owner of a database that has no such role yet: the URL the appliance will use (its `NETCORENOC_DATABASE_URL`). The role is created, or given its password when that one does not sign in, and never otherwise touched. The server receives the password's SCRAM verifier, never the password (ADR #576). The Helm chart sets it |
| `NETCORENOC_DB_RUNTIME_PASSWORD_FILE` | *(unset)* | That role's password, from a file: printable ASCII |
| `NETCORENOC_SECRET_KEY_FILE` | `<NETCORENOC_DATA_DIR>/secret.key` | The key that seals personal data and secrets in the database and keys the password hashes and the audit chain (ADR #453). Created owner-only (`0600`) on the first start; a file any user may read is refused. **Back it up apart from the database**: without it every sealed value and every password is unreadable. One key per line, the one in use first: a rotation adds a line (ADR #544) |
| `NETCORENOC_SECRETS_KEY_FILE` | `<NETCORENOC_DATA_DIR>/secrets.key` (the image: `/var/lib/netcorenoc-vault/secrets.key`, on a volume of its own) | The **second** key the NOC's device credentials are sealed under (ADR #455): a credential opens only with the database row, `secret.key` **and** this file. Created owner-only on the first start; a file any user may read is refused. Keep it **apart** from `secret.key` — in one directory, a copy of that directory opens every credential, and the vault's screens say so. Back it up separately: without it every stored credential is lost (store them again) |
| `NETCORENOC_DB_CONNECT_TIMEOUT_S` | `10` | How long each host of the URL is given to answer before the next is tried (ADR #540). With several hosts, a failover is followed within this per host that is down |
| `NETCORENOC_DB_TCP_USER_TIMEOUT_S` | `30` | How long a connection whose server went silent — a host lost, a cable cut — is kept before it is given up (`TCP_USER_TIMEOUT`, with keepalives). Without it the kernel waits about 15 minutes, and so would the appliance |
| `NETCORENOC_DB_BACKUP_ROLE` | *(unset)* | The backup service's role (Compose: `netcorenoc_backup`). `db migrate` lets it record its runs through `record_backup_run`, and grants it nothing else; `deploy/postgres/20-netcorenoc-backup.sql` creates it ([`runbook.md`](runbook.md#2-back-up)) |
| `NETCORENOC_NOC_CHECK_S` | `300` | How often, in seconds, the vault checks that each monitored credential's endpoint answers (the status light, ADR #457). Sixteen checks at once, 5 s each, never on the trap path; `0` turns scheduled checks off (a custodian can still press *Check now*) |

The maintenance CLI (`python -m netcorenoc …`) reads the same variables and **refuses a schema
that is not there** rather than creating it — an `audit verify` run against an empty schema would
report someone else's empty chain as intact. `db migrate` is the command that creates it.

### Several hosts: following a failover (ADR #540)

With a highly available PostgreSQL that has no single writable address — a primary and standbys
behind no proxy — name every host and ask for the writable one. (CloudNativePG's `-rw` Service and
a managed service's endpoint already follow the primary: one host is enough there.)

```sh
NETCORENOC_DATABASE_URL='postgresql://netcorenoc_app@pg1:5432,pg2:5432/netcorenoc?target_session_attrs=read-write'
```

The appliance tries the hosts in turn, each for `NETCORENOC_DB_CONNECT_TIMEOUT_S`, and writes only
to the one that accepts writes; its readers do the same. When the primary goes — refused, silent
past `NETCORENOC_DB_TCP_USER_TIMEOUT_S`, or **frozen**: a writer that has waited 5 s on one
statement while another host answers as the primary is cut and follows it — the traps accepted
meanwhile wait in the spool and are classified once it reconnects, each exactly once; the commits
the old primary acknowledged but never shipped are replayed from the spool too. `/readyz` answers
503 while the appliance is connected to a standby. Config → Availability shows the
hosts, the one written to, the standbys and every switch.

An IPv6 literal in a list of hosts cannot be parsed in the URL's host part (`h1,[fd00::2]:5432`):
put it first, or name the hosts in the query — `postgresql://netcorenoc_app@/netcorenoc?host=h1,fd00::2&port=5432,5432&target_session_attrs=read-write`.
`target_session_attrs` also takes `primary` (the same here) and `prefer-standby`, which the
appliance has no use for: it writes.

The backup service follows the primary through libpq's own variables (`PGHOST=pg1,pg2`,
`PGTARGETSESSIONATTRS=read-write`). Its schedule is Compose's: `NETCORENOC_BACKUP_AT` (UTC,
`02:30`), `NETCORENOC_BACKUP_KEEP_DAYS` (`14`) and `NETCORENOC_BACKUP_FULL_EVERY_DAYS` (`7`), in
`.env` ([`runbook.md`](runbook.md#2-back-up)).

### Two roles: one owns the schema, the appliance's owns nothing

A role that owns its tables can alter, drop and truncate them, disable the append-only triggers and
rewrite the audit log — and so can any injection or code-execution bug running as it. Give the
appliance a role that only reads and writes rows (ADR #453):

```sql
-- as an administrator of the database, in psql
CREATE ROLE netcorenoc     LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;  -- owner
CREATE ROLE netcorenoc_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;  -- runtime
\password netcorenoc
\password netcorenoc_app
GRANT CREATE, CONNECT ON DATABASE netcorenoc TO netcorenoc;
GRANT CONNECT ON DATABASE netcorenoc TO netcorenoc_app;
```

`\password` sends a verifier. `CREATE ROLE … PASSWORD '…'` sends the password itself, and a server
that logs DDL keeps it in its logs, unless it masks it as Supabase does.

Then either run the migrations as the owner before each upgrade —
`NETCORENOC_DATABASE_URL=<owner URL> NETCORENOC_DB_RUNTIME_ROLE=netcorenoc_app python -m netcorenoc
db migrate` — or give the appliance `NETCORENOC_DATABASE_OWNER_URL` as well, and it migrates and
grants at start. The runtime role gets `SELECT, INSERT, UPDATE, DELETE` on the tables and nothing
on the twelve append-only ones beyond reading and appending; it cannot run DDL, truncate, disable a
trigger or delete an audit row (`prune_audit_log` prunes, and refuses the last day). It is also the role
the database keeps customers apart for (ADR #610): PostgreSQL applies row policies to it and not to the
owner. Started with a role that owns the schema, the appliance works as before and logs that it does. **Compose
does this for you** (`db-migrate` and `netcorenoc_app`), **and so do the Helm chart and the installer
on Kubernetes**, with a managed database too: given the owner's URL (on Supabase, `postgres`), the
migration makes `netcorenoc_app` itself (`NETCORENOC_DB_RUNTIME_URL`, ADR #576).

### The secret key

`secret.key` (or `NETCORENOC_SECRET_KEY_FILE`) never enters the database, so a stolen backup or
snapshot holds sealed values, keyed password hashes and a keyed audit chain — not what they protect.
Keep it with the appliance and back it up **separately** from the database (`operate.md`). The
appliance records which key sealed the database and refuses to start with another one. A key lost
for good: see `troubleshoot.md`, "The secret key".

A key file holds one key per line (ADR #544): the first is the key in use, the lines after it are
**previous** keys — read, never written with — so a rotation is a new first line, a restart and
`python -m netcorenoc admin rekey` (`runbook.md`, "Rotate `secret.key` or `secrets.key`"). At most
four keys; blank lines and lines beginning with `#` are ignored. The same holds for `secrets.key`.

What PostgreSQL does with the data — durability, vacuum, replication, point-in-time recovery — is
the server's configuration, not the appliance's. The bundled server's settings are in
`docker-compose.yml` (`command:`), sized for 1 GiB and commented.

### The secrets key (the NOC's vault)

`secrets.key` (or `NETCORENOC_SECRETS_KEY_FILE`) is the second wall around the device credentials
the NOC keeps — SSH, SNMP, API tokens (ADR #455). Each credential is sealed under a data key wrapped
with this key, then sealed again under `secret.key`; both layers authenticate where the credential
works, so editing a row's host makes it unreadable rather than redirecting it. The Docker image and
the systemd unit put it in a directory of its own; mount it from a secret store if you have one.
The two keys and the database are three separate backups: any two of them open nothing.

### A managed PostgreSQL (Supabase and others)

`docker-compose.yml` runs the appliance alone against a database you already have once the five
lines ending in `# [managed-db]` are uncommented: the appliance then reads the password from a
Compose secret, `secrets/db_password.txt`.

```sh
mkdir -p secrets
sh -c 'umask 077; cat > secrets/db_password.txt'   # the database password, Enter, Ctrl-D
sudo chown 10001 secrets/db_password.txt            # the appliance's user in the container
# in .env, WITHOUT the password (Supabase: Project Settings -> Database -> Connection string):
# NETCORENOC_DATABASE_URL=postgresql://postgres.<project-ref>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
# NETCORENOC_DATABASE_PASSWORD_FILE=/run/secrets/db_password
docker compose up -d --build --no-deps netcorenoc     # a release's archive: --env-file deploy/images.env --env-file .env up -d --no-build …
```

`--no-deps` starts the appliance alone: without it Compose also starts the bundled database, which
the appliance then does not use. Run `db migrate` against the managed database as its owner first
if the appliance's role is not the owner ([Two roles](#two-roles-one-owns-the-schema-the-appliances-owns-nothing)).
`secrets/` is in `.gitignore` and `.dockerignore`, like `.env`.

**Which Supabase connection string:**

| String | Use it? |
|---|---|
| **Session pooler**, `…pooler.supabase.com:5432` | **Yes.** It works over IPv4 and keeps one server connection per client connection, which the appliance needs |
| Direct connection, `db.<project-ref>.supabase.co:5432` | Yes. IPv6 unless the project has the IPv4 add-on |
| Transaction pooler, port **6543** | **No**, and the appliance refuses to start on it (ADR #575). It lends the same server connection to every client; the lock that keeps one appliance per schema belongs to that connection, so two appliances would both hold it |

**Any other managed PostgreSQL 17 or newer** — Neon, Amazon RDS, Google Cloud SQL, Azure Database
for PostgreSQL, your own cluster — works the same way: only `NETCORENOC_DATABASE_URL` changes. The
rule is the same too: a direct or session-mode endpoint, never a transaction-mode pooler (PgBouncer
with `pool_mode = transaction`). Without Docker, set `NETCORENOC_DATABASE_URL` and
`NETCORENOC_DATABASE_PASSWORD_FILE` directly.

* **TLS.** `sslmode=require` encrypts the connection but would talk to any server that answers.
  Mount the provider's CA certificate and use `sslmode=verify-full&sslrootcert=<path in the
  container>`: until then the console shows a security-posture warning for a database on another
  host (ADR #453).
* **Isolation.** The tables live in their own schema, which Supabase's Data API does not expose (it
  serves `public` and `graphql_public`), and the schema's privileges are revoked from `PUBLIC` when
  it is created: the project's `anon` and `authenticated` roles cannot read a row. Do not add
  `netcorenoc` to the exposed schemas.
* **Connections.** The appliance holds up to 1 + `NETCORENOC_DB_READERS` connections (5 by
  default), a standby one, and a CLI command two or three more while it runs; check they fit the
  plan's limit. Supabase's session pooler takes as many clients per role as its pool is large — 15
  on the smallest sizes — and refuses the next with `EMAXCONNSESSION`: a rolling upgrade of two pods
  passes through 10, so keep `NETCORENOC_DB_READERS` at 6 or less there, or enlarge the pool
  (Database → Settings → Connection pooling).
* **Distance.** Storing a new alarm takes about nine trips to the database, one after the other, so the
  round trip sets how fast a storm is stored (ADR #578; every trap a new alarm, the worst case, on one
  machine; in the first row its CPU is the limit):

  | Round trip | New alarms a second |
  |---|---|
  | 0.1 ms, the same host | 148 |
  | 3 ms, another zone or a pooler in the region | 29 |
  | 7 ms, a nearby region | 11 |

  Run the appliance in the database's region. What a storm brings above that rate waits in the spool,
  on disk, and is stored after; for storms every day, keep the database beside the appliance.
* **The session's settings are set, not asked for** (ADR #575). A pooler answers the start-up packet
  itself: Supabase's drops the time limits a client asks for there, and PgBouncer refuses the
  connection. The appliance sets them once it is connected, so the reader's 30 s limit and the
  fence that frees a frozen leader's lock (`NETCORENOC_WATCHDOG_S`) hold behind either. A role's own
  `statement_timeout` (Supabase: 2 minutes) is lifted for the writer and the migrations.

**On Kubernetes or k3s**, the installer asks for the database and does the rest — the Secrets, the
runtime role, TLS:

```sh
sudo deploy/install/netcorenoc-install --yes --mode k3s --hostname noc.example.com --db managed \
  --db-url 'postgresql://postgres.<project-ref>@aws-0-<region>.pooler.supabase.com:5432/postgres' \
  --db-password-file /root/db.pw --db-ca-file /root/prod-ca-2021.crt
```

`--db-ca-file` is the certificate the provider publishes (Supabase: Database → Settings → SSL
configuration → *Download certificate*): with it the server's identity is verified, without it the
connection is encrypted only, and the installer says so. With the chart alone, the same goes in
`database.external` ([`values.yaml`](../deploy/helm/netcorenoc/values.yaml)).

## Stored settings — three classes, and one of them has no control

The **Settings** screen sorts every parameter into three visibly different classes, because they
answer different questions:

* **Mechanism** — yours to set, with the cost stated beside it. Retention horizons, capture sample
  rates, the allowlist.
* **Hardening-only** — you may make it **stricter and never looser**. The project floor is shown,
  and a looser value is refused with the reason: by the console before it is sent, and by the
  appliance if it is sent anyway. `resolved = max(project floor, deployment policy)`.
* **Structural** — a fact with no edit box. `seal: 0 queries` has no control because it is a
  guarantee, not a preference.

That third class is the one people ask about. A settings screen that let you edit a guarantee would
make it a preference, and the guarantee is the product.

## What the trap receiver accepts (v0.30.0)

**the broker → Traps**, live — no restart. The default needs nothing: SNMPv1 and v2c traps are
accepted whatever their community, and SNMPv3 traps from the users configured there.

| Setting | Default | What it does, and what it costs |
|---|---|---|
| Versions | v1, v2c, v3 | A version switched off is refused into Quarantine with its reason |
| Communities | any | *Only these communities* refuses every other v1/v2c trap. A community is sent in clear text by the protocol, so this filters mistakes, not attackers; for that, use the allowlist or SNMPv3 |
| SNMPv3 users | none | Name, security level (noAuthNoPriv, authNoPriv, authPriv), authentication (MD5, SHA, SHA-224/256/384/512), privacy (DES, 3DES, AES-128/192/256 and Cisco's AES-192/256-C) and passphrases of 8+ characters. Accepted from every device configured with the user, or from one engine ID if pinned |
| Replay protection | on | Refuses a v3 trap more than 150 s behind its sender's clock. Switch off for equipment whose engine boots counter resets on reboot |
| Trap forwarders | none | Relays you run (addresses or networks, up to 64, one list for every broker, on the Default broker's Traps screen). A trap whose UDP source is one of them is the device named in its `snmpTrapAddress.0`; from any other source that varbind is ignored, as it can be forged (ADR #546) |

## Whether a device is there, syslog, gNMI and wiring (v0.34.0)

All on **the broker's own page**, live, and each broker's alone.

| Setting | Default | What it does, and what it costs |
|---|---|---|
| Who answers | on, every 60 s, after 3 | Asks each element whether it is there (ICMP, then TCP 22, 443, 23, 80) and raises an alarm when one that used to answer stops (ADR #605). Behind a remote proxy, the proxy asks. Up to 20 000 addresses for each asker |
| Syslog | off; *notice* and worse; 100 lines a second | Takes syslog over UDP **on the broker's own trap port** (ADR #606). A line that matches a message becomes an alarm, the same one the port's trap raises (ADR #615); any other is kept beside its device. One device never takes more than half the quota, and its last quarter is for errors and worse |
| Access | none | What the broker signs in to its devices with (below) |
| gNMI | — | The steps for [gNMIc](https://gnmic.openconfig.net), which runs beside the devices and sends what they stream as traps (ADR #607). It asks the broker for its devices and their gNMI access, with a token shown once; its configuration is served at `/proxy/gnmic.yaml`; its address goes under *Trap forwarders* |
| Wiring | off | Reads who is wired to whom, by LLDP (below) |

**ICMP** uses the kernel's unprivileged socket, so it needs no capability. Docker allows it from the
start. On a host of your own, or a Kubernetes node that does not, set it, or the TCP ports are the whole
check:

```sh
sudo sysctl -w net.ipv4.ping_group_range="0 2147483647"
```

**Devices that send syslog only to port 514**: publish it onto the trap port. In Compose, uncomment the
line marked `[syslog]`; in the chart, `traps.syslogPort: 514`.

### Wiring

*The broker → Wiring* reads the interfaces and the LLDP neighbours of each device, over SNMP, now and
every six hours (ADR #608), with the broker's own access. Neighbours that are no element here are listed, so that they
can be added. Two things are worth knowing:

* a cable written by hand on an element's page is never changed by a reading;
* a neighbour is joined only when exactly one element answers to its address, chassis or name.

### Access: the broker's, and the NOC's

They are two, and neither opens the other's (ADR #612):

| | The broker's | The NOC's |
|---|---|---|
| Where | The broker → **Access** | The customer → **Access** |
| Whose | The broker's admins | Custodians |
| What | SNMPv1, v2c, v3 and gNMI: to read | SSH, SFTP, Telnet, SNMP, API, mail: to work |
| Read back | Never | By a custodian, with a step-up |

An access is for one device (`10.0.0.7`) or a network (`10.0.0.0/16`); the most particular is tried first. **Test**
asks a device its name with it. Prefer SNMPv3 with SHA-256 and AES: a community, MD5 and DES are for equipment that has
nothing else, and on the device the user or the community should be read-only. Behind a remote proxy, the proxy reads
the devices, with accesses it keeps in memory only: it needs this version too.

**Let the NOC read through the broker** (ADR #613). Two switches: *The broker → Access → Let the NOC read through this
broker*, and *The customer → Access → From its brokers*. It is off until both are on, and either one ends it. The NOC
gets what the device answered, never the access, and its own credential comes first. A customer with several brokers
has a switch for each.

**Circuits, live** (ADR #614). With both switches on, the ports that the customer's circuits pass are read every
minute. *The customer → Circuits* says which are affected, at risk or up, and a circuit draws each port with its
traffic, errors and optical power. A port that goes down without a trap raises the same alarm as the trap. With an SNMP
access alone, and no switch, the broker also asks for each port in alarm until it is up, in case that trap was lost.

The NOC's SSH acts — an agent's `POST /api/noc/exec` and a playbook's `ssh` steps — need the
optional `asyncssh` package: `pip install "netcorenoc[noc]"`. The Docker image includes it; without it an SSH act answers "unavailable", and SNMP GET and reachability still
work (ADR #462).

The NOC's **AI agents** (ADRs #465-#467) need nothing to configure in the environment: an admin
hires them in *NOC → Agents*. An agent the appliance runs itself (**Claude**) needs the optional
`anthropic` package — `pip install "netcorenoc[agents]"`; the Docker image includes it — and an Anthropic API key stored under *Config → AI providers*
as an API token with agent access on. An agent run elsewhere connects to the **MCP endpoint**,
`<console URL>/api/mcp` (Streamable HTTP), with its own key as a Bearer token; put TLS in front of
the console (`NETCORENOC_TLS_CERT` / `NETCORENOC_TLS_KEY`, or a reverse proxy) before an agent
reaches it across a network.

## Outgoing email (v0.30.0)

**Config → Email** configures the SMTP server password-recovery links are sent through. Pick a
provider and its server, port and security are filled in; **Custom SMTP server** exposes host,
port, security (none, STARTTLS, TLS), sign-in, sender, certificate verification and a timeout.
**Send test** delivers one message with the saved settings and shows what the server answered.

| Provider | Server | What people get wrong |
|---|---|---|
| Gmail / Google Workspace | `smtp.gmail.com:587` STARTTLS | needs an **app password**, not the account's |
| Microsoft 365 / Outlook.com | `smtp.office365.com:587` STARTTLS | SMTP AUTH must be allowed for the mailbox |
| Yahoo / iCloud / Zoho | 465 TLS / 587 STARTTLS / 465 TLS | an app-specific password |
| SendGrid / Amazon SES / Mailgun | 587 STARTTLS | the service's SMTP credentials, and a verified sender |

Recovery is offered on the sign-in screen only when email is on, *Offer "Forgot your password?"*
is ticked and a console address for links is set — the address people use to reach the console,
which the link points at. A reset link goes to **the person's own recovery email**, which an admin
gives at the first sign-in (ADR #551) — never to the address this server sends from.

**Replies to customer updates** (ADR #549). The same server sends the update of a customer that has
no mailbox of its own. To have the replies read and put on their cases, tick *Read the replies…* in
the wizard's **Replies** box (or *Read replies* on the card) with the same account's IMAP server —
`imap.gmail.com:993` for Gmail, `outlook.office365.com:993` for Microsoft, `imap.mail.yahoo.com`,
`imap.mail.me.com`, `imap.zoho.com`; the sending-only services have none. The login is the one
above. Every minute the new messages are read by UID — opened or not — and only those naming a case
(`[NetCoreNOC #N]` in the subject, or answering one of its messages) from an address a customer of
that case registered are taken; the rest of the mailbox is never read whole, recorded or changed.

## Single sign-on

**Config → Single sign-on**: the identity provider people sign in through, what each of its groups gives,
who may still use a password, and provisioning. Nothing of it is an environment variable: the client
secret is sealed in the database, like the mail server's. [`sso.md`](sso.md) has every step.

## Plugins

On each customer's page, under **Access**, **Communications** and **Routines**. Nothing of it is an environment
variable: the documents and their sealed tokens are in the database. [`plugins.md`](plugins.md) has every step.

A server a plugin uses runs in a container of its own, one for each customer. In the chart:

```yaml
plugins:
  servers:
    - name: acme-mqtt
      customer: acme
      image: registry.example.com/acme-mqtt@sha256:…
      env: {MQTT_HOST: mqtt.acme.example}
      secret: acme-mqtt                            # a Secret you create
      secretFiles: [MQTT_PASSWORD, PLUGIN_TOKEN]   # its keys, each given as <key>_FILE
      egress: [{cidr: 192.0.2.10/32, port: 1883}]  # all it may reach
```

The plugin's address is then `http://netcorenoc-plugin-acme-mqtt:8080/mcp`, for a release called
`netcorenoc`. It needs `networkPolicy.enabled` and a cluster whose network enforces policies. For Compose, see
[`plugins.md`](plugins.md#a-device-netcorenoc-does-not-speak-to).

## Retention: three tiers, and lowering one deletes rows

The feedback dataset has its own retention, separate from `NETCORENOC_RETENTION_DAYS`:

| Tier | Default | Holds |
|---|---|---|
| `sink_days` | 21 days | Every evaluated pair, before anything is promoted or truncated |
| `sink_rows` | 2 000 000 | A row cap on the same tier |
| `training_days` | 365 days | Pairs promoted into the corpus by an operator label |
| `audit_days` | 730 days | The provenance a promoted pair's label rests on |

Three things about this table are load-bearing:

* **The ordering is enforced**, not advisory: `sink_days < training_days ≤ audit_days`. The sink
  holds rows whose destiny is undecided, and the corpus may not outlive its own provenance. A
  policy that breaks the order is refused.
* **The row cap almost certainly governs, not the 21 days.** At roughly 62 pair rows per trap, two
  million rows is about **nine hours at 1 trap/s**. Most deployments have hours of labelling
  window, not three weeks. Whoever raises the cap should also decide what `sink_days` is *for* once
  it can never bind.
* **Lowering a tier deletes rows and there is no undo.** So the endpoint previews by default, and
  both the preview and the change are audited.

```sh
python -m netcorenoc dataset stats     # rows, and the window you ACTUALLY have
python -m netcorenoc dataset retention # the tiers as they resolve right now
```

### A customer's closed cases

*NOC → the customer → Records*, for that customer's admins (ADR #611). Off until somebody sets it: cases
are kept for good. **Files** and **what was written** each have their own time, from 30 days to ten years
after the case closes. What is left is the case's dates, priority, cause, resolution and outages. A case
of two customers waits for both. What a shorter time erases today is counted before it is saved, and
saving it asks for your password and a code.

## Capture is on by default

Every evaluated pair is recorded at the moment of the decision, because none of it is recoverable
afterwards — `A` and `E` decay continuously, and an alarm row is overwritten on re-fire. Six months
not captured cannot be reconstructed, which is why the default is on.

It costs what it costs, and the appliance will tell you:

```sh
python -m netcorenoc dataset stats
make bias-report
```

**Capture is admin-only, everywhere.** It runs engine-side, where visibility scoping does not exist
and must not — correlation learns across the whole estate — so the dataset contains every network
element, entity and raw varbind, ungoverned by any scope policy. That makes it a bypass of the
visibility model by construction, and it is treated as one: no route below `admin` reads a dataset
row, on any path, in any format.

## What is deliberately not configurable

* **The evidence standard.** Sufficiency floors, the discrimination floor, the sealed holdout's
  query count. A deployment may make them stricter; nothing makes them looser. Mechanism is
  configurable; the standard of evidence is not.
* **The audit action catalog.** Frozen, with a completeness test. A new action is a decision, not a
  setting.
* **Anything that would need a build step.** No `package.json`, no bundler, no npm — and that is a
  test (`tests/ui/test_build_step.py`), not an intention.

## Retuning correlation

The three-term link score is a seam, not a constant, and an admin can retune it — see
[`correlation.md`](correlation.md#retuning-the-formula). Preview before you apply: a read-only
what-if re-partitions your own recent alarms under the candidate parameters and shows what would
merge and what would split, before anything is committed.
