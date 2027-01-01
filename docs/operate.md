# Operating NetCoreNOC

From the first sign-in to closing a situation, and the NOC's cases and agents. Commands are written
for Docker Compose; on Kubernetes (the default installation) replace `docker compose exec
netcorenoc` with `kubectl -n noc exec <leader>` (`kubectl -n noc get pods -L netcorenoc-role`
names it). Elsewhere, replace the prefix and point the command at the database — with the bundled
systemd unit, whose database URL is the default:
`sudo NETCORENOC_DATABASE_PASSWORD_FILE=/etc/netcorenoc/db_password /opt/netcorenoc/.venv/bin/python -m netcorenoc …`.

## 1. First sign-in

On its first start the appliance creates the user `admin` and prints its password **once**:

```
======================================================================
  NetCoreNOC bootstrap admin created (first run)
      username: admin
      password: DpZj2epK1JRLivrFcS2b
  Sign in and change this password immediately. It is shown ONCE.
======================================================================
```

```sh
kubectl -n noc logs -l app.kubernetes.io/instance=netcorenoc,netcorenoc-role=leader | grep -A4 "bootstrap admin"   # Kubernetes
docker compose logs netcorenoc | grep -A4 "bootstrap admin"    # Compose
journalctl -u netcorenoc | grep -A4 "bootstrap admin"          # systemd
```

