# Architecture

How the appliance is built, where code goes, and what the current code is the first third of — and,
since ADR #454, the beginning of the second. For specifications of things that do **not** exist yet,
see [`plans/`](plans/).

## One runtime identity

One Python 3.12 asyncio process, plus two for the wire: traps are received by a process of their
own (`ingest/worker.py`, decision #449) that appends each datagram **raw** to a spool on disk, and
decoded behind it by another (`ingest/decoder.py`, #450) as the engine is ready; every event crosses
back as data the main process validates. The engine commits the spool's cursor with each batch, so
a restart resumes after the last classified trap. One PostgreSQL schema, with one writer
([Storage](#storage-one-writer-a-reader-pool-decision-452)). One static console the browser loads
directly. Five runtime dependencies — `pysnmp`, `asyncpg`, `fastapi`, `uvicorn`, `pydantic` — five
since v0.2.0 (`asyncpg` replaced `aiosqlite`, decision #452), and every model kind the appliance
trains and runs was added without a sixth. One **optional** package exists, the `snmpv3` extra
(`cryptography`, decision #444): SNMPv3 privacy needs a vetted cipher and the standard library has
none. It is imported lazily, only to decrypt, and its absence is a quarantine reason rather than a
failure.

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
```

## The five layers, and the one rule

Four layers are a stack; the fifth is available to all of them. **Since v0.15.1 a layer is a
directory**, so a module's layer is where it was saved rather than something a table has to
remember (decision #207).

| Layer | Directory | Owns |
|---|---|---|
| **http** | `api/` — `app`, `core/` (perimeter, context, declaration), `models/`, and eleven domains | HTTP semantics, the security boundary, request and response shape. **No domain rule** |
| **engine** | `engine/` — seven subpackages, below | The domain: what a situation is, what links two alarms, what an entity is, what the root cause is — and, since #454, what a device credential is and what an agent may hold |
| **data** | `store/`, with `migrations/` beside it | One PostgreSQL writer connection under one asyncio lock, and a pool of readers. **SQL lives here and nowhere else** |
| **ingest** | `ingest/` — `receiver`, `worker`, `process`, `spool`, `records`, `decoder`, `snmpconf`, `usm`, `ber`, `events`, `known_oids` | The wire: parse, allowlist, the SNMP policy and SNMPv3 security, quarantine, the trap vocabulary, the spool, and the processes they run in (#449, #450) |
| **cross-cutting** | `crosscutting/` — `rbac/`, `shaping/`, `auth`, `audit`, `mail`, `runtime`, `logsetup`, `settings`, `vault`, `secretbox`, `stepup`, `totp`, `twostep`, `qrcode`, `audit_sections` | Identity, authorization, visibility, attribution, outgoing email, config, logging, sealing at rest (#453, #455), step-up re-authentication (#456), two-factor sign-in and its QR code (#482), the audit log's sections (#486) |

The package **root** holds four modules and no others: `__init__.py`, and the process entry surface
`__main__.py`, `main.py` and `runner.py`. `python -m netcorenoc.main` is a public interface — the
`Dockerfile`, the systemd unit, `flake.nix`, `docker-compose.yml` and the README all print it — so
those did not move, and `test_layers.py::test_the_package_root_is_closed` keeps a fifth module out.
`api/` and `store/` kept their names rather than becoming `http/` and `data/`, because both locate
`ui/` and `migrations/` as `Path(__file__).parent.parent / …` and moving them would have been a
content change inside a move (decision #209).

> **A layer may import downward, and may import cross-cutting. Never upward.**

Downward means toward the wire: `http` → `engine` → `data` → `ingest`. Cross-cutting is importable
from anywhere and imports only cross-cutting.

An upward import is what turns a stack into a knot: it makes the lower layer untestable without the
higher one, and it makes *"where is this decided?"* unanswerable. `tests/repo/test_layers.py` parses
every module's imports and enforces it, and **its exemption list is empty**. Type-only imports (`if
TYPE_CHECKING:`) are excluded — no runtime edge, no cycle.

Between v0.7.2 and v0.7.3 this rule had a paragraph and no test, which is exactly why the one
violation it had sat recorded and unfixed for a release. Between v0.7.3 and v0.15.1 it had a test
and a filesystem that ignored it, so a new module landed in the right layer only if its author
remembered to edit a dictionary in `tests/`.

### The seven domains inside `engine/`

46 modules were one layer called `engine`, which is a true description of all of them and a useful
description of none. The split is by what the imports actually do, and the six form a **strict
order with no cycles between them** (decision #208); the seventh, `noc/`, stands beside them and
imports none of them (#454):

| Domain | Holds | Imports |
|---|---|---|
| `correlate/` | the correlation decision and its vocabulary — `correlate`, `learn`, `scoring`, `scorer_contract`, `rootcause`, `severity`, the varbind profiler, `preview` | no other domain |
| `dataset/` | the feedback dataset — `capture`, `labels`, `census`, `incidents`, `seal`, `retention_policy` | `correlate` |
| `model/` | the model family — the league (`league`, `league_judge`, `trees`, `linear`, `gam`, their `*_fit` trainers), site adaptation (`site`, `site_search`, `site_labels`), and the v0.11.0 family (`cart`, `tree`, `forest`, `boosting`, `challenger`, `training`, `model_version`, `background`) | `correlate`, `dataset` |
| `evaluation/` | shadow mode, the league's live shadow, the estimator, the judge, the folds, the promotion gate | `correlate`, `dataset`, `model` |
| `report/` | the three deterministic CLI reports, compute and render | the four above; **nothing imports it but the CLI** |
| `operate/` | the running appliance — `engine`, `engine_base`, `maintenance`, `gaps`, `scorer_lifecycle`, `league_loop`, `proposals`, `intake` (the spool's reader, #450), `deadline` and `pipeline` (the KPI and its record, #451) | the four above; nothing imports it but the entry points |
| `noc/` | **phase 2, the NOC plane** (#454) — `kinds` (what a device credential is), `health` (its status light), `probe` (reachability checks), `lease` (what an agent holds instead of a secret) | **no other domain**: the broker does not know it exists, and it cannot reach the trap path |

### The domains inside `api/` (ADR #536)

`api/` held 51 modules at its root and 57 route modules in `api/routes/`. It is now split by the
import graph into packages, each a domain: its route modules, plus the views and gates only that
domain uses.

| Package | Holds |
|---|---|
| `core/` | the context, route declaration, perimeter, rate limit, body ceiling, step-up gate. **Imports no domain** |
| `models/` | every pydantic request model, one module per domain; imports nothing else in `api/` |
| `web/` | the console's files, health probes, the API schema, the proxy's downloads |
| `access/` | sign-in and its second step, recovery, accounts, profiles, tokens, roles and scope, audit |
| `settings/` | the SNMP receiver, outgoing email, a mailbox signed in with Microsoft |
| `situations/` | the broker's situations and alarms, the gestures, proposals, the live stream |
| `learning/` | the scorer, models, decider and autonomy, promotion, the league |
| `network/` | inventory, hosts, elements, activity, the trap catalogue, maintenance windows |
| `brokers/` | the brokers and a remote proxy's door |
| `noc/` | the vault and its custody, access grants, providers, overview, the executor |
| `cases/` | the case, its feed and email, its agents, routines, playbooks, mentions, the bell |
| `customers/` | the customers' books |
| `agents/` | hiring and settings, the in-process runtime and adapters, what keeps a run small (`agent_context`), the tool catalogue, MCP |

`app.py` registers every route module in the order v0.7.1 fixed (FastAPI matches in registration
order), each as `<domain>.<module>.register(app, ctx)`. `tests/api/` mirrors the same folders.
`tests/repo/test_layers.py::test_the_api_core_imports_no_domain` keeps `core/` and `models/` from
importing a domain back.

## Where code goes

> **A module owns one noun or one decision. Over ~250 lines is a smell; over 400 it is debt with a
> named owner.**

* **"One noun"** is a thing the domain talks about — an alarm class, a situation, a scorer
  configuration. **"One decision"** is a question the system answers exactly once: *is this
  principal authorized?*, *which elements may they see?*, *do these two alarms belong together?* A
  module that owns a decision owns **all** of it; a second implementation of an existing decision is
  a defect wherever it lives.
* The line numbers force the *question* — "is this still one noun?" — rather than answering it.
  Splitting a coherent 260-line module into two 130-line ones to satisfy a number makes the code
  worse.
* **400 is enforced** by `tests/repo/test_architecture.py`, with a shrink-only `DEBT_ALLOWLIST` naming
  the release that owns each current offender, and a separate `COHESION_EXEMPT` for a module that is
  large because an **invariant** forbids splitting it. The two are not interchangeable: debt carries
  an owner and a date, a cohesion exemption carries neither, because there is no fix.
  `engine.py` is `COHESION_EXEMPT`'s only entry, permanently.
* Two levels of package nesting where they have been earned, and never three: level one is the
  **layer**, level two is the **domain** inside `engine/` or `api/` (or the package inside
  `crosscutting/`).
  A path says what layer a module is in and what part of the domain it belongs to, and there is no
  third thing it is allowed to say. No frameworks, no plugin systems, no dynamic loading.

## Four invariants that outrank tidiness

* **Ingestion is sacred.** `receiver.datagram_received` gains no lock, no I/O and no `await`, ever.
  The engine-side ingest path stays readable in one file: `engine.py` holds the batch lock and every
  decision that reasons about it, deliberately and permanently. Do not tidy it into modules — the
  invariant is only auditable if that path can be read without following imports.
* **One `Store`, one writer connection, one `store.lock`.** The lock is taken by *callers*, never
  inside a `Store` method, and a new store method must assume its caller holds it — unless it is a
  read run in `store.reading()`, which needs no lock. `tests/store/test_store_concurrency.py` is
  the control.
* **Zero new runtime dependencies in the core.** Five since v0.2.0. An optional extra needs a
  decision and a feature that degrades without it (the `snmpv3` extra, #444). New development
  tooling goes in the `dev` extra with a decision beside it.
* **A new route declares itself or the process does not start.** See
  [`security.md`](security.md#a-new-route-declares-itself-or-the-process-does-not-start).

## Storage: one writer, a reader pool (decision #452)

`store/` is the only code that speaks SQL, and it speaks it to **PostgreSQL 15 or newer** through
`asyncpg` (`store/db.py`), in one schema (`NETCORENOC_DB_SCHEMA`).

* **One writer.** One connection carries every write — the engine's batch, the maintenance pass,
  every API write — and `store.lock` serialises them, because the engine's memory and the audit
  chain assume one writer. Its transactions are **implicit**, as Python's `sqlite3` made them: the
  first write after a commit opens one, and `commit()` or `rollback()` ends it, so a batch is one
  transaction whatever the number of methods it calls. Statements keep SQLite's `?` and `:name`
  placeholders; `store/sql.py`'s `translate()` rewrites each distinct statement once.
* **A pool of readers** (`NETCORENOC_DB_READERS`, default 4). A console read runs in
  `store.reading()`: on a pooled connection, in one `REPEATABLE READ READ ONLY` snapshot, without
  the lock — so it never waits for the engine's batch, and a write attempted there fails loudly.
  `store.side_write()` uses the same pool for the only writes that need no lock: a session's or a
  token's last use. Pooled connections commit with `synchronous_commit = off` — a crash that loses
  such a touch shortens an idle session and never lengthens it.
* **An error aborts the whole transaction** in PostgreSQL, where SQLite left it usable. The capture
  paths that degrade instead of failing — the feedback dataset, a label's annotation, the shadow's
  opinions — write inside `store.savepoint()`, so their failure undoes their own rows and never the
  rest of the transaction: the batch's traps, the operator's verdict.
* **Durability is the spool's.** The engine's batch commits with `synchronous_commit = off`; its
  traps stay in the spool until `store.checkpoint()` — a synchronous commit, which flushes the WAL
  through every earlier commit — says they are durable (#450). Every other write on the writer
  commits synchronously.
* **A lost connection** is replaced on the batch's rollback, the instance lock taken again, and the
  batch retried (`STORAGE_ERRORS`); the store's id caches are cleared with it, because the rows
  they named went with the transaction.
* **One appliance per schema.** `open()` takes a session advisory lock on the schema and refuses to
  start without it. Migrations are plain SQL files, each applied in its own transaction under a
  second advisory lock and recorded with its checksum in `schema_migrations`. The CLI opens the
  store without the lock and, except `db migrate` and `db import-sqlite`, without creating the
  schema.
* **Every list is ordered.** A query that returns a list or `LIMIT`s one has a complete `ORDER BY`;
  PostgreSQL promises no order otherwise.

The schema is one script, `migrations/0031_postgresql.sql`, which replaced SQLite's thirty and
numbers on from them; its header states each choice. Types say what the data is: instants are
`timestamptz` (except `audit_log.ts`, whose exact float digits the hash chain covers), flags
`boolean`, addresses `inet`, varbinds `jsonb` under a GIN index, ids identity columns, closed
vocabularies `text` with a `CHECK`, every `text` column `COLLATE "C"`. The `device` table, a copy
of `ne`, is folded into it; `user`, a reserved word, is `app_user`; the append-only tables share one
trigger function; the rows rewritten constantly (`alarm`, `edge`, `session`, `meta`) get a
fillfactor and an aggressive autovacuum. A SQLite database of the last SQLite schema is copied in
by `python -m netcorenoc db import-sqlite` (`store/importer.py`). What the move measured, before
and after: [`docs/plans/postgresql.md`](plans/postgresql.md).

## Explainability is contractual

Every scoring decision decomposes into per-feature contributions that sum to the score exactly. That
is a contract rather than a feature, and it survives the change of model family: a tree predicts a
leaf value, so the contributions are exact marginal Shapley values over all 2³ = 8 coalitions, and
**a model too large to tabulate is refused rather than approximated**.
[`correlation.md`](correlation.md#the-model-kinds) is the reader's version.

## Two loops: one groups, one judges (v0.27.0)

Borrowed from O-RAN's near-real-time and non-real-time controllers (decisions #423–#428): a decision
that must be made per event runs on a short, bounded path; a decision about **who** makes it runs
elsewhere, on a slower cadence, and reaches the short path only at a reload point.

| | fast loop | slow loop |
|---|---|---|
| where | `operate/engine.py`, inside the batch | `operate/league_loop.py`, from `maintenance` (tick 1, then every 60 ticks ≈ 5 min), the work in a thread |
| what | the **champion** scores every pair and places every alarm; up to 12 pairs of a sample of activations are re-scored by every **challenger** in shadow (`evaluation/league_shadow.py`) | the **judge** (`model/league_judge.py`) re-ranks every member on this site's labels and writes an append-only `league_decision` row with an audit entry |
| reads | the in-memory scorer only | the store's labels, the packaged scorecards, the measured latencies |
| bound | no lock, no I/O per trap; shadow work is capped per activation | one decision per run; the champion changes only when a challenger's paired advantage has a 95 % interval wholly below zero, or an admin pins one |

**The league** (`model/league.py`) is seven model families over one feature vector — GAM, boosted
trees, XGBoost, random forest, decision tree, logistic regression and k-nearest neighbours (the last
two kinds since v0.29.0, ADR #438) — each a JSON document validated field by field on load, never
code. Every member has a scorecard from `make train`; none is withheld by it.
The additive formula is only a fail-safe: it groups when no member can be loaded, and the bell says
so.

**Pending** (`operate/proposals.py`, `store/proposals.py`): a model never grows a situation an
operator has confirmed (`open`). Alarms it would add become a `pending` situation that proposes
joining it; an operator's accept is a merge and its answer — either way — is a label the slow loop
reads.

## Brokers: one appliance, many networks (decisions #494, #495)

A **broker** is one monitored network, owned by one customer. Each has a **lane** in the engine
(`engine/operate/lanes.py`): its correlator, its learned affinities and lead precedence, its
decider and the challengers' shadow, its judge and its site search — so no situation spans two
brokers and one network's labels never rank another's models. The trap catalogue, the packaged
league, the fail-safe formula and autonomy's settings are shared on purpose.

How a trap reaches its lane is decided twice, and never with I/O on the trap path:

* **at the socket** — the ingest process writes `R` (the standard port), `P` (a broker's own port,
  sockets the main process bound and handed over) or the central server writes `X` (a remote
  proxy's batch, fsynced through the ingest process, the spool's one writer);
* **in the batch** — `routing.Routing`, an immutable snapshot rebuilt at the reload point: the
  proxy's broker, else the port's, else the longest matching range, else the Default broker.

An element is **(broker, address)**. Reads take `broker_id`, which narrows the caller's visibility
scope to that broker's elements (`api/core/broker_view.py`) — a view, never a grant.

## Determinism where it is load-bearing

`make eval` replays a labelled corpus offline and fails on any regression in the gated metrics; the
hash of its output moves only when grouping behaviour changes on purpose, and each move is logged
([`eval/README.md`](../eval/README.md)). The four CLI reports are
compared byte-for-byte against frozen expectations by the test suite, so a change in what capture
means turns the suite red rather than moving a number quietly.

This is why `eval/corpus/` is never edited to tidy it: the hash depends on that directory's exact
contents.

## The three phases — what this code is the first third of

NetCoreNOC is designed in three phases. **The first is built, the second is well under way, the
third is not begun.** All three are described here so that a reader understands the shape the
current code is part of, and so that nothing arrives as a surprise that has to be bolted on.

### Phase 1 — correlation and inference *(built: the Broker)*

Traps arrive and are correlated into situations. Entities and classes are inferred without MIBs; a
network graph is built from co-occurrence; probable root causes are ranked; and an operator can see
**why** any grouping happened, per term. The output is a live, explained model of what is happening
in a complex, dynamic ISP network — from the trap stream alone.

Everything in this document above this section is phase 1: the console's **Broker** plane.

### Phase 2 — automated first response *(under way: the NOC plane — cases, the credential vault, the executor, playbooks, AI agents and the MCP server)*

Takes phase 1's output and acts as a **NOC level 1**: an AI plus a library of diagnostic and
remediation scripts that **evolve and are scored over time**, trying the steps a human would try. If
the problem is not resolved within a time budget, it escalates.

Two things about the current architecture are what would make this possible rather than a rewrite: a
situation already carries its own evidence and the configuration that formed it, so an action can be
attributed to a decision; and the promotion machinery already knows how to score a candidate against
a pre-registered standard and refuse it — which is the same shape a script library needs.

Two things would have to be decided first. **The first has its answer** (ADR #454): an action
never runs on the ingest path and never holds `store.lock` across network I/O — the vault's
reachability checks are the first code to do network I/O to equipment, and they read on a reader,
connect with nothing held, and take the lock only to record. **The second is still open**: what a
script's evidence of having worked actually is.

**Cases** (ADRs #459-#461): every situation that becomes `open` has a case in the same
transaction (a trigger, so no path to `open` can forget the NOC). A case loop off the ingest path
puts it in the NOC queue, returns pending cases at their next update, and reconciles cases whose
situation resolved on its own; the take and customer-update clocks are kept per queue cycle; the
feed carries each post's visibility and the case's own history.

**The executor and playbooks** (ADRs #462, #463): an agent's lease becomes one read-only act on its
device — SSH, SNMP GET or reachability — with the seal opened inside the appliance, the SSH host
key pinned, and the answer marked untrusted. A playbook is a JSON tree an agent writes after
resolving a case; a new case one matches goes to `auto`, a loop of its own walks the tree with
nothing held across I/O, and the leaf resolves the case, sets it pending, or queues it — only while
nobody has taken it. This is the script library's first form: what it lacks is the score.

**What exists** (ADRs #454-#458): the console's **Broker | NOC** switch; the NOC's credential
screen; a vault that seals each device credential twice, under two keys and two ciphers, bound to
the host it works for; custodians, a step-up for every act on a secret, and a stated placeholder for
the second factor; status lights from checks that never open the seal; and **leases** — what an AI
agent holds instead of a credential.

**AI agents** (ADRs #464-#478): an organization of agents in tiers, each with a model (Claude, any
OpenAI-compatible API, a local Ollama, or a webhook), instructions and a budget; an **MCP server**
(`POST /api/mcp`) whose every tool is a route called with the agent's own key; routing from the
queue to an entry agent and escalation through the tiers; each customer's book for the agents to
read; and an agent woken when its case returns to the queue or access to its devices is granted.

**Customers and their email** (ADRs #480, #481): a case is opened on request — *Start working
this* on an `open` situation — not by opening the situation. Each customer's book holds the
credentials that reach its equipment (SSH, SNMP, secure Telnet, APIs) and its mailbox: a sent
customer update is emailed through the customer's SMTP credential, and a mail loop off the ingest
path reads its IMAP inbox every minute, posts each reply from a registered address to its case's
feed and puts a waiting case back in the queue for the least-loaded agent at its tier.

**What does not exist, yet**: write commands on a device, and scoring a playbook by whether its
resolutions held. Their design and the review of the API for agents are in
[`plans/noc-phase2.md`](plans/noc-phase2.md).

### Phase 3 — case creation *(not built, not designed)*

An API that opens a ticket when a problem survives phase 2 — Salesforce, a database, whatever the
deployment integrates. A well-formed case carries the phase 1 evidence and the phase 2 attempts.

The `Case` JSON contract was drafted early and is at `docs/architecture/CASE-SCHEMA-DRAFT.md` in
commit `3ecf237` ([`record.md`](record.md) explains how to read it). It is not carried forward as a
live specification, because a contract written three phases ahead of its implementation is a guess,
and the honest version of it is this paragraph.

**No phase has a placeholder anywhere in the tree** — no empty modules, no stub routes, no disabled
menu items. Phase 2 arrived the way this paragraph said it would: one group, one working screen,
and nothing unbuilt announced. The one stated placeholder is a field, not a feature — the step-up's
authenticator code, drawn disabled with its reason until two-factor sign-in exists (#456).

## The nine principles

1. **Zero-config / plug and play.** The product offers options and never says *"you can't"* — it
   says *"you can, and here is the risk."*
2. **Explainability is contractual.** Every decision decomposes into per-feature contributions.
3. **Determinism and reproducibility.** The `eval/` gate is byte-identical.
4. **Ingestion is sacred.** The trap path never gains a lock, an I/O, or per-packet latency.
5. **Zero new runtime dependencies in the core.** Six since ADR #453 (`cryptography`, which seals
   personal data and secrets at rest); five from v0.2.0. The NOC's vault (#455) added none.
6. **One runtime identity.** One appliance — the main process, its receiving process and its
   decoding process (#449, #450) — one PostgreSQL schema it holds an advisory lock on, with one
   writer (#452), a spool directory on its own disk, a static console with no build step and no
   npm.
7. **Security by construction** — fail-safe, least privilege, hash-chained audit, deny-by-default.
8. **The instrument precedes the change it measures.** Build the guard before the thing it guards;
   record the next release's open questions as questions.
9. **Mechanism is configurable; the standard of evidence is not.**

Principle 8 used to read *"Spec now, implement later — each version writes the next one's
specification."* The foresight in it was real and is this project's best pattern: v0.7.5 fixed the
feedback acquisition path before v0.8.0 built a dataset on it, v0.9.2 fixed the evidence boundary
before v0.10.0 built a judge over it, v0.12.0 built a DOM harness before v0.13.0 rewrote the UI.
**None of that value came from the specification documents; it came from the ordering.** What the
documents produced was 62 000 lines. Decision #200 replaced the sentence and kept the pattern.
