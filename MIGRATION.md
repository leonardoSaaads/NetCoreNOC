# Upgrading NetCoreNOC

**Every schema migration is forward-only, additive and automatic**, applied at startup and again by
`make migrate` (`python -m netcorenoc db migrate`). One upgrade is more than a migration: leaving
SQLite for PostgreSQL copies the database **once**, with a command that verifies every row and the
audit chain before it commits — [below](#unreleased--postgresql-replaces-sqlite-import-once). Your
alarms, learned state, sessions, tokens and audit chain survive every upgrade in this table, and
that one.

Two rules that have held since v0.1.0 and are not going to change:

* **Nothing new is on by default.** A release that adds a capability adds it switched off; the
  releases that changed how a *decision* is made are called out below and there are three — v0.26.0
  changed the default decider, and v0.27.0 retires the formula as a decider altogether (it stays
  only as the fail-safe).
* **A removed setting is a startup error, never a silent no-op.** An ignored `OPTICORR_ALLOWLIST`
  would mean every trap source was accepted while you believed otherwise. The process refuses to
  start and names the replacement.

## What you have to do

1. **Back up first**: on PostgreSQL, a `pg_dump` of the schema — `python -m netcorenoc backup
   <file>`, or with Compose the command in
   [`docs/operate.md`](docs/operate.md#8-backups-upgrades-and-checks). On SQLite (v0.30.0 and
   earlier) the same command copied the file (from v0.28.0; before it, stop the appliance and copy
   the database file and its `-wal` file).
2. Read the rows of the table between your version and the new one. A row that starts with a bold
   instruction (for example **Unset …**) needs an action; the rest are "install and start".
3. Install and start. Migrations run by themselves at start.

| From → to | What you must do |
|---|---|
| v0.1.0 → v0.2.0 | Nothing. `OPTICORR_API_TOKEN` still works and warns once |
| v0.2.0 → v0.3.0 | **Unset `OPTICORR_API_TOKEN`** and issue a service token per client — see below |
| v0.3.0 → v0.4.0 | Nothing. The rename lands; `OPTICORR_*` still works and warns |
| v0.4.0 → v0.5.0 | Nothing — packaging and structure only |
| v0.5.0 → v0.6.0 | **Rename every `OPTICORR_*` variable to `NETCORENOC_*`** — see the table below |
| v0.6.0 → v0.7.0 | Nothing. Governance ships inert: no roles assigned, no scopes, nothing filtered |
| v0.7.0 → v0.7.1 | Nothing, and **upgrade promptly** — it closes a write-perimeter hole |
| v0.7.1 → v0.7.4 | Nothing — internal structure and two guard fixes |
| v0.7.4 → v0.7.5 | Nothing. Fixes the feedback path *before* v0.8.0 builds a dataset on it |
| v0.7.5 → v0.8.0 | Nothing, but **read "capture starts" below** — this one costs disk |
| v0.8.0 → v0.8.1 | Nothing. One CLI report's output format changed |
| v0.8.1 → v0.9.0 | Nothing. Models train in the shadow; **nothing groups differently** |
| v0.9.0 → v0.9.2 | Nothing. Existing labels are untouched by either migration |
| v0.9.2 → v0.10.0 | Nothing, and **read "the seal" below** — one action there is irreversible |
| v0.10.0 → v0.10.1 | Nothing |
| v0.10.1 → v0.11.0 | Nothing. Promotion ships requiring an admin; **nothing promotes itself** |
| v0.11.0 → v0.12.0 | Nothing. Contributors need Node ≥ 18 for `make dom` |
| v0.12.0 → v0.13.0 | Nothing. The console is new; **if you reverse-proxy it, see below** |
| v0.13.0 → v0.14.0 | Nothing. Four scorer kinds exist; the additive one is still champion |
| v0.14.0 → v0.15.0 | **Nothing at all.** Documentation only — `src/` is byte-identical |
| v0.15.0 → v0.15.1 | Nothing — packaging and repository structure only |
| v0.15.1 → v0.15.2 | Nothing, but **the console loses a panel and a bad setting now exits** — see below |
| v0.15.2 → v0.15.3 | Nothing, but **the appliance now refuses to lose its last admin, and may mint one on boot** — see below |
| v0.15.3 → v0.15.4 | Nothing — a packaging fix. **If you ran v0.15.3 in Docker, rebuild the image** (F85) |
| v0.15.4 → v0.15.5 | Nothing, but **the theme control stops being a three-state ring** — see below |
| v0.15.5 → v0.16.0 | Nothing, but **every situation status you have ever seen is renamed** — see below |
| v0.16.0 → v0.16.1 | Nothing. `0015` widens one index; **no situation regroups and no verdict changes** |
| v0.16.1 → v0.16.2 | Nothing to run — **no migration** — but situations that were being closed will stop being closed. Read below |
| v0.16.2 → v0.16.3 | Nothing to run. `0016` moves the names you already set and **they start appearing on Entities**. Read below |
| v0.16.3 → v0.16.4 | Nothing to run — **no migration** — but the console is rearranged and two `/api/stats` keys are new. Read below |
| v0.16.4 → v0.16.5 | Nothing to run — **no migration**. CPU, memory and storage appear in the health control, read from `/proc` and the cgroup; `POST /api/alarms/clear` is new |
| v0.16.5 → v0.16.6 | Nothing to run — **no migration** — but four screens are redrawn and one `/api/stats.resources` key is new. Read below |
| v0.16.6 → v0.16.7 | Nothing to run — **no migration**. The Overview leads with active alarms by severity, and on a fresh appliance that panel reads *not measured* rather than zero. Read below |
| v0.18.0 → v0.19.0 | Nothing to run. **Two migrations apply at boot** (`0017`, `0018`) and both are additive: two nullable columns on `challenger_run` for the learning curve, and two indexes on `dataset_pair`. Correlation groups differently on estates of many elements — deliberately, and narrower. Read below |
| v0.19.0 → v0.20.0 | Nothing to run. **No migration.** The console is rearranged again — the Overview, the situation card and the restructure controls — and one API field is gone from `/api/situations/{id}`. Read below |
| v0.20.0 → v0.21.0 | Nothing to run. **Three migrations apply at boot** (`0019`, `0020`, `0021`), all additive. But **read below**: your existing alarms start carrying a severity they did not carry before, some of your entities were never entities, and the container image needs one new OS package |
| v0.21.0 → v0.21.1 | Nothing to run. **No migration.** The Maintenance screen is rebuilt, the Overview gains a *Planned work* card, and `GET /api/maintenance-windows` returns a **smaller `total`** than it did — it now counts what the filters and your visibility scope actually permit. Read below if you read that field |
| v0.21.1 → v0.22.0 | Nothing to run. **Three migrations apply at boot** (`0022`, `0023`, `0024`), all additive. The console is repaired screen by screen, d3 is gone, four capabilities are new, and a running maintenance window can no longer be re-timed from its start. Read below |
| v0.22.0 → v0.23.0 | Nothing to run. **No migration.** Four read-only API routes, no new capability. The Overview's activity chart now counts alarms **active** at each point rather than raises per bucket, and `/api/situations/{sid}` carries two more fields per alarm. Read below |
| v0.23.0 → v0.24.0 | Nothing to run. **No migration.** A maintenance window created from now on **discards** what it suppresses — nothing surfaces when it ends unless the window opts in — and alarms the appliance could not grade may now carry a default severity from the built-in trap pack. Read below |
| v0.24.0 → v0.25.0 | Nothing to run. **One migration applies at boot** (`0025`, additive). Users, Service tokens and Governance are now one screen, **People & access**, and an account an admin creates must set its own password at first sign-in. Read below |
| v0.25.0 → v0.26.0 | Nothing to run. **One migration applies at boot** (`0026`, additive). **This build ships no model** (#422), so the formula keeps grouping and the bell says why; a later build that carries a passing model takes over without an admin's action unless the formula was chosen. Situations that fully clear are held five minutes. Autonomy is off. Read below |
| v0.26.0 → v0.27.0 | Nothing to run. **One migration applies at boot** (`0027`, additive). **The pre-trained models decide from the first trap and the formula is retired as a decider**: an appliance that had chosen the formula or a site model hands the choice to the league's judge (one appended row; an admin can pin a model). Alarms a model would add to a situation an operator confirmed now wait in **Pending**. Read below |
| v0.27.0 → v0.28.0 | Nothing to run; **no migration**. Behaviour you will notice: an alarm that repeats after more than an hour of silence with no clear, or after its situation was closed, now opens a **new** situation (`NETCORENOC_REARM_S`, 0 restores the old behaviour); a trap whose severity reads `cleared` clears its alarm on the first clear; reboots and other notifications without a clear end after 5 minutes; a port that keeps bouncing stays in one situation. With Compose, `NETCORENOC_TRAP_PORT` in `.env` now really moves the trap port. New commands: `python -m netcorenoc backup` and `admin reset-password` |
| v0.28.0 → v0.28.1 | Nothing to run; **no migration, no behaviour change.** Only if you use the development lab: `NETCORENOC_TESTBED_STATE` is now `NETCORENOC_LAB_STATE`, the lab lives in `tests/lab/` (was `testbed/`), and its compose volume is `netcorenoc-lab-data` (a lab started with the old compose file keeps its data in `netcorenoc-testbed-data`; remove it with `docker volume rm netcorenoc-testbed-data`). Contributors: tests are in area folders under `tests/` — see `tests/README.md` |
| v0.28.1 → v0.29.0 | Nothing to run; **migration 0028** (schema 28) is additive — one table (`situation_event_moved`) and two `host_sample` columns. **An agent that omits `patch_s` now gets a 1-minute patch band (was 10 minutes)**; send `patch_s: 600` to keep the old one. Behaviour you will notice: a move of several alarms is one gesture, and ticking every member offers a merge instead; a window over six hours can be confirmed as it is created (`confirm: true`); the league has seven members (XGBoost and k-nearest neighbours join) and the judge averages six suites, so the deciding model may change; Overview charts read the peak per bucket on fixed boundaries |
| v0.29.0 → v0.30.0 | Nothing to run; **migration 0029** (schema 29) is additive — `user.email` and the `password_reset` table. **An admin can no longer be narrowed**: a stored capability-policy entry for the admin role or for an admin person is now inert (every admin holds every capability again) and the write routes refuse new ones; give a person the editor role to give them less. **A narrowed admin service token no longer keeps `rbac.*`/`scope.*`** — it holds exactly what its entry says. **Docker: rebuild the image** so SNMPv3 privacy works (`pip install "netcorenoc[snmpv3]"` outside Docker). New and off until configured: Settings → SNMP (v1/v2c/v3 and communities; the default is unchanged — every v1/v2c trap accepted), Settings → Email and recovery by email. An SNMPv3 trap is no longer quarantined as `unsupported-snmp-version-3`: it is accepted for a configured user, or quarantined with the reason (`v3-unknown-user`, …) |

*(This table has no rows for v0.17.0 or v0.18.0: neither release wrote one, and inventing upgrade notes for a release somebody else built would be describing an upgrade nobody tested.)*

## Unreleased — availability: backups to a moment and a database that can fail over (#540)

**Migration 0058 applies at boot** (the `backup_run` table and `record_backup_run`, both empty).
Nothing else changes unless you take the new pieces; with Compose, two steps make the new `backup`
service work on a database created before it:

1. **Create the backup role once.** The database's init scripts run only on an empty data
   directory, so an existing cluster runs the new one by hand, after `docker compose up -d` has
   generated `db_backup_password` (it may be run again):

   ```bash
   docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_admin_password)" psql -U postgres -d netcorenoc -f /docker-entrypoint-initdb.d/20-netcorenoc-backup.sql'
   ```

   ```bash
   docker compose up -d db-migrate
   ```

   ```bash
   docker compose restart backup
   ```

   `db-migrate` then lets the role record its runs (`NETCORENOC_DB_BACKUP_ROLE`); until the role
   exists, `db migrate` skips that grant with a line and the backup service is unhealthy. The
   restart takes the first base backup at once; without it, the first is at `NETCORENOC_BACKUP_AT`.
2. **Keep the backup volume off this host.** `netcorenoc-backup` holds the base backups, the WAL
   and the nightly dumps; copy it elsewhere, and keep `secret.key` and `secrets.key` apart from it
   ([`docs/runbook.md`](docs/runbook.md#2-back-up)).

* **The `postgres` service starts with new arguments**: `hba_file` (now
  `deploy/postgres/pg_hba.conf`, read at every start — scram only, and replication for
  `netcorenoc_backup`), `summarize_wal=on` and `max_slot_wal_keep_size=4GB`. A `pg_hba.conf` you
  edited in the data directory is no longer read: carry your lines into the new file.
* **New settings**, all with defaults: `NETCORENOC_DB_CONNECT_TIMEOUT_S` (10),
  `NETCORENOC_DB_TCP_USER_TIMEOUT_S` (30), `NETCORENOC_DB_BACKUP_ROLE`; for the backup service
  `NETCORENOC_BACKUP_AT`, `NETCORENOC_BACKUP_KEEP_DAYS`, `NETCORENOC_BACKUP_FULL_EVERY_DAYS`
  ([`docs/configure.md`](docs/configure.md)).
* **`/readyz` answers 503 while the appliance is connected to a standby.** A probe that read 200 as
  "up" now sees an appliance that can classify nothing as down — which it is.
* **The HA pair is optional**: `docker-compose.ha.yml` (Docker Compose 2.24+) moves the database to
  Patroni; how to move an existing database into it is in the
  [runbook](docs/runbook.md#4-the-ha-pair). Outside Compose, give `NETCORENOC_DATABASE_URL` every
  host and `target_session_attrs=read-write` ([`docs/configure.md`](docs/configure.md)).

## Unreleased — a routine's draft kept on the server (#539)

Nothing to do: **migration 0057 applies at boot** (the `noc_playbook_draft` table, empty).

* **A client of `POST /api/noc/playbooks/check`** keeps working: a `document` is checked as
  before; the answer now also carries `draft_id`. The body is `RoutineCheckIn` — `document`,
  `draft_id`, `playbook_id`, `patch`, `customer_id`, `tier` — and **`tier` left out now means the
  routine's** (from `playbook_id` or the draft's routine), else 1, as before.
* **`noc_check_playbook` is no longer annotated read-only or idempotent** (it keeps a draft). An
  MCP client that lets an agent call only read-only tools without asking will now ask for it.
* **A write's body takes `document` or `draft_id`, exactly one**; both, or neither, is a 422.

## Unreleased — the console gzipped and preloaded (#538)

Nothing to do. The console's JavaScript and CSS now arrive gzipped when the browser accepts it,
and `index.html` preloads its modules.

* **Behind a reverse proxy that compresses**, keep `/api` out of it: the appliance compresses no
  API answer on purpose (BREACH), and a proxy that does undoes that. A proxy leaves an answer the
  appliance already gzipped as it is.
* **A cache or CDN in front** must honour `Vary: Accept-Encoding`, which every JS and CSS answer
  now carries, so a browser that refuses gzip never gets the gzipped bytes.

## Unreleased — an agent's run kept small; `api/` in its domains (#536, #537)

Nothing to do: **migration 0056 applies at boot** (a run's `cached_tokens`, 0 for the runs before).

* **An agent the appliance runs has a budget per run** (`max_run_tokens`, tokens in and out,
  default 300 000): told to finish at 80 %, stopped at the limit and not resumed. An agent
  already hired gets the default; set it on the agent's **Run** settings ("Most tokens per run").
* **Price per 1M cached input tokens** may be set on an OpenAI-compatible agent. Left blank — and
  for every agent already hired — a token its provider served from its cache is priced as any
  input token, as before, so a budget never stops later than it did.
* **An appliance-run agent no longer sees every tool on its first turn**: writing routines, the
  organization, the NOC at large and maintenance windows are groups it loads with
  `noc_load_tools`. An MCP client (a `webhook` or `external` agent) still lists every tool, now
  with leaner schemas and one-paragraph descriptions; the tools, their names and their arguments
  are unchanged.
* **Code that imports `netcorenoc.api.routes.<module>`** imports
  `netcorenoc.api.<domain>.<module>` (#536 lists where each went); nothing served changes.

## Unreleased — the API's schema asks for an identity (#535)

**A script or code generator that downloads the OpenAPI schema without a token must send one now**,
or use the offline copy. The schema is served at `/api/openapi.json` to any signed-in person or
service token; `/openapi.json` answers `308` to it, so a client that sends its token and follows
redirects needs no other change:

```sh
curl -fsSL -H "Authorization: Bearer $NETCORENOC_TOKEN" https://<appliance>/openapi.json -o openapi.json
python -m netcorenoc openapi --output openapi.json   # no appliance, no token: the same document
```

**Migration 0055 applies at boot**: a one-line comment on every table and function, no data or
rule changed. Answers no longer carry a `server` header.

## Unreleased — routines as tools, a person's profile (#533)

Nothing to run. **Migrations 0053 and 0054 apply at boot**, both additive: a routine's run may have
no case (`noc_playbook_run.situation_id` accepts `NULL`), and an account has a sealed Brief Summary
(`app_user.summary`). Every routine stored before keeps working unchanged.

**Routines' `ping` and `trace` steps need ICMP without privilege.** With Compose nothing is to do:
the file sets `net.ipv4.ping_group_range` for the appliance's container. **Elsewhere**, the user
the appliance runs as must be in that range, or those steps answer *ICMP is not permitted here*
(the other steps are unaffected):

```sh
sysctl net.ipv4.ping_group_range                      # "1 0" means nobody
echo 'net.ipv4.ping_group_range = 0 2147483647' | sudo tee /etc/sysctl.d/60-netcorenoc-ping.conf
sudo sysctl --system
```

Behaviour you will notice: a critical case is routed to the entry agent when no Tier 2 or above
works for its customer (it waited in the queue before); a case held by Tier 1 that turns critical
stays with Tier 1 when nobody works above it (it went to the people before).

## Unreleased — PostgreSQL 18 and Python 3.14 (#532)

**With Compose this upgrade has a step of its own: PostgreSQL moves from 17 to 18, and a major
version cannot read the one before it.** The database is dumped on 17, the old cluster set aside,
and the dump restored into 18. Nothing in the schema changes, and the dump is the rollback. Measured
on the QA lab: every row and the audit chain identical after the move (`audit verify` OK).

What changed, and why: the database image the compose file used, `postgres:17.5-alpine`, carried
six critical findings — one rated **10.0** (CVE-2025-68121, in the `gosu` binary its entrypoint
drops privileges with) and OpenSSL's CVE-2026-31789. The appliance's image, on Python 3.12 and
Debian 12, carried nine. The database is now built from `deploy/postgres/Dockerfile` (the official
18.7 image, patched, **without `gosu`**, started as `postgres`, so it needs no capability), and the
appliance runs Python 3.14 on Debian 13; neither has a critical finding.

**With Compose**, from the directory of your current release, before you pull the new one:

```sh
# 1. Dump, on the PostgreSQL that wrote it (the backup command of docs/operate.md):
docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_password)" \
  exec pg_dump --format=custom --schema=netcorenoc -U netcorenoc netcorenoc' > before-pg18.dump
docker compose exec -T postgres pg_restore --list < before-pg18.dump > /dev/null && echo "dump readable"
docker compose down                         # the volumes stay

# 2. Keep the old cluster aside (optional, and the fastest rollback), then free its volume:
docker volume create netcorenoc-pgdata17
docker run --rm --user 0 --network none -v netcorenoc_netcorenoc-pgdata:/from:ro \
  -v netcorenoc-pgdata17:/to postgres:17.5-alpine cp -a /from/. /to/
docker volume rm netcorenoc_netcorenoc-pgdata

# 3. Pull, start the database alone, restore, then start everything:
git pull
docker compose up --build --detach --wait postgres
docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_password)" \
  exec pg_restore -U netcorenoc -d netcorenoc' < before-pg18.dump
docker compose up --build --detach
docker compose exec netcorenoc python -m netcorenoc audit verify
```

`netcorenoc_` is Compose's project name — the directory's name unless you set another; `docker
volume ls` shows yours. Keep the `netcorenoc-secrets` volume: the new cluster creates the two roles
with the passwords it holds. **Skip step 2's removal and nothing is lost**: PostgreSQL 18 finds the
old cluster on the volume and refuses to start, with its own explanation — it never creates an
empty database over yours. To roll back, check out the previous release and mount
`netcorenoc-pgdata17` (or restore the dump) on `postgres:17.5-alpine`.

**Elsewhere** (your own PostgreSQL): nothing to do. PostgreSQL 15 or newer is still what the
appliance needs; 18 is what it is tested with. **Python 3.12 or newer** is still enough for a
`pip install`, and CI runs 3.12 and 3.14; the image ships 3.14. Every dependency's minimum is raised
to the release it is tested with (`pyproject.toml`), so `pip install --upgrade` brings them along.

**What you will notice**: the database container runs as uid 70 with no added capability, and the
appliance's image has no `pip` (nothing ran it there; its own vendored libraries were reported).

## Unreleased — routines keep their versions; Routines on each customer (#501, #502)

Migration **0049** applies at start and is additive: each routine's current tree becomes its first
kept version. Nothing to do. **What you will notice**: a customer's page has a **Routines** tab; a
routine shows *How it improved*; an edit asks what changed and why. The NOC's Overview shows only
its set-up panels until the first case, and only the overview after it.

## Unreleased — email written and answered on the case's feed (#500)

Migration **0048** applies at start and is additive: each message keeps its Cc, Bcc, the message it
answers, its text and the editor's document, and a feed post may be an email.

**What you will notice**: Customers → Email is the mail server alone — its recipients and copies
are gone, since each email now names its own on the case's feed (*Send email*, *Reply*, *Reply
all*). **Send customer update no longer emails anyone**: post it, then email it from the feed (the
editor's *Customer update* fills it in). An agent does the same through `noc_case_email_draft` and
`noc_send_case_email`.

**What to do**: nothing. Whom a customer's updates used to go to is not carried over: the first
email on a case names them, and every reply after it is addressed for you.

## Unreleased — brokers: one appliance, many networks (#494-#498)

Migration **0047** applies at start and is additive. **Everything you have becomes the Default
broker's**: every element, situation, window, learned affinity and setting, and every trap no other
broker claims — so an appliance that adds no broker groups exactly as before (`make eval` is
byte-identical) and its old addresses (`#/graph`, `#/timeline`, `#/entities`, `#/learning`,
`#/promotion`) open the same screens.

**What you will notice**: the sidebar has a **Brokers** section; Network graph, Timeline, Entities,
Learning and the Judge live under each broker, and *Evidence* is gone. With more than one broker,
Settings → Models and Site training move into each broker's Learning. The Overview has a broker
selector (All brokers by default).

**What to do, to separate networks**: Brokers → *Add a broker* (admin). Choose how its traps
arrive — its **own UDP port** (point its devices at it; publish the port if you run Docker:
`ports: ["1163:1163/udp"]`), a **remote proxy** (`python -m netcorenoc proxy --server https://…
--token-file …` on a host in its network; the token is shown once), or its **ranges** on the
standard port. Elements already in the Default broker stay there; move one with
`POST /api/elements/{ne_id}/broker` or let its traps arrive through its broker (a new element is
created there: an element is (broker, address)).

**API**: `broker_id` narrows `/api/stats`, `/graph`, `/situations`, `/timeline`, `/entities`,
`/inventory`, `/events`, `/activity/*`, `/maintenance-windows`, `/decider`, `/judge` and `/search`;
`POST /api/decider` and `POST /api/search` take `broker_id` (default 1); situation rows, element
details and windows carry `broker_id`. New: `/api/brokers` (list, read, create, change, delete,
token), `POST /api/elements/{ne_id}/broker`, and `POST /api/brokers/ingest` (the proxy's door,
authenticated by its token only). Visibility policies accept **`broker:<id>`**. Capabilities
`brokers.read` (viewer) and `brokers.write` (admin) are new. A manual merge across brokers is a 409.

## Unreleased — routines, by customer and tier (#491-#493)

Migration **0046** applies at start and is additive. **What you will notice**: NOC → Playbooks is
**NOC → Routines** (the old address still opens it); every existing playbook becomes a tier-1
routine for every customer, so nothing stops running. **What to do**: give a routine a customer
and a tier where it should be narrower — a tier-1 agent no longer sees a routine above its tier,
and a token holding the agent grant that is not a hired agent is held to tier 1. **API**:
`PlaybookIn` takes `customer_id` and `tier`; `GET /api/noc/playbooks` takes `customer_id` and
`situation_id`; `POST /api/noc/playbooks/{id}/run` (MCP `noc_run_playbook`) is new. Also, no
action needed: a Pending situation is answered by Accept or Reject only, and *Close situation* is
gone (*Clear all active* resolves it) (#491).

## Unreleased — two-factor sign-in, required for every person (#482)

Migration **0045** applies at start and is additive. **What you will notice**: every session ends
at the upgrade, and each person's next sign-in asks them to set up an authenticator app (scan a QR
code, keep ten recovery codes, type the first code). **What to do**: have an authenticator app on a
phone before you sign in; keep the recovery codes. **API**: `POST /api/login` no longer sets a
cookie — it answers with a `challenge`, and `POST /api/login/code` with the challenge and a code
opens the session ([`docs/operate.md`](docs/operate.md#1-first-sign-in)). Scripts that signed in
with a password should use a **service token** instead. The vault's step-up requires `otp`, the
current code. Lost phone and codes: an admin resets it (People & access), or
`python -m netcorenoc admin reset-two-factor <user>`. Also in this release, no action needed:
Labelling and Corpus are one screen, **Learning** (#484; the old addresses still open it); the Judge
is in tabs (#485); `GET /api/audit` takes filters (#486); Ollama agents gain a `num_ctx` setting,
16 384 by default (#487).

## Unreleased — each customer's credentials and email (#481)

Migration **0044** applies at start and is additive. **What to do**: the device credentials you
stored before belong to no customer; open each under *NOC → Vault access → Not assigned* and choose
its customer with *Change…* (a step-up) — until then it still works for agents, but is listed
there rather than in a customer's book. To email customer updates and read the replies, fill each
customer's *Email* tab and store its SMTP and IMAP credentials under its *Access*. API: a
credential carries `customer_id`; `GET /api/noc/secrets` takes `customer_id` or `unassigned`;
`POST /api/noc/cases/{sid}/customer-update` answers `email` as a list of sentences (was `false`);
the SMTP credential kind is no longer leasable by agents; the AI providers' keys are under *Agents*.

## Unreleased — the case is opened on request (#480)

Migration **0043** drops the trigger that opened a NOC case for every situation that became open.
**Behaviour you will notice**: confirming a grouping opens the situation and **no case** — press
*Start working this* on the open situation (`POST /api/noc/cases/{sid}/open`). Existing cases are
untouched. A program that relied on `POST /api/situations/{sid}/promote` to create a case must call
the new route after it.

## Unreleased — the console's identity (#479)

Nothing to do: no migration and no setting. The console looks different (neutral greys, Inter, a new
mark). A reverse proxy that sets its own `Content-Security-Policy` must allow `font-src 'self'`, or
the console falls back to the system font. Two files are new on the served surface:
`/app/logo.js` and `/vendor/inter-5.3.0.latin.woff2`.

## Unreleased — agents that work a case with nothing typed (#478)

Nothing to do: migration **0042** (the time a case spent pending, the cycle reason `access`)
applies at start and is additive; a case pending at the upgrade starts its pause then. Behaviour you
will notice: a case back in the queue goes back to its agent, woken, and its escalation time starts
over; the restore clock reads **paused** while a case is pending and its due time moves on by the
wait; `GET /api/noc/agent` and the agent lease route leave out AI provider keys. **Compose**: the
`netcorenoc` service gains `extra_hosts: host.docker.internal:host-gateway` — a local Ollama on the
Docker host is `host.docker.internal` under *Secrets → AI providers → Ollama → Where it runs*
(NetCoreNOC does not read `OLLAMA_HOST`). On NixOS, let the Docker bridge reach port 11434 (for
example `networking.firewall.trustedInterfaces = [ "docker0" ];` or the compose network's bridge).

## Unreleased — the owner's adjustments (#477)

Nothing to do: migration **0041** (when a customer's service ended, and who ended it) applies at
start and is additive. A local Ollama stored with a key keeps it (it is now the "proxy token");
`POST /api/noc/secrets/{id}/models` answers `details` and `recommended` beside `models` for an
Ollama endpoint; `/api/organizations` and `/api/noc/customers` leave out a customer whose service
ended, and adding it again (`POST /api/organizations`, its slug) reinstates it.

## Unreleased — the operators' review round (#474-#476)

Nothing to do: migration **0040** (what each case heard of its alarms, the cycle reason `alarm`,
the pending status `pending_monitoring`) applies at start and is additive. Behaviour you will
notice: a **pending case returns to the NOC queue** when an alarm of its situation raises again or
joins; a vendor's recovery trap (a Huawei `…Up`, a Ciena `…Clear`) **clears its fault the first
time** instead of standing as an active "cleared" alarm — alarms already standing that way stay
until cleared by hand (*Clear all* on the situation). A trap whose only identifying varbind is a
scalar's number (MikroTik's temperature) is now **one alarm per device**, not one per reading:
alarms already standing per reading stay until cleared by hand. `GET /api/situations` rows carry
`root_class`, `device_label` and `root_port`; `GET /api/noc/overview` carries `reachability`.

## Unreleased — the NOC at a glance, AI providers and customers (#470-#473)

Nothing to do to upgrade the database: migrations **0038** (the `lead` grant and the `openai`
adapter) and **0039** (the customers' books) apply at start and are additive. Then:

* **The KPIs and the playbooks are a lead's**: an admin, an editor an admin names a NOC lead
  (*Secrets → People & agents*) or an agent. An editor who read them before reads them again once
  named.
* **AI provider keys**: an Anthropic key stored as an *API token* keeps working; store new keys as
  their provider's kind (*Secrets → AI providers*) so each goes only to its own API.
* **Customers are organizations**: an admin adds one in *Customers* (or `POST /api/organizations`)
  and puts its elements in it from each element's page. A scoped person sees a customer's book only
  when one of its elements is in their scope.
* **A request body may be up to 12 MiB** on `POST /api/noc/customers/{id}/docs` only (every other
  route keeps the 1 MiB ceiling). A reverse proxy in front of the appliance that caps bodies lower
  must let that path through — `client_max_body_size 13m;` for that location in nginx.

## Unreleased — the NOC's agents and the MCP server (#464-#469)

Nothing to do to upgrade the database: migrations **0036** (a case's priority and restore clock)
and **0037** (the agents, their runs, and routing on cases) apply at start; existing cases keep
their priority, and their restore clock is filled from their history. Then:

* **Claude agents need the `agents` extra** when you install from the wheel:
  `pip install "netcorenoc[agents]"` (`anthropic`). The image installs it. Webhook and external
  agents need nothing. Store the Anthropic API key in *Secrets* as an API token and switch its agent
  access on; the hiring form lists it.
* **Playbooks are an editor's now** (`playbooks.read`, `playbooks.write`), and writing one is
  further gated on being one of the NOC's agents or a person who may name the vault's custodians.
  A service token that wrote playbooks keeps writing them only if an admin named it an agent
  (*Secrets → Custodians & agents*) — or hire it as an agent instead.
* **No agent exists until an admin hires one**, so every case still waits in the NOC queue for a
  person. Hire at least one *entry* agent for queued cases to be routed.
* **An agent run elsewhere is shown its key once.** Configure its MCP client with the endpoint
  (`/api/mcp`) and the key from the environment — *All agents → Connect an agent over MCP* shows
  the configuration. A paused agent's key is refused until it is resumed.
* **A case's priority follows the Broker** while nobody set it by hand: a case may be raised after
  the upgrade when its situation is worse than it read.
* **MikroTik RouterOS commands** (`/… print`) are now accepted by the executor and playbooks, read
  only.

## Unreleased — the executor and playbooks (#462, #463)

Nothing to do to upgrade the database: migration **0035** adds the playbook tables and the SSH
host key beside each credential. Then:

* **SSH needs the `noc` extra** when you install from the wheel: `pip install "netcorenoc[noc]"`
  (`asyncssh`). The image and the Nix package install it. Without it, an SSH act answers
  "unavailable"; SNMP and reachability still work.
* **The first SSH connection to a device pins its host key.** If a device is later replaced, open
  its credential in *Secrets* and choose *Forget…* (a step-up) before the next connection; until
  then every connection to it is refused, as an impostor's would be.
* **No playbook exists until someone stores one**, so every new case still goes to the NOC queue.
  A stored playbook is active at once and acts only on credentials whose agent access is on.

## Unreleased — NOC cases (#459-#461)

Nothing to do to upgrade: migration **0034** adds the case tables and the trigger that opens one
for every situation that becomes `open`. Then:

* **Situations already open get a case**, in the NOC queue, counted from the migration — when each
  was opened was never recorded, and a guess would charge the NOC for time before it existed.
* **A situation with a case is kept** by retention, as one with a label is: its case, cycles and
  feed are the NOC's record.
* **Viewers now reach the NOC plane** (Cases and KPIs, and a case's feed), because a case is the
  customer's to read too. They see networks rather than addresses, and no names; narrow
  `cases.read` or `cases.post` in *Roles* to withhold either.

## Unreleased — the NOC plane and its credential vault (#454-#458)

Nothing to do to upgrade: migration **0033** adds the vault's four tables and runs by itself. Then:

* **A second key file** is created on the first start: `secrets.key`
  (`NETCORENOC_SECRETS_KEY_FILE`). The Docker image keeps it at
  `/var/lib/netcorenoc-vault/secrets.key` on a **new volume, `netcorenoc-vault`**, and the
  systemd unit in `/var/lib/netcorenoc-vault/` — a directory of its own, so a copy of the data
  directory does not carry both keys. **Back it up apart** from `secret.key` and from the database:
  without it every stored device credential is unreadable, and has to be stored again.
* **The NOC is empty until you use it**: no credential is stored, no editor is a custodian, no
  token is an agent, and agent access is off on every credential you store.
* **Checks reach out**: every five minutes the appliance connects to each stored credential's host
  and port to read its greeting (SSH, SMTP) or see it open. `NETCORENOC_NOC_CHECK_S=0` stops that;
  a device that logs every connection will log these.

## Unreleased — PostgreSQL replaces SQLite: import once

**The one upgrade that is not "install and start".** The appliance keeps its data in **PostgreSQL
15 or newer** (#452) and no longer reads a SQLite file. `NETCORENOC_DB` set at start stops the
appliance, and every CLI command but one, with a message naming that command. The file is copied
into PostgreSQL once:

```sh
python -m netcorenoc db import-sqlite <file>
```

It refuses rather than guesses, and changes nothing when it refuses:

* **The file must be at schema 29 or 30** — v0.30.x as released, or with the unreleased
  migration `0030`, whose `host_sample` columns then import as "not measured" — and pass
  `PRAGMA integrity_check`. A file at an older schema is refused: run v0.30.x on it once, so it
  applies its own migrations, then import.
* **The target schema must hold no history.** Import **before** the new release's first start:
  that start writes history (a bootstrap admin), and the import then refuses the schema.
* **One transaction.** Every table is copied with `COPY`, each value converted to its column's
  type; every table's row count and the whole audit hash chain are verified before the commit, so
  a failure leaves the schema as it was. The import is audited (`db.import`) and prints each
  table's count against the source's, then `OK`.
* **The file is opened read-only** and left as it was: it is your way back (see
  [Downgrading](#downgrading)).

It is the only command that runs while `NETCORENOC_DB` is set, and it reads the file named on its
command line, not the variable. Stop the old appliance cleanly first, so nothing is written to the
file while it is read.

**With Docker Compose.** The v0.30.0 file is `/home/netcorenoc/netcorenoc.db` on the
`netcorenoc-data` volume, which the new `netcorenoc` service still mounts:

```sh
docker compose stop netcorenoc                # the old release, stopped cleanly
git pull && docker compose build netcorenoc
docker compose up -d postgres                 # generates the database passwords, starts PostgreSQL
docker compose --profile import run --rm db-import   # the import, as the schema's owner
docker compose up -d                          # the appliance, on the imported data
```

`db-import` is a one-off service, never started by `up`: it runs the import as the schema's owner
(the appliance's own role owns nothing, ADR #453), with the data volume, where it creates the
secret key the appliance will use. It prints the admin accounts and active service tokens it
brought: read them before the first start. Sessions and unused reset links are not imported —
everyone signs in again.

The new compose file does not pass `NETCORENOC_DB` to the container; delete it from `.env` if it is
there.

**With systemd.** Create the role, the database and `/etc/netcorenoc/db_password` first
([`docs/install.md`](docs/install.md#the-database-on-the-same-host)), then, from the new release's
clone:

```sh
sudo systemctl stop netcorenoc
sudo /opt/netcorenoc/.venv/bin/pip install ".[snmpv3]"
sudo NETCORENOC_DATABASE_PASSWORD_FILE=/etc/netcorenoc/db_password \
  /opt/netcorenoc/.venv/bin/python -m netcorenoc db import-sqlite /var/lib/netcorenoc/netcorenoc.db
sudo cp deploy/netcorenoc.service /etc/systemd/system/     # LoadCredential= hands over the password
sudo systemctl daemon-reload && sudo systemctl start netcorenoc
```

The new unit no longer sets `NETCORENOC_DB`; a drop-in that does (`systemctl cat netcorenoc` shows
them) stops the start until it is removed.

What else changes:

* **New variables** ([`docs/configure.md`](docs/configure.md#database)): `NETCORENOC_DATABASE_URL`,
  `NETCORENOC_DATABASE_PASSWORD_FILE`, `NETCORENOC_DB_SCHEMA`, `NETCORENOC_DB_READERS`,
  `NETCORENOC_DB_STATEMENT_CACHE`, and `NETCORENOC_DATA_DIR`, the directory the spool lives in
  (`<data dir>/spool`; it was beside the database file); for the owner/runtime split (#453),
  `NETCORENOC_DATABASE_OWNER_URL`, `NETCORENOC_DATABASE_OWNER_PASSWORD_FILE` and
  `NETCORENOC_DB_RUNTIME_ROLE`; and `NETCORENOC_SECRET_KEY_FILE`.
* **A secret key** (#453) is created on the first start, `secret.key` in the data directory: it
  seals personal data and secrets in the database and keys the password hashes and the audit chain.
  **Back it up apart from the database** ([`docs/operate.md`](docs/operate.md#8-backups-upgrades-and-checks)).
  What the import copied in plain text is sealed when the import ends; password hashes are rewritten
  keyed at each person's next sign-in.
* **Compose's database roles** (#453): `netcorenoc` owns the schema and only `db-migrate` (and
  `db-import`) use it; the appliance connects as `netcorenoc_app`, which owns nothing. A third
  password file, `db_app_password`, is generated beside the other two.
* **Backups are `pg_dump` archives.** `python -m netcorenoc backup <file>` needs the PostgreSQL
  client tools (`pg_dump`, `pg_restore`); with Compose, back up through the `postgres` container
  ([`docs/operate.md`](docs/operate.md#8-backups-upgrades-and-checks)). Restore with `pg_restore`.
  A backup taken with v0.30.0 is a SQLite file: keep it until you no longer need SQLite.
* **New commands**: `db status`, `db migrate` (`make migrate`), `db import-sqlite`. Every CLI
  command now **refuses a schema that is not there** instead of creating it, except `db migrate`
  and `db import-sqlite`; run them where the appliance's variables are set.
* **One appliance per schema**: a second appliance started against the same schema stops at start.
* **A managed PostgreSQL** (Supabase, RDS, Cloud SQL, Azure, Neon) is a URL; with Compose,
  `docker-compose.supabase.yml`
  ([`docs/configure.md`](docs/configure.md#a-managed-postgresql-supabase-and-others)).
* **If you read `GET /api/config`**: `startup.db_path` is gone; `startup.database` (the URL, its
  password as `***`) and `startup.db_schema` replace it.

## Unreleased — three processes, a spool and a KPI

No grouping decision changes (`make eval` is byte-identical). Its schema change on SQLite —
migration `0030`, six `host_sample` columns — is part of PostgreSQL's baseline. What you will
notice:

* **Three processes and a spool.** Traps are received by a child process (`python -m
  netcorenoc.ingest.worker`) that writes each datagram to a **spool on disk** before anything
  else happens to it, and decoded by another (`python -m netcorenoc.ingest.decoder`); both are
  started by the appliance. The spool is `<data dir>/spool` (`NETCORENOC_DATA_DIR`,
  `NETCORENOC_SPOOL_DIR`, `NETCORENOC_SPOOL_MAX_MB`): it must be writable by the appliance and on a
  real volume. A restart resumes after the last classified trap; a full queue no longer drops a
  trap.
  **Docker: give the container two CPUs** — the shipped `docker-compose.yml` does.
  `NETCORENOC_INGEST_PROCESSES=0` keeps the single-process receiver, **without** the spool.
* **The KPI** is a target and a limit per trap, 60 s and 120 s by default
  (`NETCORENOC_KPI_TARGET_S`, `NETCORENOC_KPI_LIMIT_S`), and an admin sets both on **Settings**.
  The unreleased `NETCORENOC_CLASSIFY_DEADLINE_S` is gone: set `NETCORENOC_KPI_TARGET_S` instead.
  A trap past the limit raises a warning; one past the target only shows on the Overview.
* **`/readyz` no longer reports not-ready for a backlog** — a full queue or a late trap — only
  when the spool refuses writes: an orchestrator that pulled the appliance out of rotation for a
  backlog would lose traps in front of it.
* **The Overview's queue chart is the trap pipeline's backlog**, recorded at its peak in each 30 s
  interval; `queue_depth` in `GET /api/stats` is the backlog wherever it waits (spool, queue,
  batch). `GET /api/stats` → `classification` gains the KPI, compliance shares, delay buckets and
  the spool. `make loadtest` and `make burst` are replaced by `make storm`.
* **Raise the host's `net.core.rmem_max`** to 32 MiB if an instantaneous burst must not lose traps
  in the kernel; the appliance warns at start-up when it is lower
  ([`docs/configure.md`](docs/configure.md)).

## The two that need an action, and the six that need reading

### v0.3.0 — the shared API token is gone

One token shared by every client cannot be attributed, revoked individually, or scoped. Issue a
**service token** per client from **Administer → Service tokens**: per-identity, revocable, and
shown once. Setting `NETCORENOC_API_TOKEN` is a startup error naming this page.

### v0.6.0 — the `OPTICORR_*` prefix is removed

Deprecated in v0.4.0, warned through v0.5.0, removed here (#34, #39, #45). The mapping is the
prefix and nothing else — `OPTICORR_DB` → `NETCORENOC_DB`, and so on for `TRAP_HOST`, `TRAP_PORT`,
`HTTP_HOST`, `HTTP_PORT`, `ALLOWLIST`, `RETENTION_DAYS`, `AUDIT_RETENTION_DAYS`, `TLS_CERT`,
`TLS_KEY` and `LOG_JSON`. `OPTICORR_API_TOKEN` has no replacement; see v0.3.0 above.

```sh
env | grep OPTICORR_    # must print nothing before you start the new binary
```

### v0.8.0 — capture starts, and it costs disk

Every evaluated pair is recorded at the moment of the decision, because none of it is recoverable
afterwards: `A` and `E` decay continuously and an alarm row is overwritten on re-fire. That is why
it is on by default. Budget roughly **62 pair rows per trap**, and check what you actually have:

```sh
python -m netcorenoc dataset stats      # rows, and the window you ACTUALLY have
python -m netcorenoc dataset retention  # the tiers as they resolve right now
```

The 2 000 000-row cap almost certainly governs before the 21-day horizon does — about **nine hours
at 1 trap/s**. [`docs/configure.md`](docs/configure.md) has the three tiers and what lowering one
deletes.

**Capture is admin-only on every route.** It runs engine-side, where visibility scoping does not
exist and must not, so a dataset row carries every network element in the estate.

### v0.10.0 — the sealed holdout, and the one thing you cannot undo

The judge evaluates against a holdout that is *sealed*: it counts every query made against it, and
that count is the evidence that no one tuned against it. **Breaking a seal is irreversible.** The
migration seeds nothing and seals nothing; you have to ask.

### v0.13.0 — if you reverse-proxy the console

The console is a static ES-module tree with **no build step** — no bundler, no `package.json`, no
npm, and that is a test rather than an intention (`tests/ui/test_build_step.py`). A proxy that rewrites
paths, strips `Content-Type: text/javascript`, or serves `/app.js` from a cache keyed on the old
single-file console will break module loading. Serve the tree as-is.

### v0.15.0 — nothing, and here is the proof

Documentation only. Every file under `src/` is byte-identical to v0.14.0 by SHA-256 — 165 files,
zero differing — and `python eval/harness.py | sha256sum` is unchanged at `c2e8a0ce…`. No
migration, no route, no capability, no audit action, no console change.

What moved is `docs/`: 62 310 lines to about 5 200, organised by what a reader is trying to do.
Every deleted file is at commit `3ecf237` and [`docs/record.md`](docs/record.md) has the command.
If you have a bookmark into `docs/gates/`, `docs/scope/`, `docs/releases/` or `docs/security/`, that
page is the one to read.

### v0.15.5 — the theme control is a toggle, and it cannot go back to "system"

**Console only; no code, no schema, no API.** Three defects on screens an operator uses: the
sign-in card's password field rendered 18 px wide because the reveal button had taken the whole row
(F86), the password inputs were asking the browser to spell-check passwords (F88), and the theme
control had a dead click and a label frozen on `Theme: system.` (F87).

**The one thing that changes for you** is the third. The control cycled `dark → light → system`,
and "system" always renders as one of the other two, so one click in three did nothing visible. It
is now a straight toggle: one click, one change. **`system` is still the default** — a fresh
install, and any browser with no `ncn_theme` cookie, still follows the operating system, and the
control still draws its "auto" icon until the first click. What it can no longer do is *return* to
system once you have chosen. If you want that back, clear the `ncn_theme` cookie for the console's
origin. A control that offers three states needs a menu, and that is a design change rather than a
bug fix, so it is not in a patch release.

Nothing is stored, nothing migrates, and an existing `ncn_theme=dark` or `=light` cookie is
honoured exactly as before.

### v0.16.0 — every situation status you have ever seen is renamed

**This row was missing until v0.16.1 added it (F94), so read it even if you upgraded already.**

Migration `0014` widens `situation.status` from `open | closed | merged` to `new | open |
resolved`, and the console's tabs follow. Nothing regroups: the correlator's decisions, the
learned state, the labels and the audit chain are untouched, and no situation gains or loses a
member. What changes is the vocabulary an operator reads, and one rewrite of history:

* **`open` stays `open`**, and every situation the correlator creates from now on starts as
  **`new`** — *nobody has looked at this yet*. On an untriaged appliance that is most of them, so
  the Situations screen opens on the New tab.
* **`merged` becomes `resolved` with `resolution = merged`.** Exact: `merge_situations` is what
  wrote that status, so nothing is inferred.
* **`closed` becomes `resolved` with `resolution = unattributed`.** `closed` conflated an
  operator's close with the idle sweep and nothing recorded which, so the migration says *"this
  one cannot be attributed"* rather than guessing (DECISIONS #253). Historical rows are the only
  ones that carry it; every close from v0.16.0 onward records its own reason.

**A client that still asks `GET /api/situations?status=closed` gets a 422 naming the three values**
rather than an empty list, which is the honest answer to a filter that no longer exists. If you
script against that route, that is the one thing to change.

The release also adds five operator gestures — move, merge, split, manual clear, rename — each
behind its own capability, and **every one of them ships switched off**: no role holds them until
an admin grants them.

### v0.16.1 — one index widens, and nothing you can see moves

**No action.** Migration `0015` adds `feedback.bag_key` and replaces the two-column unique index on
`(situation_id, verdict)` with a three-column one that includes it. Existing rows are filled with a
sentinel that keeps the old bound exactly, so nothing you have already recorded changes meaning and
no situation regroups.

What it changes is what happens the *second* time an operator corrects the same situation. Before
this release the second correction recorded its event and no label, so a busy operator's repeated
work contributed one row rather than several (F89). It now records its own label when the
membership has actually changed — and a repeated post about an **unchanged** bag still records
once, which is the v0.7.1 bound that stops N identical posts driving N learning effects.

The same release repairs how the promotion judge reads those labels (F90). **No verdict this
appliance has ever returned changes**: the gate still refuses on the corpus floors, which no
number here moves.

### v0.16.2 — situations you were used to seeing closed will stay open

**Nothing to run: this release applies no migration.** What changes is what the appliance does on
its own, and it is the point of the release.

The idle sweep closed every live situation nobody had touched for an hour. It never asked whether
any of that situation's alarms were **still active** — and because a repeating trap increments an
existing alarm's `count` rather than raising a new one, a situation closed that way never came back
into a live view, no matter what the network did afterwards. **The symptom of the defect was the
absence of a symptom**, which is why an appliance that has been running for months may have been
quietly hiding live incidents from you.

After this release:

* the sweep resolves only what is **quiet** — an idle situation whose alarms have all cleared, or
  one with no members at all;
* an idle situation that still holds an active alarm **stays open**, carries a **stale** badge in
  the console, and is counted in a warning on `/api/stats` and the Overview screen;
* `resolution='idle'` narrows to the empty bag. A bag whose members all cleared still records
  `self_cleared`; nothing already recorded changes meaning.

**What you will notice on the first run.** Your open-situation count may rise, once, and stay
higher. That is not a regression and nothing is being created: those situations existed, they were
being resolved out from under you, and the number you had was the wrong one. Anything on that list
with a stale badge is an incident nobody has looked at while something is still broken — start
there.

**A situation that never resolves is never pruned**, so its membership rows are retained while an
alarm in it is on. That is the same trade: retention follows the incident, and an incident that is
still burning is not history.

Two new things an operator can do, neither of which is switched on by default:

* **`POST /api/situations/{sid}/promote`** — "I am working this", which moves a situation from
  **New** to **Open** and records *no* opinion about whether the grouping is right. It needs the
  new `situation.promote` capability (35 in total now); grant it to whoever triages.
* Confirming a grouping is unchanged and is still the only way to say the grouping is correct.

**One behaviour you may have scripted against**: `GET /api/situations` rows now carry a `stale`
boolean, and moving an alarm no longer promotes the situation it was moved **into** — only the one
it was moved out of.

### v0.15.4 — rebuild the image if you ran v0.15.3 in a container

**Packaging only; no code, no schema, no behaviour.** v0.15.3's wheel, when built the way the
Dockerfile builds one, was missing five console modules — `views/parts/{why,verdict,facts,model,
retention}.js` — so the container's first page load logged five
`RuntimeError: File at path … does not exist` and those screens were broken. Nothing was wrong
with the source or the git tree: one package-data glob was missing, and `MANIFEST.in` — which the
image build does not receive and every other build does — had been quietly making up the
difference (F85).

`docker compose up --build` is the whole upgrade.

**If you install any other way, you were not affected**, and that is measured rather than assumed:
a `pip install .` from a source checkout and a `pip install` of the sdist both carried all fifty UI
files under v0.15.3's globs, because the checkout has `MANIFEST.in` and the sdist carries the
`SOURCES.txt` it produced. The container build is the one path that has neither. Upgrading is still
worth doing — the guards that would have caught this are what v0.15.4 is — but nothing you are
running is broken.

### v0.15.3 — nothing to change, but two behaviours are new

**No configuration that started on v0.15.2 fails to start on v0.15.3.** There is no migration; the
schema is untouched. Two things behave differently and both are refusals or recoveries you want:

* **The last enabled admin cannot be removed.** A role change or a deletion that would leave the
  appliance with no admin account is refused with a 400 naming the way out. If you have automation
  that demotes accounts, it can now get a 400 it did not get before — which is the point: the
  request it was making would have locked the appliance (F79).
* **A boot with no enabled admin mints one and prints the password once**, exactly as first boot
  does, taking the name `admin` if it is free and `recovery-admin` if it is not. Before v0.15.3 a
  database in that state was unrecoverable without deleting it. If your appliance has an admin —
  and it does, or you could not read this — nothing prints and nothing changes.

The console changes visibly: seventeen drawn icons in place of Unicode glyphs, a tablet layout that
did not exist, and **the Density control is gone** (#235). If you had chosen `comfortable`, the
`ncn_density` cookie is now ignored and can be deleted; there is one density.

### v0.15.2 — nothing to change, but two things will look different

**No configuration that started on v0.15.1 fails to start on v0.15.2.** Every setting this release
learned to refuse by name was already a failure: an out-of-range port reached `bind()` and came back
as an `OverflowError` from inside asyncio *after* the log said it was listening; one TLS variable
without the other made the appliance report plain HTTP to admins while uvicorn was handed the
certificate and died on it; an unreadable database or a malformed allowlist **hung**. What changed
is the failure, not the set of things that fail:

```
NETCORENOC_HTTP_PORT=99999   before: hung, SIGKILL after 32.0s   now: exits 2 in 0.57s, naming it
```

If you supervise the process, that is the difference that reaches you. `deploy/netcorenoc.service`
sets `Restart=on-failure`, so a misconfigured appliance that used to sit in `active (running)` doing
nothing now exits and — at systemd's default start limit — stops in `failed`, which is the state you
want it in. *Measured as a process exit code and duration on this project's CI container; not
observed under systemd, which does not run as PID 1 there.*

**The console's right-hand detail panel is gone** — 320 px on every screen. No view ever wrote to
it (DECISIONS #219). Nothing you could previously read is now unreachable; the Overview gained the
queue depth, the five receiver counters and a trap rate with its window named.

One thing to check *before* you upgrade, if you ever saved an allowlist through **Administer →
Configuration**: an unparseable entry used to be accepted with `200 {"status":"saved"}` and then
stop the next boot (F75). It is now refused at save time with a `422`, and if one is already stored
the refusal at startup names the entry and the shape it wanted instead of hanging.

### v0.16.3 — the names you already set start appearing where you expected them

**Nothing to run.** Migration `0016` applies itself at startup, like every one before it, and it
touches no alarm, no situation and no learned state.

**Every device name you have ever set is carried over, keyed on the address rather than on an id.**
If you renamed a host on the Network Graph and then found the Entities screen still showing its IP,
that was a real defect and not your mistake: the name was written against one table and the screen
read another. It is one record now, and the name you set months ago appears on the Entities screen,
on the graph and on every situation row from the first boot after the upgrade — no re-entry, no
action.

**Three things you can now tell the appliance**, all from the row where the trap appears:

* what a piece of equipment is called;
* what a kind of trap means — and where you have not said, the row shows the vendor the appliance
  resolved from the OID rather than the bare OID it used to show;
* how serious a kind of trap is, from the five severities the console renders.

**Nothing you declare overwrites what the appliance learned.** Both are kept, the console marks
which one it is showing, and *Clear* puts the learned value back. None of it teaches the correlator
anything, so no grouping changes and no verdict changes.

**Two things worth knowing before you upgrade.**

* **If you drive the API yourself**, `POST /api/labels` no longer accepts `{"kind": "device"}` — it
  is `"ne"` — and answers **422** rather than 200. This is the only breaking request change in the
  release. `"class"` is unchanged, and `"severity"` is new.
* **A viewer sees less than they did, deliberately.** An address typed *inside* a name — `core-sw
  at 10.1.2.77` — is now coarsened to `10.1.2.0/24` for anyone below `editor`, exactly as the
  address field beside it always was. It was leaking; it is not any more.

## Downgrading

**A newer schema is not for an older binary.** An older release started on a database a newer one
migrated says so — *"The database is at schema N, newer than this release's M"* — and running it
there is not supported. The supported rollback is to restore the dump you took before upgrading,
which is the whole reason to take it
([`docs/operate.md`](docs/operate.md#8-backups-upgrades-and-checks) has the restore):

```sh
python -m netcorenoc backup before-upgrade.dump    # before every upgrade
```

**Back to SQLite** after the PostgreSQL import: the import left the SQLite file as it was, so the
release that wrote it starts on it again — without anything recorded since the import, which
exists only in PostgreSQL.

`v0.15.0` is the one release you can downgrade from freely, because it changed no code.

## Visibility scoping is not tenant isolation

Worth stating on the page an operator reads before an upgrade, because it is the limit people
assume away: scoping narrows what a signed-in identity **sees**. Correlation learns across the whole
estate, so a scoped principal sees a filtered view of one shared engine, not a private one. It is
not a tenancy boundary and it is not sold as one. [`docs/security.md`](docs/security.md) states
exactly what it does and does not give you.

### v0.16.4 — the console is rearranged, and nothing in your database moves

**No migration.** `0016` is still the last one. Start the new binary; every row you have is read by
the same queries, and two of them stop being read at all.

**What you will notice on the first screen.**

* **The four counters left the top bar.** `devices` and `alarm classes` are on the Overview;
  `active alarms`, `new` and `open` are cards on the **Situations** screen, where pressing one
  selects the tab it counts. `p95 latency` is in the new health control, which is in the top bar on
  every screen rather than on the Overview alone.
* **The warning strip became a bell.** The same warnings, one per line, each linking to the setting
  that resolves it where one exists. An **ingest gap** is still a banner as well, because it is the
  one message that must not wait for a panel to be opened.
* **The sidebar collapses to icons**, remembered in a cookie (`ncn_nav`) exactly as the theme is.
* **Every absolute time now reads `2026-09-06 14:32:07 -03:00`** — your browser's zone, with the
  offset from UTC in the text. Nothing about what is stored changed: the database has always held
  epoch UTC. If you have scripts that scrape times out of the console's HTML, they will need to
  read the new shape; the API is unchanged.

**Two new keys on `GET /api/stats`**, both additive: `new_situations` and `working_situations`,
which split the `open_situations` you already had. Nothing was removed from that response.

**One field left three API responses**, and nothing rendered it: `vendor` on `/api/graph`'s nodes,
on `/api/entities`, and `device_vendor` on every alarm row of `/api/situations/{sid}`. It has been
`NULL` on every row of every database since v0.1.0 — 25 elements and 0 vendors after 2 252 alarms
on the reference corpus — because no writer has ever set it (F105). The **columns are still in the
schema**; only the reads are gone, so nothing is dropped and nothing needs backfilling.

**One warning says less than it did, deliberately.** The denied-trap warning named your allowlist
verbatim, in a response any **viewer** can read while every address they are shown elsewhere is
coarsened to a `/24`. It now says how many entries the allowlist holds; the value is on Settings,
where the admin who can change it reads it (F107).

**A situation you have already judged looks different.** Confirm and Split fold behind one *Adjust
the grouping* button that names what was recorded and by whom. Nothing is removed — the same
controls are one press away, in every status the server accepts them in.

### v0.16.7 — the Overview leads with severity, and on your appliance it may read `—`

**No migration, and nothing in your database moves.** `alarm.severity` and `alarm.severity_rank`
have existed since v0.16.2; this release counts them and draws the count.

**What you will see, and why it is not a fault.** The first thing on the Overview is now *active
alarms by severity*, in six rows: critical, major, minor, low, `indeterminate`, and **not placed**.
On most appliances the last row holds everything and every other row reads `—` rather than `0`.

That is correct and deliberate. `engine/correlate/severity.py` names a severity only when a
vocabulary match **and** an ordinality check against observed alarm lifetimes agree, and the second
check needs fifty closed alarms on the element before it will commit. Measured on the ten scenarios
this repository ships: **2 119 alarms, none with a severity, one closed alarm in total.** A `0`
beside that would be the appliance claiming it had checked; a `—` is the appliance saying it has
not been able to.

**What makes the panel fill.** Either the element's traps stop and start again often enough for the
learner to confirm a severity field, or an operator declares one: *Alarm classes → a class →
severity*, which has existed since v0.16.3 and which the panel resolves ahead of the learned value.
The panel names how many of its bands came from a declaration, so the two are never confused.

**One additive API key.** `GET /api/stats` and the `/api/events` stream both gain a nested
`severity` object. Nothing that existed changed name, type or meaning. A client that does not read
it is unaffected.

### v0.16.6 — four screens are redrawn, and nothing in your database moves

**No migration.** `0016` is still the head of the schema, which the startup log prints as
`schema version 16`. Nothing is written, nothing is backfilled, and the trap path is byte-unchanged.

**What you will notice is that the Overview looks different.** It answers five questions in order —
what is happening, where, which element is worst, is the appliance keeping up, what it has learned —
and eight charts replaced eleven counter tiles and six paragraphs. The receiver's five counters did
not leave; they are one line of numbers under the host charts.

**Three things the charts will tell you that the counters could not**, worth knowing before you
read them during an incident:

* **Every chart's axis is the span its data actually covers**, not the window it asked for. Ask the
  timeline for seven days on a busy appliance and the axis may say it is showing the most recent
  minute, because the read is bounded at a thousand alarms. That is the chart telling you the truth
  about its own page rather than a bug.
* **A metric your host will not give up renders `—` and the words *not measured*, never `0`.** A
  gap in a series **breaks** the line rather than being drawn through it. Both are deliberate: a
  zero reads as *idle* and a joined line asserts a measurement nobody took.
* **The host series are held in memory and start again when the appliance restarts.** Each chart
  says so, and each says how much of its two-hour window it currently covers.

**One additive API key**: `GET /api/stats` gains `resources.bucket_s` — how much wall-clock time one
point of the CPU, memory and storage series covers (300 s). It is absent exactly where the whole
`resources` block is already absent, which is an API running without the process runner. Nothing was
removed from that response.

**The timeline's controls are now in its address.** `#/timeline?ne=3&win=21600&depth=100&chart=column`
is a link you can send to a colleague, and it restores the screen you were looking at. If you have
bookmarks to `#/timeline`, they still work and open the unconfigured screen. The element, window and
depth are applied by the server **inside your own visibility scope**, so a link from someone who can
see more of the estate than you shows you only your own part of it.

**Judge & promotion now draws the record over time** — the verdict's three states, the four named
quantities separately, and the seal's query count. It also states, on the screen, the three things
this appliance does **not** measure: a loss curve, a residual distribution and per-fold results.
Those are absences by design rather than gaps in the screen, and
[`docs/plans/releases.md`](docs/plans/releases.md) records what each would need.


### v0.19.0 — correlation groups less on large estates, and it is meant to

**Nothing to run**, and both migrations apply themselves at boot. Two things will look different.

**Groupings on an estate of many elements get smaller.** Learned *class* affinity no longer links
two alarms on different network elements when the appliance has learned no relationship between
those elements at all. Before this, an estate where every device raises the same two trap classes
could merge unrelated incidents without limit — measured at seventy independent card failures in
**one** situation of 140 alarms. Afterwards the same traffic makes seventy situations.

If you were relying on those wide groupings, what you want back is the *learned* relationship: let
the appliance see the elements co-occur, or correct the groupings it makes and let the entity
affinity build. The gate opens the moment `E` is above zero for the pair. All ten corpus scenarios
are unchanged, so small estates and single incidents behave exactly as before.

**Situations you already have keep the name they were given.** `derived_name` is computed when a
grouping's membership changes and stored, so an existing situation of eight alarms goes on reading
`Storm -> 10.0.0.1` until something changes it. New and changed groupings get the new form
immediately. Nothing recomputes the old ones, deliberately: a migration that renamed every stored
situation would rewrite rows an operator may have been reading all week, to fix a word.

**The decision comes before the analysis on a situation.** *Confirm* and *Split* used to sit below
the per-term score breakdown, so judging a grouping of a thousand alarms meant scrolling past the
member table and the breakdown to reach the buttons. The breakdown is still there, directly under
them.

**Two panels left the foot of the Overview.** *Judge and promotion* and *What capture is holding*
each rendered "Not computed yet" beside a `Compute now` button until you pressed it. The first is
answered live by the model line at the top of the same screen; the second is the Corpus screen's
subject. The seal's query count and the decision history are unchanged on **Judge & promotion**.

**The Overview leads with a line about the models.** One sentence, one bar, and everything else
behind a click — who is deciding, how far your judgements are from training a model, and the loss
curve once a fit exists. An admin gets two controls there: register the fit this appliance made,
and ask the server to hand correlation over. Neither shortens the evidence path — the judge still
re-derives every floor and may refuse, which on a corpus below the floors is the expected answer.

### v0.20.0 — the console is rearranged, and one API field is gone

**No migration.** Your database, alarms, learned state, sessions, tokens and audit chain are
untouched. What changed is the screen, and one field on one read route.

**`/api/situations/{id}` no longer sends `terms` on each link.** The three columns it was built
from — `term_t`, `term_a`, `term_e` — are unchanged and are still on every link, and the console
builds the named list from them, which it has always been able to do. This matters only if you
wrote your own client against `link.terms`: map `temporal → term_t`, `class_affinity → term_a`,
`entity_affinity → term_e`. The reason is measured — 993 KiB of a 1 843.9 KiB response on a
1 051-member situation was the same three floats written a second time, held in the browser for as
long as the card was open (F145).

**The Overview has a time range**, and it is remembered in a cookie named `ncn_range`, beside
`ncn_theme` and `ncn_nav`. It carries one of eight durations and nothing else; a value outside
that set is discarded and the default (2 h) applies.

**The situation card puts every decision in one row above the member table**, and the three
`Declare …` buttons are gone from the actions cell — the device, the class and the severity are
now edited by clicking the value itself, which carries a dotted underline to say so. Nothing was
removed: every gesture that existed still exists, in the place the thing it changes is shown.

**`Split (wrong grouping)` now reads `Grouping is wrong`.** Same route, same payload, same
evidence. If you have a runbook that names the button, it is the one beside `Confirm grouping`.

**Restructure asks for a selection first.** Tick the members, then choose `Move N elsewhere` or
`Merge another situation in`, and pick the destination from the list of situations that exist.
The two typed situation-id fields are gone; `A new situation` at the top of the move list is what
the old `Split the marked members out` did, and it posts to the same `/split` route.

### v0.21.0 — planned work, a severity your alarms already carried, and one new OS package

**Three migrations, all additive, all automatic.** Nothing is exported and nothing is reimported.
But three of the changes below are visible in data you already have, so read them before you
upgrade a production appliance rather than after.

**One thing to do if you build your own image: install `tzdata`.** Time zones are mandatory on a
maintenance window and `zoneinfo` reads the **operating system's** IANA database. The shipped
`Dockerfile` gains one `apt-get install -y --no-install-recommends tzdata` line in its final stage;
a Debian or Ubuntu host generally has the package already, an Alpine one generally does not, and a
`FROM scratch` image never will. **The appliance tells you** rather than failing quietly: a startup
self-check resolves every curated zone against the `tzdata` that image actually has and reports the
ones that do not through the same operator-warning channel that already carries eight others. No
Python dependency is added — `pyproject.toml` is unchanged.

**Your existing alarms start carrying a severity (`0019`).** Until this release the ingest path
could only place a severity it had *learned*, so `alarm.severity` was NULL on every row whose NE
had not yet been confirmed — including rows whose trap carried a standardised X.733 severity word
in the RFC 3877 column all along. In the reference lab, 29 of 30 alarms carried the word and **none
of the 30 rows had a severity placed**. From v0.21.0 the standard column is read at ingest and
wins over the learned path.

* **History is not rewritten.** `0019` adds `alarm.severity_source` and backfills it to `learned`
  for every row that already had a severity — true by construction, because the learned path was
  the only writer that had ever existed. It does **not** go back and place severities on old rows.
* **New alarms will read `critical`, `major`, `minor`, `warning` where they used to read `—`.**
  If you have an alerting rule keyed on "unplaced", it will fire less. That is the fix, not a
  regression.
* **The Overview's severity census does not change**, because v0.17.1 had already taught the
  *census* to read the standard column. What changes is the **row**, which is what a maintenance
  window's severity rule reads.

**Some of your "entities" were never entities (`0019`).** The severity varbind is usually the
most-observed varbind on an NE, so it crossed the entity-promotion floor first and was promoted to
the entity role uncontested. Where that happened, the dedup instance became a severity word: one
alarm row reading `inst='major'` with a count of eight, **eight separate faults collapsed into
one**, and inventory entries literally named `major`, `cleared` and `critical`.

* `0019` **withdraws the entity role** from any varbind whose promoted keys are *all* X.733
  vocabulary tokens. It touches the role only; no alarm, no situation and no history is edited.
* **After the upgrade, those alarms separate again** as new traps arrive — you will see the count
  on affected rows fall and the number of distinct alarms rise. In the reference lab, 30 alarms
  became 26, which is the true fingerprint count.
* **Check for the inventory entries** on the Entities screen and delete any named after a severity
  word. They are inert once the role is withdrawn; the migration leaves them because deleting rows
  an operator may have annotated is not an upgrade's job.

**Maintenance windows exist, and nothing is in one (`0020`, `0021`).** The tables are created
empty. No trap is suppressed until somebody declares a window, and a window over six hours
suppresses nothing until an editor or an admin confirms it. Your ingest path gains **one dictionary
lookup per trap**, measured at **+82 ns** on an appliance with no windows.

**Every network element gains an organization, and there is exactly one (`0020`).** The migration
seeds a single `Default organization` and assigns every existing element to it. Rename it on the
Admin screen; add more when you have more, and move elements between them with
`POST /api/entities/{ne_id}/organization` (admin).

**Devices and situations under planned work carry a marker**, on every screen and for **every
role** — a badge saying a window is in force and when it ends, never its name or its owner. A
member alarm the end-of-window sweep surfaced carries a second, different badge: *"raised during
maintenance, still active"*, which means the appliance knows the fault happened and knows nothing
else about it, because the trap itself was never collected.

> **This is not tenant isolation, and it does not become tenant isolation by being used.**
> Correlation still learns across every network element and a situation may still form across an
> organization boundary. The column answers *"whose equipment is this?"*, nothing else. The same
> warning `docs/security.md` carries about visibility scoping applies here word for word.

**New routes and capabilities.** `/api/maintenance-windows` (list, read, create, update, preview,
confirm, cancel, end, extend), `/api/organizations`, `POST /api/entities/{ne_id}/organization` and
`/api/timezones`. The capabilities are
`mw.read`, `organizations.read` and `timezones.read` at **viewer**; `mw.write` and `mw.confirm` at
**editor**; `organizations.write` at **admin**. Nothing is granted that was not granted before —
`resolve_capabilities` is still `ceiling ∩ policy`, so a deployment that has narrowed a role keeps
its narrowing. If you want the *declare* and *approve* powers held by different people, withhold
`mw.confirm` from the role that holds `mw.write`; they are two capabilities for exactly that.

**Two API responses gain a key.** `GET /api/situations` and `GET /api/entities` now carry
`maintenance`, which is `null` when nothing is in force and otherwise a window id, a status and
when it ends — never a name. A client that ignores unknown keys is unaffected; one that asserts an
exact key set will see it.

**No SNMP polling.** It was planned for this release and it is not in it — see `HANDOFF.md` §1.
Nothing polls your elements, no credential is stored and no capability promises otherwise.

### v0.21.1 — the maintenance screen is rebuilt, and one API number gets smaller

**Nothing to run. No migration.** Start the new binary.

**`GET /api/maintenance-windows` returns a smaller `total`, and the old one was wrong.** It counted
every window in the table, whatever you filtered by and whatever your visibility scope permitted —
so `?ne_id=7` on a device with one window reported `"total": 40`, and a scoped principal's total
was a count of the windows the scope had just withheld (F151). It now counts exactly what the same
call's `windows` array contains. **If you built a client that derived a page count from it, it will
now agree with the page.** No other field changed.

**The idempotency replay may answer redacted.** `POST /api/maintenance-windows` with a key that
already exists still returns `{"created": false, ...}` and the same window id. If the window covers
elements your visibility scope does not reach, the body is now the **public half** — status,
timing, target count, `"redacted": true` — instead of the full record (F152). On an appliance with
no scope policy, which is the default, nothing changes.

**Your audit log gains one action string.** `maintenance.window.read`, written only when a scope
denies somebody a window's details. Denials that would previously have been filed as
`maintenance.window.update` are now filed as the action attempted — `read`, `confirm`, `cancel`,
`end` or `extend` (F153). A dashboard counting `maintenance.window.update / denied` will see that
number fall and the others appear.

**The console.** The Maintenance screen is restyled from nothing — v0.21.0 shipped it with no CSS
rules at all (F150) — the four-card form now submits (F149), and the Overview gains a **Planned
work** card between the alarm counts and the estate. The card needs `mw.read`; a role without it
does not see it, and a deployment where the route fails renders one line rather than taking the
dashboard with it.

### v0.22.0 — the console repaired, three additive migrations, four new capabilities

- **Migrations.** `0022` adds `host_sample` (one row per 30 s host reading, pruned at seven days)
  and two alarm indexes; `0023` adds `class_rule` (the Trap catalogue); `0024` adds `notice_snooze`
  and three nullable `alarm` columns for the "outlived a window" acknowledgement, backfilling
  `surfaced_at` from `last_seen`. Schema version 21 → 24. Nothing is rewritten.
- **Capabilities** (`crosscutting/rbac/tables.py`): `notice.snooze` (viewer), `alarm.acknowledge`,
  `catalogue.write` and `catalogue.import` (editor). A governance policy that lists capabilities
  explicitly will not grant them until you add them.
- **API.** New: `GET /api/resources`, `GET /api/activity/{severity,lanes,groups}`,
  `GET /api/elements/{ne_id}`, `GET /api/notices` and the snooze routes,
  `POST /api/alarms/{aid}/outlived/ack`, and seven `/api/catalogue*` routes. `GET /api/situations`
  accepts `ne_id`. `/api/timeline` is unchanged and no longer read by the console.
- **Behaviour you may notice.** Renaming a situation no longer marks it `open`; an operator's split
  creates it `open`. While a maintenance window is running, `POST /api/maintenance-windows/{wid}`
  refuses a change to its start, zone, patch band, targets or rules (409, naming the field) and a
  changed end in the past (422); name, description, visibility and the end remain editable.
- **Severity words.** Rank 3 reads `warning` (it read `low`), and alarms nothing can grade read
  `unplaced`. A script scraping the console's text will see the new words; the API's fields are
  unchanged.
- **d3 is removed** from the image (279 706 bytes); the console loads one script.

### v0.23.0 — the console, round two: no migration, no new capability

- **No migration**; schema version stays 24. No capability is added: the four new routes are reads
  under capabilities you already grant (`timeline.read`, `entities.read`), scoped like their
  neighbours.
- **API.** New: `GET /api/activity/active` (alarms active at each point, per severity band),
  `GET /api/activity/top` (the elements with the most active alarms), `GET /api/inventory` and
  `GET /api/elements/{ne_id}/components`. `GET /api/activity/{lanes,groups}` accept
  `organization_id`, `oid` (a branch) and `sid`. `/api/activity/severity` is unchanged and no
  longer read by the console.
- **`GET /api/situations/{sid}`**: each alarm also carries `rule_severity` and
  `rule_severity_rank` (the catalogue's severity for its trap, when a rule names one), and
  `class_name` is filled from the catalogue when no label was learned. Additive.
- **Behaviour you may notice.** The Overview's chart reads *active alarms*: a burst that is still
  active no longer drops to zero after its bucket. Severity is drawn as a four-bar level instead of
  a shape. The console's files are served `Cache-Control: no-cache` with an `ETag`, so the first
  load after an upgrade fetches the new console.

### v0.24.0 — windows discard what they cover, and a built-in trap pack

- **No migration**; schema version stays 24. No capability and no route is added.
- **Maintenance windows (ADR #397).** `ledger_enabled` now defaults to **false** in
  `POST /api/maintenance-windows` and in the form: a window that does not ask for it discards what
  it suppresses, and nothing surfaces when it ends. **Windows you already saved keep their setting**
  — one saved with the old default still reports when it ends; edit it and clear *"When it ends,
  report faults it suppressed that never cleared"* if you do not want that. A window that does
  report now opens **one situation** for everything it surfaces, not one per fault.
- **Built-in trap pack (ADR #400).** Traps and varbinds from 28 network vendors and the standard
  MIBs are named without configuration, and a notification whose name falls in a published category
  gets a default severity. It is the lowest rung: your declarations, your rules and imported files,
  the severity a trap carries and a learned field all outrank it. What changes on screen: some
  alarms counted as *unplaced* before are now counted in a band, with provenance `built-in`; the
  census's `provenance` object gains a `builtin` key. To overrule a default, declare the severity or
  write a rule — as before.
- The wheel carries two new data files, `ingest/trappack.tsv.gz` and `ingest/trapobjects.tsv.gz`
  (1.1 MB together).

### v0.25.0 — people: names, photos, and access on one screen

- **Migration `0025`**: `user.display_name`, a `user_avatar` table, `api_token.purpose`. All
  additive; schema version 24 → 25. Existing accounts read exactly as before.
- **Console.** *Users*, *Service tokens* and *Governance* are one screen, **People & access**, with
  four tabs. `#/users`, `#/tokens` and `#/governance` still open the matching tab. The capability
  policy is now edited as a grid per role and per person; the JSON editor is gone for capabilities
  (the visibility scope keeps it). Existing policies are read and shown unchanged.
- **Behaviour you may notice.** An account created by an admin (`POST /api/users`) now has to set
  its own password at first sign-in. A script that creates an account and signs in with it must use
  the forced-change flow (`POST /api/login` with `new_password`), as the bootstrap admin does.
- **API.** New: `GET /api/avatars/{uid}`, `POST|DELETE /api/me/avatar`, `POST /api/me/profile`,
  `POST|DELETE /api/users/{uid}/avatar`, `POST /api/users/{uid}/profile`, `POST /api/rbac/subject`.
  `GET /api/me` adds `user_id`, `display_name`, `avatar`; `GET /api/users` adds `display_name`,
  `avatar`; `POST /api/users` and `POST /api/tokens` accept `display_name` / `purpose`;
  `GET /api/rbac` adds `minimum_role` and `subjects`. No capability is added.

### v0.26.0 — the model path, without a model; autonomy exists (switched off)

**What changes on upgrade.** Migration `0026` adds the decider setting, autonomy's settings and log,
the search record, a feature-vector column on captured pairs, a stored explanation on links, and
three columns on situations (`decider`, `severity`/`severity_by`, `model_name`). It seeds **one**
decider row, and it respects what your appliance had chosen:

* if an admin had **promoted a model**, that model keeps deciding (`site`);
* if an admin had **retuned the formula** (the active configuration is not the one the appliance
  shipped with), the formula keeps deciding (`additive`);
* otherwise the **shipped model** is chosen (`shipped`).

**This build ships no model** (#422): the one trained for it did not pass its quality bar. With
`shipped` chosen and no model packaged, the formula as configured decides — exactly as before the
upgrade — and the bell says *"This build ships no model; one is packaged only when it passes its
quality bar."* A later build that carries a passing model takes over on its own upgrade; if you
would rather it did not, choose the formula now. Autonomy and site adaptation need a model, so
both stay inert until then (a search refuses with *"no shipped model"*).

**To keep the formula when a model arrives**, choose *Additive formula* in **Settings →
Correlation** (admin; a reason is required and audited). Nothing else changes: the preview, the hardening-only floors and the history
are where the *Link scorer* screen had them, and `#/scorer` still opens them.

**Two things behave differently whatever you choose:**

* a situation whose alarms have all cleared stays live for **five minutes** before it resolves, so a
  bouncing port rejoins it instead of opening a new situation (#410);
* the learned affinities no longer learn from closed situations — only from the stream — so a
  situation closing no longer moves them (#406). The stored matrices counted closed situations as
  their clock; the first trap after the upgrade rebases them onto the hourly clock once, keeping
  every mass and its relative age.

**Autonomy is off.** Nothing acts on its own until an admin switches a grade on in
**Settings → Autonomy**. The kill switch (`POST /api/autonomy/stop`) is available to editors.

**API.** Eleven routes are new (`/api/decider`, `/api/autonomy*`, `/api/situations/{sid}/severity`,
`/api/search*`, `/api/judge`); `/api/stats` carries an `autonomy` object; `/api/situations` rows
carry `model_name` beside the two other names. With no shipped model — this build — `GET
/api/search` carries `blocked` (the reason) and `POST /api/search` answers 409 with it;
`/api/decider` and `/api/judge` mark the shipped block `absent`. No field was removed.

### v0.27.0 — the league decides from the first trap; Pending

**What changes on upgrade.** Migration `0027` adds the `pending` situation state (two columns on
`situation`: `proposed_into`, `proposal_confidence`), the record of operators' answers to proposals
(`proposal_decision`, `proposal_decision_member`), the append-only `league_decision` table, and a
`pinned` column on `decider_setting`. Schema 26 → 27; no table is rebuilt.

**Who decides.** This build packages a **league** of five pre-trained models (GAM, boosted trees,
random forest, decision tree, logistic regression), each a validated JSON document with its
scorecard. A judge ranks them offline from the first boot and re-ranks them on this site's labels
every five minutes; the best eligible one — the **champion** — groups every trap, the others score a
sample of the same pairs in shadow. There is no labelling floor to wait for (#425).

`0027` appends **one** decider row when your newest one is not `shipped`: if an admin had chosen the
**additive formula**, or **promoted a site model**, the league's judge now chooses instead. The
formula is no longer selectable as a decider; it runs only as the fail-safe when no model can be
loaded, and the bell says so. To keep one model deciding regardless of the judge, **pin** it in
**Settings → Models** (admin; a reason is required and audited); unpin to give the choice back.

**Pending** (#428). A model never changes the membership of a situation an operator has confirmed
(**Open**). Alarms it would add go into a **Pending** situation that proposes joining it, with the
model's probability. An editor accepts (a merge) or rejects (it becomes **New**, and is never
proposed into that situation again). A proposal lapses when its target is no longer open. Both
answers are labels the judge reads. Existing situations are untouched by the upgrade.

**API.** New: `POST /api/situations/{sid}/proposal` (`situation.merge`, scoped; `decision` is
`accept` or `reject`). `GET /api/situations` accepts `status=pending` and its rows carry
`proposed_into` and `proposal_confidence`. `GET /api/decider` describes the league (`mode` is
`league`; `champion`, `members`, `pinned`, `fallback`, `decisions`) and `POST /api/decider` takes
`pin`; `GET /api/judge` adds every member's charts (`models`), the site comparison (`judgement`,
`site`) and the live shadow (`shadow`). A site search no longer needs labelling floors; it is refused only when the league carries no
GAM to adapt. No route was removed.