Open `http://<host>:8080/`, sign in, and choose a new password: **12 to 128 characters**, no other
rule. Then set up **two-factor sign-in** — required for every account (ADR #482):

1. **Scan** the QR code with an authenticator app (Google Authenticator, Authy, 1Password, Microsoft
   Authenticator…). No camera? "Can't scan? Type a key" shows the key as text.
2. **Recovery**: keep the ten codes — *Copy* or *Save*. Each works once, instead of a code, when the
   phone is lost. They are **hidden by default**, because someone behind you could read them: *Show*
   first draws dots and a warning, and only "I'm ready — show them" puts them on screen.
3. **Code**: type the six digits the app shows. Only then is the session opened.

From then on every sign-in is the password, then the code. Then create one account per person
under **People & access**:

| Role | Can |
|---|---|
| `viewer` | read everything they are allowed to see |
| `editor` | also work situations: promote, close, move, merge, split, clear, label |
| `admin` | also manage people, tokens, settings, models and the audit log |

Create a **second admin** straight away. Programs use **service tokens**, not passwords.

**Lost the phone?** Sign in with a recovery code ("Lost your phone? Use a recovery code"), then
**Your account → Security → Move to a new phone**. Lost the recovery codes too: another admin
resets your two-factor on **People & access** (you set it up again at the next sign-in). The only
admin uses the CLI: `docker compose exec netcorenoc python -m netcorenoc admin reset-two-factor admin`.

**Lost a password?** Another admin can reset it on **People & access**. If you are the only admin:

```sh
docker compose exec netcorenoc python -m netcorenoc admin reset-password admin
```

It prints a one-time password, signs that account out everywhere, and is recorded in the audit
log. If no enabled admin exists at all, restarting the appliance prints a new bootstrap password.

**Signing in through the API** takes two requests (ADR #482). The password step answers with a
challenge and sets no cookie; the code step opens the session:

```sh
curl -s -X POST http://localhost:8080/api/login -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<your password>"}'
# {"must_change_password": false, "second_factor": "verify", "challenge": "<challenge>", ...}
curl -c cookies -X POST http://localhost:8080/api/login/code -H 'Content-Type: application/json' \
  -d '{"challenge":"<challenge>","code":"<6 digits from your app>"}'
```

A first sign-in sends `new_password` with the first request — an admin with no recovery address
also sends `email`, their own (ADR #551) — and its challenge is `"enroll"`, which carries the QR
code, the key and the recovery codes. Programs should use **service tokens**, which
have no password and no second factor.

## 2. Sending traps

Point each device's **SNMPv2c or v1 trap destination** at the appliance (UDP 162, or the port in
`NETCORENOC_TRAP_PORT`). Nothing is configured on this side: devices and trap types appear as their
traps arrive. Set `NETCORENOC_ALLOWLIST` to your equipment's networks so nothing else is accepted.

**SNMPv3** needs one thing on this side: the user, under **the broker → Traps** (name, security level,
protocols, passphrases). The form prints the Cisco IOS lines and a Net-SNMP test command for it.
One user serves every device configured with it; the appliance localizes the keys to each device's
engine ID itself.

**More than one network?** Add a **broker** for each (Brokers → *Add a broker*, ADR #494), and
choose how its traps arrive:

* **its own UDP port** — point that network's devices at it (`udp/1163`, say); two networks may
  reuse the same private addresses this way. With Docker, publish the port
  (`ports: ["1163:1163/udp"]`);
* **a remote proxy**, for a network this server cannot hear directly. The broker's page gives one
  command, with the address and the token in it, to run on a host in that network
  ([only the proxy](install.md#only-the-proxy)). It keeps every trap on its own disk while its link
  is down and sends the backlog when it returns; the page draws the path and turns green;
* **its ranges** (CIDR) on the standard port, when addresses do not repeat across customers.

Everything else stays the **Default** broker's.

**Check it is receiving** — the health control in the top bar, or:

```sh
curl -b cookies http://localhost:8080/api/stats
```

| Field | Means |
|---|---|
| `devices`, `classes` rising | traps are arriving and being understood |
| `receiver.denied` > 0 | traps arrived from addresses outside the allowlist |
| `quarantined` > 0 | packets that were not valid traps; see **Quarantine** |
| `queue_depth` growing | the backlog — traps spooled and not yet classified — is growing: classification is behind the trap rate. Nothing is lost while the spool has room; the Overview's **Trap pipeline** shows how far behind, against the KPI. See [`troubleshoot.md`](troubleshoot.md) |
| `classification.over_limit` > 0 | traps were classified later than the KPI's limit (still classified, never discarded) |

Times shown are when the **appliance received** each trap, in your browser's time zone.

**Syslog and gNMI** are set on the broker's page ([`configure.md`](configure.md#whether-a-device-is-there-syslog-gnmi-and-wiring-v0340)).
Syslog is off until you turn it on. To make a line an alarm, press it in *Syslog → Newest lines*, say which
words change, and save: no pattern to write.

## 3. Sending traps without equipment

The repository's tools send real SNMP traps to the appliance, so it can be tried with no network
devices. [`simulate.md`](simulate.md) has the steps for Linux and Windows, and for the database the
appliance needs. In short, from a clone, with `NETCORENOC_DATABASE_URL` set:

```sh
NETCORENOC_TRAP_PORT=1162 .venv/bin/python -m netcorenoc.main &
make replay-list                     # every scenario
make replay SCENARIO=olt_storm       # send one
```

Run the appliance **without Docker** for this: Docker's port proxy rewrites the source address of
local traffic, so every simulated device would look like one.

## 4. How alarms repeat, clear and come back

An **alarm** is one device + trap type + instance (usually the port or object the trap names). Where a vendor has one
trap for every fault, as Cisco's `ceAlarmAsserted`, the kind of fault is part of the instance: a loss of signal and a
degraded signal on one port are two alarms, and each ends with its own clear (ADR #599).
These rules decide what a new trap does to it:

| What arrives | What happens |
|---|---|
| The same trap again, while the alarm is active | **A repeat.** The count goes up; the situation stays as it is. A device re-sending every few minutes is one alarm in one situation |
| A clear: `linkUp` for a `linkDown`, a trap whose severity says `cleared`, the clear that the vendor's MIB names for that fault, or one the appliance learned from your traffic | The alarm **clears**. Its situation is kept 5 minutes in case it bounces, then resolves as *every alarm cleared* |
| The trap again after its clear | The alarm is active again. Within those 5 minutes it rejoins the same situation |
| The trap again after **more than an hour of silence**, with no clear in between, when it is the only thing still active in its situation | **A new occurrence**: the clear was probably lost. The old situation resolves (*it went quiet*) and the trap opens a **new situation**. The window is `NETCORENOC_REARM_S` (3600 s; `0` turns this off) |
| The trap again after an operator **closed** its situation, without a clear | **A new occurrence** too: the fault is still being reported, so it opens a new situation |
| A port that goes down and up repeatedly | After its second bounce in an hour, its situation is kept while it keeps bouncing, so the bounces stay together. After about six regular bounces it is marked **flapping** and its further bounces stop creating work |
| **Nothing**, from a device that used to answer | *Device not answering* is raised after three minutes, with no trap (ADR #605), and clears when it answers. When nobody of a broker answers at once it takes six: the way there is the likelier fault. A device that never answered is left alone |
| A reboot (`coldStart`, `warmStart`), an authentication failure, a configuration change, a UPS on battery | These report an **event** and never send a clear. The alarm ends after 5 minutes without a repeat, and its situation resolves |

A fault whose device never sends a clear (a dying gasp, for example) stays active, and its
situation stays live, until an operator **clears the alarm by hand** or closes the situation.
**Close** says "we are done with this"; **clear** says "this alarm is over" — a later trap after a
close opens a new situation, a later trap after a clear is a new activation.

## 5. Working a situation

| State | Means | Moves on when |
|---|---|---|
| **New** | grouped by the appliance; nobody has looked at it | an editor works it (promote, label, move, merge, split, clear) → **Open** |
| **Pending** | the model would add these alarms to an **Open** situation, and waits for a person | **Accept** merges them; **Reject** makes it a New situation of its own |
| **Open** | the team is handling it | its alarms clear, it goes quiet, or someone closes it → **Resolved** |
| **Resolved** | over; the card says why | — |

Expand a card for the probable root cause, the member alarms and **Why these were grouped**: one row
per link, with its score and the contribution of each reason. A model never grows an **Open**
situation by itself.

**Teach it when it is wrong.** **Move** an alarm to where it belongs, **Split** out the ones that do
not belong, **Merge** two situations that are one event, or **Confirm** a grouping. Each records how
sure you said you were; below 50 % the action still happens but teaches nothing. Clearing an alarm
by hand and renaming a situation teach nothing about grouping.

## 6. Planned work

Before taking equipment down, declare a **maintenance window** (**Operations → Maintenance**): the
elements, the interval and the site's time zone. Traps from those elements are not collected while
it runs, except what its rules let through. Windows over six hours wait for an editor or admin to
confirm them. A window can report, when it closes, the faults that started inside it and never
cleared — check for that situation before calling the job done. Details:
[`console.md`](console.md#maintenance-declaring-planned-work-v0210).

## 7. Which model decides

Seven trained models compete; a judge re-ranks them every few minutes and the best one decides.
**the broker → Learning → Models** shows which one is running. An admin can **pin** a model (a reason is
required and audited) or fall back to the built-in formula. The startup log names the deciding model:

```
grouping decided by random_forest:d2cdd3cd10c7; a repeat silent over 3600s is a new occurrence
```

**Judge** shows how each model measures. **the broker → Learning → Autonomy** lets a model act without a person
(start with *naming* or *severity*); it switches itself off when it disagrees with operators too
often, and **Stop autonomy** in the top bar stops it at once.

## 8. Backups, upgrades and checks

**Compose backs the database up for you** (ADR #540): the `backup` service streams WAL as it is
written and takes a base backup and a dump each night, so a restore can stop at any moment, not
only last night. **Config → Availability** says whether the newest backup, the last
rehearsed restore, an outside monitor and the database's failover are where they should be, and
the banner says when one is not. [`runbook.md`](runbook.md) is the procedure: watching from
outside, point-in-time restore, the quarterly drill, the HA pair, upgrades and rotation. What
follows here is the dump you take yourself, and the keys no backup holds.

The PostgreSQL schema is the whole state. Back it up with `pg_dump`, which reads one consistent
snapshot while the appliance runs. With Compose it runs in the database's container — the
appliance's image carries no PostgreSQL client — with the generated password read from its file:

```sh
docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_password)" \
  exec pg_dump --format=custom --schema=netcorenoc -U netcorenoc netcorenoc' > nc-$(date +%F).dump
```

Elsewhere, with the PostgreSQL client tools (`pg_dump`, `pg_restore`) beside the CLI:

```sh
python -m netcorenoc backup nc-$(date +%F).dump    # never overwrites an existing file
```

It dumps the schema in PostgreSQL's compressed custom format, hands `pg_dump` the password in its
environment rather than on a command line `ps` can read, and reads the file back with
`pg_restore --list` before it says `ok`. A managed provider's own backups (Supabase, RDS and the
rest) are theirs to restore; a dump is the copy you hold.

**A tool of your own** must dump as the schema's **owner**, or as a role with `BYPASSRLS`. As the
appliance's own role, `pg_dump` stops with *query would be affected by row-level security policy*
(ADR #610): that is the database refusing to write a dump with rows missing. The two commands above
already ask for every customer's rows.

**Back up the secret key too — once, and apart from the dumps** (ADR #453). It seals personal data
and secrets in the database and keys every password hash: a dump restored without it has unreadable
values and no password that signs in. It never changes, so one copy, kept where the dumps are not,
is enough:

```sh
docker compose cp netcorenoc:/home/netcorenoc/secret.key ./netcorenoc-secret.key
chmod 600 ./netcorenoc-secret.key     # then move it to your secrets vault, not beside the dumps
```

Elsewhere it is `secret.key` in `NETCORENOC_DATA_DIR`, or `NETCORENOC_SECRET_KEY_FILE`. Restoring
onto a new host means restoring this file before the first start: the appliance refuses a key that
is not the one that sealed its database.

**And the secrets key, apart from both** (ADR #455). The NOC's device credentials are sealed under
it as well as under `secret.key`; without it they cannot be read, and have to be stored again. Keep
it somewhere neither the dumps nor the `secret.key` copy are:

```sh
docker compose cp netcorenoc:/var/lib/netcorenoc-vault/secrets.key ./netcorenoc-secrets.key
chmod 600 ./netcorenoc-secrets.key    # a third place: not beside the dumps, not beside secret.key
```

Elsewhere it is `NETCORENOC_SECRETS_KEY_FILE` (default `secrets.key` in the data directory; the
systemd unit's `/var/lib/netcorenoc-vault/`).

**Restore** replaces the schema: stop the appliance, drop the schema, restore the dump, start.

```sh
docker compose stop netcorenoc
docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_password)" \
  exec psql -U netcorenoc -d netcorenoc -c "DROP SCHEMA netcorenoc CASCADE"'
docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_password)" \
  exec pg_restore -U netcorenoc -d netcorenoc' < nc-2026-10-18.dump
docker compose start netcorenoc
```

Elsewhere, `pg_restore --dbname=<database URL> <file>` into a database where the schema is absent.

**Checks:**

```sh
docker compose exec netcorenoc python -m netcorenoc db status       # server, schema version, size
docker compose exec netcorenoc python -m netcorenoc audit verify    # intact, and sealed by our key?
docker compose exec netcorenoc python -m netcorenoc --help          # every maintenance command
docker compose exec netcorenoc python -m netcorenoc openapi > openapi.json  # the API's schema
```

`db status` names the server, the database, the role and the schema it reached, then the schema's
version beside this release's — `version 45 (this release: 45)` — and the schema's size on disk. A
lower first number is migrations not yet applied (start the appliance, or run `db migrate`); a
higher one is a database a newer release migrated, which the console also warns about.

**Upgrade:** take a backup, then run the installer again (from a clone: `git pull && docker compose
up -d --build`). The database is
upgraded automatically at start and cannot be downgraded — the backup is your way back. From
v0.30.0 or earlier, which kept a SQLite file, see [`MIGRATION.md`](../MIGRATION.md) first; it also
lists what each version changed.

The analysis reports for contributors (`make bias-report`, `make agreement-report`,
`make shadow-report`) are described in [`correlation.md`](correlation.md).

## 9. The NOC: customers, cases and AI agents

Switch the top bar to **NOC**. **The case comes from you** (ADR #480): in the Broker, confirm or
correct a situation's grouping and it is **Open**; when it is the one the NOC should work — of ten
situations a storm opens, the root cause — press **Start working this** on it. Its case enters the
NOC queue with its priority (from the Broker's severity) and its clocks — the take, the customer
update and the restore ([`console.md`](console.md#noc--work)). People and agents work it the same
way: take it, post to its feed (*Internal*, *Specified* or *All with access*), fill and send the
**customer update**, set it **pending** while someone outside the NOC must act (the restore clock
pauses), and resolve it.

**Each customer first** (ADR #481). Under **Customers**, add the customer (an admin) and put its
elements in it from each element's page; then fill its book: **Instructions**, **Workbook**,
**Additional docs**, **Circuits**, and

* **Access** — a credential for each of its devices: SSH, SNMP, **Telnet over TLS** (or plain
  Telnet for equipment with nothing else) or an API, then **Let agents use it** (a custodian confirms
  with their password); and its mail server — an SMTP and an IMAP credential;
* **Communications** — its email: the recipients of the customer update, the sender, which of its credentials
  sends (or the appliance's server, Config → Email) and which inbox is read for replies. And its own
  chats and tools, as plugins;
* **Routines** — its troubleshooting, and the plugins that reach what SSH and SNMP do not.

**The OTDR trace in the case, by itself** (ADR #595). For a fibre cut, a routine starts the scan on the line card,
waits for it, brings the trace and draws it on the case with the distance to the break. To set it up:

1. the element's credential under **Access**: SSH, at **Diagnostic** (a scan is a measurement, and *View only* does
   not allow one), with **Let agents use it**. If the equipment serves files elsewhere, an SFTP credential too;
2. **Routines → New routine**, the template *OTDR trace*. It is written for a Cisco NCS 1010; for
   other equipment change the three commands, or use the customer's fibre monitoring system as a plugin;
3. *When it runs*: critical, on interfaces that start with `Ots`. It then runs on every case of that kind, before
   anybody opens it, and by hand from **Run a routine**.

**The log, the configuration, a capture: the same way** (ADR #602). The template *Log and configuration* keeps both
as files of the case; change its commands and phrases, or add steps. As a document:

```json
{"name": "Evidence of a BGP fault", "start": "log",
 "match": {"severities": ["critical"]},
 "steps": {
  "log": {"do": {"ssh": {"command": "show logging last 2000"}},
          "keep": {"as": "{ip}.log", "mark": ["{interface}", "BGP"], "hide": ["customer id"]},
          "next": [{"go": "capture"}]},
  "capture": {"do": {"fetch": {"path": "/harddisk:/export/bgp.pcapng"}}, "next": [{"go": "end"}]},
  "end": {"end": "queue", "note": "The evidence is in the case."}}}
```

* ask for the last lines of a log: an answer over 12 MB keeps its first part, and the fault is at the end;
* `hide` is for what this customer's equipment writes in its own way; passwords are hidden anyway (ADR #603);
* to **read** a capture or a BGP dump on the screen, give the customer a plugin that takes a file
  ([`plugins.md`](plugins.md#files-of-a-case)).

A sent customer update is then emailed to the customer, its subject tagged with the case; the
customer's reply lands on the case's feed, and a case waiting on the customer goes back to the
queue for whichever agent at its tier has the fewest cases.

**Each customer's own tools** (ADR #579). **Add plugin**, in any of the three, connects it to Telegram, Slack,
Jira, ServiceNow, a TMF621 system, PagerDuty, an API or an MCP server. What the customer's group writes goes into
the case, a case and its ticket keep each other up to date, and an admin of that customer trusts each plugin
before it does anything ([`plugins.md`](plugins.md)).

**A customer's service level** (ADR #587) is optional, and basic on purpose: every contract measures in its
own way. In the customer's **Circuits**, *Service level*, *Turn on*, and write what its contract asks — the
availability, the time down, the mean or 95th percentile of the time to repair, the longest outage or how
many — over a month, three, six or a year, of every circuit or of those some words find (`10G DWDM`). Then:

* on a case, **Circuits down** says which circuits the fault put down: those the case reaches at one press, or
  any other by its name. Each is down from the first alarm until
  the last one cleared; *Change* corrects it, or leaves out a maintenance window or the customer's own side;
* what no alarm said is written by hand, with *Add an outage*;
* the month is one page per customer: *Print* gives the PDF, *CSV* the figures of every circuit and each
  outage, for whoever measures another way. `GET /api/noc/customers/{id}/sla?month=2027-01` is the same.

**Read it before it is sent**: it is worked out from what was recorded. A trap that never arrived, or one this
appliance dropped, makes no outage; the page says when it dropped any. Nothing sends it to the customer.
Latency, loss and traffic are not measured: no trap carries them.

AI agents are optional. The NOC's **Overview** lists what is missing, each item a link:

1. **Config → AI providers**: connect a model — any OpenAI-compatible API, a local Ollama (no key)
   or Claude. From the Compose container a local Ollama is `host.docker.internal`, port 11434;
   start Ollama with `OLLAMA_HOST=0.0.0.0` and let the bridge `netcorenoc0` through the host's
   firewall — Connect Ollama says which of the two is missing (ADR #550, docs/troubleshoot.md).
2. **Agents → Hire an agent**: a name and a model are enough. Its job comes prefilled; the first
   agent hired takes cases from the queue, and **Organization** places agents in tiers to escalate
   through.
3. **Customers → a customer → Access**: its devices' credentials, switched on for agents. Until
   then an agent says it has no access and sets the case *Pending connectivity*; it is woken the
   moment access is granted.

An agent never receives a password: it leases the credential for one device, for minutes, and the
appliance runs the read-only command for it. Who stored, read or changed a credential, and which
agent leased and used it, is in the audit log ([`security.md`](security.md#the-credential-vault-noc--each-customers-access)).
Credentials stored before they belonged to a customer are under **Vault access → Not assigned**:
open each and choose its customer with **Change…**.

## 10. Before a team relies on it

| Step | How |
|---|---|
| Only accept traps from your equipment | `NETCORENOC_ALLOWLIST=10.0.0.0/8,192.0.2.10` in `.env` |
| Serve HTTPS | `NETCORENOC_TLS_CERT` / `NETCORENOC_TLS_KEY`, or a TLS reverse proxy — [`security.md`](security.md) |
| One account per person | **People & access**: `viewer` (read), `editor` (work situations), `admin` (everything). A visibility scope narrows what someone sees, but it is **not tenant isolation** — [`security.md`](security.md) |
| A second admin | so a forgotten password never locks the team out |
| Password recovery by email | **Config → Email** and a recovery address per person |
| Accept only what you expect | **the broker → Traps**: switch off unused versions, list communities, or require SNMPv3 users |
| Programs use service tokens | **People & access → Service tokens**; the value is shown once |
| Back up the database and both key files | section 8 above |
| Cannot use port 162 | `NETCORENOC_TRAP_PORT=1162` in `.env`, then `docker compose up -d` — [`install.md`](install.md) |

