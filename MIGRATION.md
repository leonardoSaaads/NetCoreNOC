# Upgrading NetCoreNOC

**Every schema migration is forward-only, additive and automatic**, applied at startup and again by
`make migrate` (`python -m netcorenoc db migrate`; with Compose, the `db-migrate` service). Your
alarms, learned state, sessions, tokens and audit chain survive every upgrade on this page.

**Nothing new is on by default.** A release that adds a capability adds it switched off.

## What you have to do

1. **Back up first**: `python -m netcorenoc backup <file>`, or with Compose the command in
   [`docs/operate.md`](docs/operate.md#8-backups-upgrades-and-checks).
2. Read the sections below that are newer than the commit you run. A section that asks for an
   action says so in its first lines; the rest are "install and start".
3. Install and start. Migrations run by themselves.

**From v0.30.0 or earlier**, which kept everything in a SQLite file: copy it into PostgreSQL first
with `python -m netcorenoc db import-sqlite <file>`, run from commit `e55975d` — the last that has
the importer ([`docs/record.md`](docs/record.md)) — then upgrade. The notes for every release up to
v0.30.0 are in `git show e55975d:MIGRATION.md`.

## v0.35.0 — what a trap says, and one server less (#615-#623)

**No migration, and no setting changed.** What changes by itself:

* **An alarm of some vendors active during the upgrade may have to be cleared by hand, once** (ADR #620): its place was
  a time or a sequence number and is now the slot and port. The recovery that comes after looks for the new place.
* **Recoveries stop opening alarms**, and a lost RADIUS server is *major* instead of *warning*: a maintenance window or a
  notification that filters by severity may start to hear it.
* **On Kubernetes, with `dataDurability: required`, the database waits** when its primary **and** a replica are gone,
  instead of promoting the replica that is left (ADR #623). [The runbook](docs/runbook.md#the-database-fails-over) says
  how a person decides.
* **A case nobody titled is called by its probable root** in the console, in `GET /api/noc/cases`, and in what a plugin
  sends (ADR #622). What matched the addresses in that text no longer does; the number of the case never changes.

## v0.34.0 — silence, syslog, impact, rows kept apart by the database (#588-#614)

**Migrations 0067 to 0073 apply at boot.** No setting is renamed or removed. What changes by itself:

* **The appliance now sends traffic to your devices** (ADR #605). Each element is asked every minute whether it is
  there: an ICMP echo, then TCP 22, 443, 23 and 80, opened and closed with nothing sent. Until now it only listened:
  tell whoever watches your network before upgrading. It is switched off on the broker's page, or for one element.
  Behind a remote proxy it is the proxy that asks, once the proxy is of this version too; an older one goes on
  receiving traps as before.
* **A backup tool of your own must dump as the schema's owner** (ADR #610). Row-level security is on 29 tables, and
  `pg_dump` with the appliance's own role stops with an error. `netcorenoc backup` and the shipped backup job need no
  change. The second wall itself needs the two database roles that Compose, the chart and the installer set up; with
  one role the log says at start that the application's filter stands alone.
* **What a device answers has its secrets hidden before it is stored** (ADR #603). Answers already in a case are not
  rewritten: change those secrets if somebody they were not meant for could read the case. A routine that compared a
  hash or a community now compares `<hidden>`.
* **A Cisco optical alarm active during the upgrade is cleared by hand, once** (ADR #599): *loss of signal* and *signal
  degraded* on one port are two alarms from now on, and the old one had one place for both.
* **The settings moved to Config**, in the top bar. Old addresses still open them (ADR #590).

Off until somebody turns them on: syslog, the wiring by LLDP, NetBox, erasing a customer's closed cases, and the NOC
reading through a broker. The wiring and the live circuits need an SNMP access of the **broker's own** (*The broker →
Access*, ADR #612): the vault's credentials stay as they are and are not used for it. Behind a remote proxy, upgrade the
proxy too.

## v0.33.0 — plugins, tickets, whose a case is, the service level (#579-#587)

**Migrations 0064, 0065 and 0066 apply at boot** (new tables, and one column of `noc_case`). No plugin does
anything until an admin of its customer trusts it, and no customer has a service level until somebody turns it on.
What changes by itself:

* **A case is the customer's whose equipment is in it** (ADR #586), no longer the customer of the broker that heard
  it. Where one broker hears equipment of several customers, open cases move to the right queue and to the agents
  hired for that customer: see that each element has its customer, on its page. In `GET /api/noc/cases`,
  `customer` is null when two have equipment in it.
* **A customer's Email is now under Communications**, with the same settings.
* **Webhooks and the identity provider never reach a link-local or cloud metadata address** (ADR #581), whatever a
  name resolves to. One that did now fails, and says so.

## v0.32.0 — single sign-on, a managed database on Kubernetes (#570-#578)

**Migration 0063 applies at boot** (four tables and one column of `session`). Nothing else changes until an
admin switches single sign-on on ([`docs/sso.md`](docs/sso.md)): accounts, passwords and two-factor work as
before. To move people who already have an account, see
[there](docs/sso.md#people-who-already-have-an-account-here).

**With a managed database**: a URL that goes through a **transaction** pooler (Supabase's port 6543,
PgBouncer's `pool_mode = transaction`) now stops the start. It never kept one appliance per schema; use the
session pooler or a direct connection
([`docs/configure.md`](docs/configure.md#a-managed-postgresql-supabase-and-others)).

## v0.31.0 — replies by UID, Settings → Email's inbox, Ollama, the first sign-in (#549-#552)

**Migration 0061 applies at boot** (three columns of `noc_customer_mail` and an index). Then:

* **Docker Compose recreates its network once** (ADR #550): the appliance's bridge is now named
  `netcorenoc0`. `docker compose up -d` does it by itself (Compose v5); with an older Compose that
  refuses, run `docker compose down` then `docker compose up -d` — volumes, data and keys stay. A
  host firewall rule for a local Ollama names `netcorenoc0` from now on.
* **Customer mailboxes are read from where they are** (ADR #549): the first pass after the upgrade
  looks at the last seven days of each INBOX; what was already posted is recognised by its
  Message-ID and not posted again. The appliance no longer marks messages read.
* **To have replies to updates sent through Settings → Email read**: Settings → Email → *Read
  replies* (or Change → Replies), and the IMAP server of the same account (`imap.gmail.com` for
  Gmail). Nothing is read until you do.
* **Whoever manages people and has no recovery email** is reminded in the bell; add yours under
  Your account.
  New accounts give theirs at the first sign-in (ADR #551).
* `POST /api/login` with `new_password` for an admin with no recovery address needs `email` too.

## v0.31.0 — the installer, port 80 a redirect, where a trap came from (#546-#548)

**No migration.** Nothing to do to upgrade, unless a script deletes accounts; what changes under you:

* **Deleting a person takes a step-up** (ADR #548): `DELETE /api/users/{uid}` is replaced by
  `POST /api/users/{uid}/delete` with `{"stepup": {"username", "password", "otp"}}` — the
  admin's own. A script that deleted accounts with a service token can no longer: a token cannot
  step up. Delete accounts in the console, or as a person through the API.
* **The chart's internal Gateway gains a port-80 listener** that only redirects to HTTPS
  (`gateway.internal.httpRedirect: true`). If something else answers port 80 on that address, or
  your load balancer must not open it, set it to `false`. The external way in is unchanged
  (`httpRedirect: false`).
* **The Compose healthcheck follows TLS**: with `NETCORENOC_TLS_CERT` set it now asks over HTTPS.
  A TLS installation that showed *unhealthy* becomes healthy; nothing to change.
* **Trap forwarders are empty**: every trap's device is its UDP source, as before. List a relay's
  address only if it names the device in `snmpTrapAddress.0`.
* **Alarms of a trap carrying `snmpTrapAddress.0` take their instance from the rest of the trap**:
  one such alarm open at the upgrade is not cleared by the new form of its clear; clear it by hand.
* **A state varbind named in words** (`ACTIVE`/`RESOLVED` and the like) now clears on the first
  cycle; alarms such a device left active before the upgrade stay until cleared by hand.

## v0.31.0 — Kubernetes the default, key rotation, the sweep in batches (#542-#545)

**Migrations 0059 and 0060 apply at boot** (the standby's tables and the early clears, empty).
Nothing else to do to upgrade; what changes under you:

* **Kubernetes is the documented default** ([`docs/install.md`](docs/install.md)). A Compose
  installation stays as it is and keeps being supported.
* **BGP and OSPF alarms open at the upgrade keep their old instance** (a value, such as `1`, shared
  by every session). New traps name the peer or the neighbour, so those old alarms are never
  cleared by a trap: clear them by hand once the sessions are up. A `bgpEstablished` alarm opened
  by a session coming back is the same: clear it by hand.
* **Passwords move to the `scrypt-p2` scheme** at each person's next sign-in; nothing to do.
* **Key files may hold more than one key**, one a line, the key in use first. `availability
  check-key` passes when any of them is the database's. A rotation is
  [runbook §7](docs/runbook.md); on Kubernetes the keys Secret is immutable, so the rotation
  deletes it and External Secrets writes it again.
* **The retention sweep runs a batch at a time**, once a minute: after an upgrade with a backlog,
  old rows go over minutes, not in one pass.

## v0.31.0 — the pruning before Kubernetes

A release that removes rather than adds. What you may have to do:

* **Python 3.14 only.** `requires-python` is `>=3.14`; a venv on an older Python must be recreated
  (`python3.14 -m venv`). The image already ran 3.14.
* **PostgreSQL 17 or newer.** 18 is what Compose runs and CI tests; 17 is accepted for a managed
  service a release behind. An older server is refused at start with its version named.
* **One Compose file.** `docker-compose.supabase.yml`, `docker-compose.test.yml` and
  `docker-compose.ha.yml` are gone. A managed database: uncomment the lines ending in
  `# [managed-db]` in `docker-compose.yml` and start with `docker compose up -d --build --no-deps
  netcorenoc`. The test database: `docker compose --profile test up -d --wait postgres-test`
  (`make pg-test-up`). If you ran the Patroni pair, dump it and restore into the single `postgres`
  (or a managed or Kubernetes database) before upgrading.
* **Removed**: `db import-sqlite`, the Nix flake, the `snmpv3` extra (`cryptography` has been a
  core dependency since #453: SNMPv3 privacy always works), and the startup refusals of
  `NETCORENOC_DB`, `NETCORENOC_API_TOKEN` and `OPTICORR_*` — those variables are now ignored like
  any unknown one. Remove them from your environment.
* **`GET /api/config`** reports every effective setting with its origin, and the container's
  resource limits (Settings → System → Environment).

## v0.31.0 — availability: backups to a moment and a database that can fail over (#540)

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
* **A database that fails over**: give `NETCORENOC_DATABASE_URL` every host and
  `target_session_attrs=read-write`, or a managed service's writable endpoint
  ([`docs/runbook.md`](docs/runbook.md#4-a-database-that-fails-over)).

## v0.31.0 — a routine's draft kept on the server (#539)

Nothing to do: **migration 0057 applies at boot** (the `noc_playbook_draft` table, empty).

* **A client of `POST /api/noc/playbooks/check`** keeps working: a `document` is checked as
  before; the answer now also carries `draft_id`. The body is `RoutineCheckIn` — `document`,
  `draft_id`, `playbook_id`, `patch`, `customer_id`, `tier` — and **`tier` left out now means the
  routine's** (from `playbook_id` or the draft's routine), else 1, as before.
* **`noc_check_playbook` is no longer annotated read-only or idempotent** (it keeps a draft). An
  MCP client that lets an agent call only read-only tools without asking will now ask for it.
* **A write's body takes `document` or `draft_id`, exactly one**; both, or neither, is a 422.

## v0.31.0 — the console gzipped and preloaded (#538)

Nothing to do. The console's JavaScript and CSS now arrive gzipped when the browser accepts it,
and `index.html` preloads its modules.

* **Behind a reverse proxy that compresses**, keep `/api` out of it: the appliance compresses no
  API answer on purpose (BREACH), and a proxy that does undoes that. A proxy leaves an answer the
  appliance already gzipped as it is.
* **A cache or CDN in front** must honour `Vary: Accept-Encoding`, which every JS and CSS answer
  now carries, so a browser that refuses gzip never gets the gzipped bytes.

## v0.31.0 — an agent's run kept small; `api/` in its domains (#536, #537)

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

## v0.31.0 — the API's schema asks for an identity (#535)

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

## v0.31.0 — routines as tools, a person's profile (#533)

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

## v0.31.0 — PostgreSQL 18 and Python 3.14 (#532)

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

**Elsewhere** (your own PostgreSQL): 18 is what the appliance is tested with (the floor is now 17:
see the pruning section above). Every dependency's minimum is raised to the release it is tested
with (`pyproject.toml`), so `pip install --upgrade` brings them along.

**What you will notice**: the database container runs as uid 70 with no added capability, and the
appliance's image has no `pip` (nothing ran it there; its own vendored libraries were reported).

## v0.31.0 — routines keep their versions; Routines on each customer (#501, #502)

Migration **0049** applies at start and is additive: each routine's current tree becomes its first
kept version. Nothing to do. **What you will notice**: a customer's page has a **Routines** tab; a
routine shows *How it improved*; an edit asks what changed and why. The NOC's Overview shows only
its set-up panels until the first case, and only the overview after it.

## v0.31.0 — email written and answered on the case's feed (#500)

Migration **0048** applies at start and is additive: each message keeps its Cc, Bcc, the message it
answers, its text and the editor's document, and a feed post may be an email.

**What you will notice**: Customers → Email is the mail server alone — its recipients and copies
are gone, since each email now names its own on the case's feed (*Send email*, *Reply*, *Reply
all*). **Send customer update no longer emails anyone**: post it, then email it from the feed (the
editor's *Customer update* fills it in). An agent does the same through `noc_case_email_draft` and
`noc_send_case_email`.

**What to do**: nothing. Whom a customer's updates used to go to is not carried over: the first
email on a case names them, and every reply after it is addressed for you.

## v0.31.0 — brokers: one appliance, many networks (#494-#498)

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

## v0.31.0 — routines, by customer and tier (#491-#493)

Migration **0046** applies at start and is additive. **What you will notice**: NOC → Playbooks is
**NOC → Routines** (the old address still opens it); every existing playbook becomes a tier-1
routine for every customer, so nothing stops running. **What to do**: give a routine a customer
and a tier where it should be narrower — a tier-1 agent no longer sees a routine above its tier,
and a token holding the agent grant that is not a hired agent is held to tier 1. **API**:
`PlaybookIn` takes `customer_id` and `tier`; `GET /api/noc/playbooks` takes `customer_id` and
`situation_id`; `POST /api/noc/playbooks/{id}/run` (MCP `noc_run_playbook`) is new. Also, no
action needed: a Pending situation is answered by Accept or Reject only, and *Close situation* is
gone (*Clear all active* resolves it) (#491).

## v0.31.0 — two-factor sign-in, required for every person (#482)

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

## v0.31.0 — each customer's credentials and email (#481)

Migration **0044** applies at start and is additive. **What to do**: the device credentials you
stored before belong to no customer; open each under *NOC → Vault access → Not assigned* and choose
its customer with *Change…* (a step-up) — until then it still works for agents, but is listed
there rather than in a customer's book. To email customer updates and read the replies, fill each
customer's *Email* tab and store its SMTP and IMAP credentials under its *Access*. API: a
credential carries `customer_id`; `GET /api/noc/secrets` takes `customer_id` or `unassigned`;
`POST /api/noc/cases/{sid}/customer-update` answers `email` as a list of sentences (was `false`);
the SMTP credential kind is no longer leasable by agents; the AI providers' keys are under *Agents*.

## v0.31.0 — the case is opened on request (#480)

Migration **0043** drops the trigger that opened a NOC case for every situation that became open.
**Behaviour you will notice**: confirming a grouping opens the situation and **no case** — press
*Start working this* on the open situation (`POST /api/noc/cases/{sid}/open`). Existing cases are
untouched. A program that relied on `POST /api/situations/{sid}/promote` to create a case must call
the new route after it.

## v0.31.0 — the console's identity (#479)

Nothing to do: no migration and no setting. The console looks different (neutral greys, Inter, a new
mark). A reverse proxy that sets its own `Content-Security-Policy` must allow `font-src 'self'`, or
the console falls back to the system font. Two files are new on the served surface:
`/app/logo.js` and `/vendor/inter-5.3.0.latin.woff2`.

## v0.31.0 — agents that work a case with nothing typed (#478)

Nothing to do: migration **0042** (the time a case spent pending, the cycle reason `access`)
applies at start and is additive; a case pending at the upgrade starts its pause then. Behaviour you
will notice: a case back in the queue goes back to its agent, woken, and its escalation time starts
over; the restore clock reads **paused** while a case is pending and its due time moves on by the
wait; `GET /api/noc/agent` and the agent lease route leave out AI provider keys. **Compose**: the
`netcorenoc` service gains `extra_hosts: host.docker.internal:host-gateway` — a local Ollama on the
Docker host is `host.docker.internal` under *Secrets → AI providers → Ollama → Where it runs*
(NetCoreNOC does not read `OLLAMA_HOST`). On NixOS, let the Docker bridge reach port 11434 (for
example `networking.firewall.trustedInterfaces = [ "docker0" ];` or the compose network's bridge).

## v0.31.0 — the owner's adjustments (#477)

Nothing to do: migration **0041** (when a customer's service ended, and who ended it) applies at
start and is additive. A local Ollama stored with a key keeps it (it is now the "proxy token");
`POST /api/noc/secrets/{id}/models` answers `details` and `recommended` beside `models` for an
Ollama endpoint; `/api/organizations` and `/api/noc/customers` leave out a customer whose service
ended, and adding it again (`POST /api/organizations`, its slug) reinstates it.

## v0.31.0 — the operators' review round (#474-#476)

Nothing to do: migration **0040** (what each case heard of its alarms, the cycle reason `alarm`,
the pending status `pending_monitoring`) applies at start and is additive. Behaviour you will
notice: a **pending case returns to the NOC queue** when an alarm of its situation raises again or
joins; a vendor's recovery trap (a Huawei `…Up`, a Ciena `…Clear`) **clears its fault the first
time** instead of standing as an active "cleared" alarm — alarms already standing that way stay
until cleared by hand (*Clear all* on the situation). A trap whose only identifying varbind is a
scalar's number (MikroTik's temperature) is now **one alarm per device**, not one per reading:
alarms already standing per reading stay until cleared by hand. `GET /api/situations` rows carry
`root_class`, `device_label` and `root_port`; `GET /api/noc/overview` carries `reachability`.

## v0.31.0 — the NOC at a glance, AI providers and customers (#470-#473)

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

## v0.31.0 — the NOC's agents and the MCP server (#464-#469)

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

## v0.31.0 — the executor and playbooks (#462, #463)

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

## v0.31.0 — NOC cases (#459-#461)

Nothing to do to upgrade: migration **0034** adds the case tables and the trigger that opens one
for every situation that becomes `open`. Then:

* **Situations already open get a case**, in the NOC queue, counted from the migration — when each
  was opened was never recorded, and a guess would charge the NOC for time before it existed.
* **A situation with a case is kept** by retention, as one with a label is: its case, cycles and
  feed are the NOC's record.
* **Viewers now reach the NOC plane** (Cases and KPIs, and a case's feed), because a case is the
  customer's to read too. They see networks rather than addresses, and no names; narrow
  `cases.read` or `cases.post` in *Roles* to withhold either.

## v0.31.0 — the NOC plane and its credential vault (#454-#458)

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

## v0.31.0 — three processes, a spool and a KPI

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

## Downgrading

**A newer schema is not for an older binary.** An older release started on a database a newer one
migrated says so — *"The database is at schema N, newer than this release's M"* — and running it
there is not supported. The supported rollback is to restore the dump you took before upgrading,
which is the whole reason to take it
([`docs/operate.md`](docs/operate.md#8-backups-upgrades-and-checks) has the restore):

```sh
python -m netcorenoc backup before-upgrade.dump    # before every upgrade
```

## Visibility scoping is not tenant isolation

Worth stating on the page an operator reads before an upgrade, because it is the limit people
assume away: scoping narrows what a signed-in identity **sees**. Correlation learns across the whole
estate, so a scoped principal sees a filtered view of one shared engine, not a private one. It is
not a tenancy boundary and it is not sold as one. [`docs/security.md`](docs/security.md) states
exactly what it does and does not give you.
