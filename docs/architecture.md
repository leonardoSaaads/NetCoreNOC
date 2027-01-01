# Architecture

How the appliance is built, where code goes, and the rules between the parts. What is not built yet
is in [`plans/`](plans/); why each thing is the way it is, in [`docs/adr/`](adr/README.md).

## One runtime identity

One Python 3.14 asyncio process, plus two for the wire: traps are received by a process of their
own (`ingest/pipeline/worker.py`, #449) that appends each datagram **raw** to a spool on disk, and decoded
behind it by another (`ingest/pipeline/decoder.py`, #450) as the engine is ready; every event crosses back as
data the main process validates. The engine commits the spool's cursor with each batch, so a restart
resumes after the last classified trap. One PostgreSQL schema with one writer
([Storage](#storage-one-writer-a-reader-pool-452)). One static console the browser loads directly,
with no build step.

Six runtime dependencies: `pysnmp`, `asyncpg`, `fastapi`, `uvicorn`, `pydantic` and `cryptography`
(sealing at rest, #453, and SNMPv3 privacy, #444). Optional extras: `noc` (`asyncssh`, the
executor) and `agents` (the AI providers' SDKs).

```
UDP 162 ─▶ ingest/worker ─▶ spool/ (disk, raw) ─▶ engine/operate/intake ⇄ ingest/decoder
           (own process)                         │                       (own process)
                                                 ▼
                       bounded queue ─▶ engine/operate/engine ─▶ store/ ─▶ PostgreSQL + spool cursor
                                                     │                     (the writer)
                                                     ├─ engine/correlate/  correlate, learn, scoring
                                                     ├─ engine/correlate/  rootcause, severity, profiler
                                                     └─ engine/dataset/    capture (the feedback dataset)

browser ─────▶ api/ (perimeter ─▶ RBAC ─▶ handler) ─▶ store/ ─▶ PostgreSQL (writer, or a reader)
proxy ───────▶ api/brokers/broker_ingest (HTTPS batches) ─▶ spool/ (the same path as UDP)
```

## Deployment shapes

| Shape | For | What runs |
|---|---|---|
| `docker-compose.yml` | one host, 99 % | the appliance, PostgreSQL 18, the backup service (WAL streamed, PITR), generated passwords; options commented in place ([`install.md`](install.md)) |
| pip + `deploy/netcorenoc.service` | one host, your own PostgreSQL | the appliance under systemd, hardened |
| Kubernetes ([`deploy/helm/netcorenoc`](../deploy/helm/netcorenoc/README.md)) | several nodes, 99.9 % | a StatefulSet of a leader and a standby, PostgreSQL on three nodes with CloudNativePG, backups to object storage ([`install.md`](install.md)) |

In every shape the process reads its configuration from the environment at startup
(`crosscutting/process/settings.py`); what an admin may change while it runs — the allowlist, retention,
the classification KPI — lives in the database (`crosscutting/process/runtime.py`). Config → General shows
both, where each value came from, and the container's CPU and memory limits.

## The five layers, and the one rule

Four layers are a stack; the fifth is available to all of them. A layer is a directory, so a
module's layer is where it was saved (#207).

| Layer | Directory | Owns |
|---|---|---|
| **http** | `api/` — `app`, `core/` (perimeter, context, declaration), `models/`, and eleven domains | HTTP semantics, the security boundary, request and response shape. **No domain rule** |
| **engine** | `engine/` — ten subpackages, below | The domain: what a situation is, what links two alarms, what an entity is, what the root cause is, what a device credential is and what an agent may hold |
| **data** | `store/` — ten domains, below — with `migrations/` beside it | One PostgreSQL writer connection under one asyncio lock, and a pool of readers. **SQL lives here and nowhere else** |
| **ingest** | `ingest/` — `wire/`, `vocabulary/`, `pipeline/` | The wire: parse, allowlist, the SNMP policy and SNMPv3 security, quarantine, the trap vocabulary, the spool, and the processes they run in |
| **cross-cutting** | `crosscutting/` — `identity/`, `rbac/`, `shaping/`, `auditing/`, `mailing/`, `sealing/`, `process/`, `net/`, `sso/` | Identity, single sign-on and provisioning, authorization, visibility, attribution, outgoing email, configuration, logging, sealing at rest, step-up re-authentication, two-factor sign-in, the audit log |

The package **root** holds four modules and no others: `__init__.py`, and the entry surface
`__main__.py`, `main.py` and `runner.py`. `python -m netcorenoc.main` is a public interface (the
`Dockerfile`, the systemd unit and `docker-compose.yml` run it), and
`test_layers.py::test_the_package_root_is_closed` keeps a fifth module out.

> **A layer may import downward, and may import cross-cutting. Never upward.**

Downward means toward the wire: `http` → `engine` → `data` → `ingest`. Cross-cutting is importable
from anywhere and imports only cross-cutting. `tests/repo/test_layers.py` parses every module's
imports and enforces it; its exemption list is empty. Type-only imports (`if TYPE_CHECKING:`) are
excluded — no runtime edge, no cycle.

### The ten domains inside `engine/`

Six form a **strict order with no cycles** (#208); `mw/`, `watch/` and `noc/` stand beside them and import none of
them, nor one another (#454, #605), and `plugins/` imports `noc/` alone (#579).

| Domain | Holds | Imports |
|---|---|---|
| `correlate/` | the correlation decision and its vocabulary — `correlate`, `learn`, `scoring`, `scorer_contract`, `rootcause`, `severity`, the varbind profiler, `preview` | no other domain |
| `dataset/` | the feedback dataset — `capture`, `labels`, `census`, `incidents`, `seal`, `retention_policy` | `correlate` |
| `model/` | the league (`league`, `league_judge`, `trees`, `linear`, `gam`, their trainers), site adaptation, the tree family (`cart`, `tree`, `forest`, `boosting`, `challenger`, `training`, `model_version`) | `correlate`, `dataset` |
| `evaluation/` | shadow mode, the league's live shadow, the estimator, the judge, the folds, the promotion gate | `correlate`, `dataset`, `model` |
| `report/` | the deterministic CLI reports | the four above; **nothing imports it but the CLI** |
| `operate/` | the running appliance — `engine`, `maintenance`, `lanes`, `league_loop`, `proposals`, `intake`, `deadline`, `pipeline`, `availability` | the four above; nothing imports it but the entry points |
| `mw/` | maintenance windows: the rules, the compiled index, the ledger | **no other domain** |
| `watch/` | what a broker finds out by asking — who answers, the wiring, the ports of circuits — with its own access to its devices | **no other domain** |
| `noc/` | the NOC plane — credentials, probes, leases, cases, the executor, playbooks, agents, routines, mail | **no other domain**: the broker does not know it exists, and it cannot reach the trap path |
| `plugins/` | a customer's plugins — the document and its checks, trust, its requests, MCP servers, what is heard, the outbox | `noc` |

### The domains inside `api/` (#536)

| Package | Holds |
|---|---|
| `core/` | the context, route declaration, perimeter, rate limit, body ceiling, step-up gate. **Imports no domain** |
| `models/` | every pydantic request model, one module per domain; imports nothing else in `api/` |
| `web/` | the console's files, health probes, the API schema, the proxy's downloads |
| `access/` | sign-in and its second step, recovery, accounts, profiles, tokens, roles and scope, audit, `/api/config` |
| `settings/` | the SNMP receiver, outgoing email, a Microsoft mailbox, availability, `/api/metrics` |
| `situations/` | the broker's situations and alarms, the gestures, proposals, the live stream |
| `learning/` | the scorer, models, decider and autonomy, promotion, the league |
| `network/` | inventory, hosts, elements, activity, the trap catalogue, maintenance windows |
| `brokers/` | the brokers and a remote proxy's door |
| `noc/` | the vault and its custody, access grants, providers, overview, the executor |
| `cases/` | the case, its feed and email, its agents, routines, playbooks, mentions, the bell |
| `customers/` | the customers' books, their mailboxes and their plugins |
| `agents/` | hiring and settings, the in-process runtime and adapters, `agent_context`, the tool catalogue, MCP |

`app.py` registers every route module in a fixed order (FastAPI matches in registration order).
`tests/api/` mirrors the same folders.

### The domains inside `store/`, `ingest/` and `crosscutting/` (#559)

| `store/` | Holds |
|---|---|
| `core/` | the connection and its pool, the SQL dialect's rewrite, the schema's life (`lifecycle`: migrations), failover, standby, sealing, the row types every other domain returns. **Imports no other store domain** |
| `situations/` | alarms, situations, their events and links, occurrences, proposals, state clears |
| `learning/` | labels, the dataset, the league, the decider, promotion, shadow records |
| `network/` | brokers, entities, devices, inventory, organizations, the catalogue, activity |
| `maintenance/` | maintenance windows: the windows, their compiled form, the ledger |
| `access/` | accounts, sessions, second factors, recovery, governance, the audit log |
| `noc/` | the NOC plane: cases, customers, agents, the vault, routing, mail, playbooks |
| `plugins/` | each customer's plugins, and the outbox of what they are told |
| `upkeep/` | retention, availability records, host samples, ingest gaps |
| `cli/` | what `netcorenoc` runs against a database from a shell |

| `ingest/` | Holds |
|---|---|
| `wire/` | the UDP listener, BER, the SNMP policy and SNMPv3 security, forwarders, the event a trap becomes |
| `vocabulary/` | OID names and the built-in trap pack |
| `pipeline/` | the receiving process, the spool on disk, the decoding process. `rawrecord` and `spool` ship inside the broker proxy, so they and the packages above them import nothing |

| `crosscutting/` | Holds |
|---|---|
| `identity/` | passwords and sessions, TOTP and the second step, step-up, avatars |
| `rbac/`, `shaping/` | what a role may do; what a person may see |
| `auditing/` | the audit log's vocabulary, its seal, its sections |
| `mailing/` | outgoing and incoming email, and its authentication |
| `sealing/` | encryption at rest and the vault's keys |
| `process/` | settings, runtime configuration, logging, posture, the supervisor, the cluster's API |
| `net/` | the client plugins, webhooks and single sign-on share (#581) |
| `sso/` | the identity provider: OpenID Connect, what its groups give, SCIM's shapes |

### The console inside `ui/app/` (#559)

`app.js` boots; everything else is in one of these. A screen's folder holds the screen and every
part only it uses, so what a screen is made of is what is beside it.

| Folder | Holds |
|---|---|
| `core/` | the DOM binding, the API client, session, router and registry, formats, what more than one screen reads |
| `shell/` | the frame: sidebar, headings, notices, the health light |
| `signin/` | everything before the shell: sign-in, two factors, passwords, recovery, the step-up prompt |
| `widgets/`, `charts/` | controls and drawings shared between screens |
| `views/<plane>/<screen>/` | `broker/` (overview, situations, network, maintenance, brokers, learning), `noc/` (overview, cases, customers, agents, routines, secrets), `admin/` (people, settings, account, audit) |

## Where code goes

> **A module owns one noun or one decision. Over ~250 lines is a smell; over 400 it is debt.**

* **One noun** is a thing the domain talks about — an alarm class, a situation. **One decision** is a
  question answered exactly once: *is this principal authorized?*, *do these two alarms belong
  together?* A second implementation of an existing decision is a defect wherever it lives.
* **400 is enforced** by `tests/repo/test_architecture.py`, with a shrink-only debt list and a
  separate cohesion exemption for a module an invariant forbids splitting (`engine.py`, permanently).
* Two levels of package nesting, never three: the **layer**, then the **domain**. No frameworks, no
  plugin systems, no dynamic loading.

## Four invariants that outrank tidiness

* **Ingestion is sacred.** `receiver.datagram_received` gains no lock, no I/O and no `await`, ever.
  `engine.py` holds the batch lock and every decision that reasons about it, in one file, so the
  path can be audited without following imports.
* **One `Store`, one writer connection, one `store.lock`.** The lock is taken by *callers*, never
  inside a `Store` method, unless the method is a read in `store.reading()`.
  `tests/store/test_store_concurrency.py` is the control.
* **No new runtime dependency without a decision.** New tooling goes in the `dev` extra.
* **A new route declares itself or the process does not start**
  ([`security.md`](security.md#a-new-route-declares-itself-or-the-process-does-not-start)).

## Storage: one writer, a reader pool (#452)

`store/` speaks SQL to **PostgreSQL 18** (17 is accepted, for a managed service a release behind)
through `asyncpg` (`store/core/db.py`), in one schema (`NETCORENOC_DB_SCHEMA`).

* **One writer.** One connection carries every write and `store.lock` serialises them, because the
  engine's memory and the audit chain assume one writer. Transactions are implicit: the first write
  after a commit opens one. Statements use `?` and `:name` placeholders; `store/core/sql.py` rewrites
  each distinct statement once.
* **A pool of readers** (`NETCORENOC_DB_READERS`, default 4). A console read runs in
  `store.reading()`: one `REPEATABLE READ READ ONLY` snapshot, without the lock.
* **Savepoints for what may degrade.** The capture paths that must not fail a batch — the feedback
  dataset, an annotation, the shadow's opinions — write inside `store.savepoint()`.
* **Durability is the spool's.** The batch commits with `synchronous_commit = off`; its traps stay
  in the spool until `store.checkpoint()` — a synchronous commit — says they are durable (#450).
* **A lost connection** is replaced, the instance lock taken again, and the batch retried. Given
  several hosts in its URL, the appliance follows the primary (`store/core/failover.py`, #540).
* **One appliance per schema.** `open()` takes a session advisory lock on the schema and refuses to
  start without it. Migrations are plain SQL, each in its own transaction under a second advisory
  lock, recorded with its checksum in `schema_migrations`.
* **Two roles** (#453): the schema owner migrates; the appliance runs as a role that owns nothing
  and may not alter, truncate or delete an audit row.
* **The database keeps customers apart too** (#610). Each statement says for whom it runs
  (`store/core/rows.py`, a `ContextVar`): everybody in the engine's loops, nobody at the start of a
  request, the reader's customers once `perimeter.scope_for` knows them. What must be written
  whoever asked, the audit log's row, is under `rows.appliance()`.
* **Every list is ordered.** A query that returns or `LIMIT`s a list has a complete `ORDER BY`.

The schema starts at `migrations/0031_postgresql.sql`; its header states each choice of type,
collation, fillfactor and trigger.

## Explainability is contractual

Every scoring decision decomposes into per-feature contributions that sum to the score exactly, for
every model family: a tree's contributions are exact Shapley values, and **a model too large to
tabulate is refused rather than approximated**. [`correlation.md`](correlation.md#the-model-kinds)
is the reader's version.

## Two loops: one groups, one judges (#423–#428)

| | fast loop | slow loop |
|---|---|---|
| where | `operate/engine.py`, inside the batch | `operate/league_loop.py`, from `maintenance` (about every 5 minutes), in a thread |
| what | the **champion** scores every pair and places every alarm; a sample is re-scored by every **challenger** in shadow | the **judge** re-ranks every member on this site's labels and writes an append-only `league_decision` |
| bound | no lock, no I/O per trap | the champion changes only when a challenger's paired advantage is significant, or an admin pins one |

**The league** is seven model families over one feature vector — GAM, boosted trees, XGBoost, random
forest, decision tree, logistic regression and k-nearest neighbours — each a JSON document validated
on load, never code. The additive formula is a fail-safe for when no member loads.

**Pending**: a model never grows a situation an operator has confirmed (`open`); alarms it would add
become a `pending` situation that proposes joining it.

## Brokers: one appliance, many networks (#494–#498)

A **broker** is one monitored network, owned by one customer, with its own **lane** in the engine
(`engine/operate/lanes.py`): correlator, learned affinities, decider, shadow, judge. No situation
spans two brokers. A trap reaches its lane by the socket it arrived on (the standard port, a
broker's own port, or a remote proxy's batch) and an immutable routing snapshot rebuilt at the reload
point. An element is **(broker, address)**.

**What sends no trap** enters by the same door. `engine/watch/` asks each element whether it is there
(`ingest/wire/echo.py`; behind a remote proxy, the proxy asks) and puts a silence on the queue as an alarm
(#605). Syslog is chosen at the socket (`sysgate.py`), read by whole sentences (`syslogpack.py`) and becomes an
alarm or a line kept beside its device (#606). gNMI is a collector's work, which sends traps (#607).

**What a broker signs in with is its own** (`broker_access`, #612): SNMP and gNMI, to read. `engine/watch/reader.py` is
the one way to read a device: here in threads, or by the broker's proxy, which is handed the jobs and their access in
the answer to its call and keeps both in memory. The NOC reads through it when both sides agreed (#613), by a function
it is given (`stepact.Lend`): neither domain imports the other.

**What is wired to what** (`element_link`, #608) comes from the devices by LLDP (`engine/watch/wiring.py`), from a
customer's inventory (`engine/plugins/inventory.py`) or by hand. `engine/noc/impact.py` reads it with the
circuits' own paths to say whom a case reaches (#609). It informs: neither correlation nor priority reads it.
`engine/watch/ports.py` reads the ports those paths name every minute, and `engine/noc/circuitstate.py` says how each
circuit is (#614). A port found down goes on the queue as the `linkDown` that did not come. Between two readings it
glances at the elements that have just spoken, to show and not to raise; `engine/operate/oneport.py` makes one alarm of
what a trap, a line and a reading say of one port (#615).

## The NOC plane (#454–#539)

A situation an operator starts working becomes a **case** in the NOC queue: its feed, its clocks,
its customer's email, its tier. **Agents** (Claude, any OpenAI-compatible API, a local Ollama, or a
webhook) work cases in tiers through the **MCP server** (`POST /api/mcp`), every tool a route called
with the agent's own key. They act on devices only through **leases**: the vault seals each
credential twice, under two keys, and the executor opens the seal inside the appliance for one
read-only act (SSH, SNMP GET, reachability) and returns the answer marked untrusted. **Routines**
are trees of such steps; a matching routine runs before an agent is woken. What one brings is evidence on the
case: numbers with their limits (`readings`, `noc_case_reading`) and files of any kind (`casefiles`,
`noc_case_file`), each under the post it came with. A kind of file is a line of a table (`filetypes`), never a
module; its secrets are taken out where it enters (`hiding`), and what reads a binary one is a plugin that is given
the file. None of it runs on the ingest path or holds `store.lock` across network I/O.

**Plugins** (`engine/plugins/`, #579–#585) connect one customer to its own tools. A plugin is a document
(`yamldoc`, `manifest`) that declares fields, actions and rules; nothing in it is code. `trust` names
exactly what an admin of the customer said yes to, and `live` opens a plugin only while it is that. A
trigger writes each change of a case (`noc_case_change`) in the transaction that made it; the leader's loop
turns changes into rows (`fanout`, `plugin_delivery`), runs their rules (`outbox`), one worker for each
plugin, and reads what was written outside (`listen`) and the tickets its cases have there (`tickets`,
`plugin_ticket`), signing in for a token where the other side wants one (`signin`). A routine's step and the
agents' `noc_use_plugin` go through `use`: an HTTP request (`call`) or a tool of an MCP server (`mcpcall`)
that runs in the customer's own container.

Not built: write commands on a device, and scoring a routine by whether its resolutions held.

## Determinism where it is load-bearing

`make eval` replays a labelled corpus offline and fails on any regression in the gated metrics; the
hash of its output moves only when grouping changes on purpose, and each move is logged
([`eval/README.md`](../eval/README.md)). `eval/corpus/` is never edited to tidy it.

## The principles

1. **Zero-config.** The product offers options and never says *"you can't"* — it says *"you can, and
   here is the risk."*
2. **Explainability is contractual.**
3. **Determinism and reproducibility.**
4. **Ingestion is sacred.**
5. **Few runtime dependencies**, each with a decision.
6. **One runtime identity**: one appliance, one schema it holds a lock on, one writer.
7. **Security by construction** — fail-safe, least privilege, hash-chained audit, deny-by-default.
8. **The instrument precedes the change it measures.**
9. **Mechanism is configurable; the standard of evidence is not.**
