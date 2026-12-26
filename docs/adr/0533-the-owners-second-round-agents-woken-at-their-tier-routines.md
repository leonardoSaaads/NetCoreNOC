# 533. The owner's second round: agents woken at their tier, routines as tools in a tree, a person's profile

Release: v0.31.0

- **Context**: the owner, after #531 and #532, on a lab like theirs:
  1. **AI agents were no longer woken for queued cases.** Two causes, both silent. A **critical**
     case starts at Tier 2 (#523); with no Tier 2 for its customer, `pick_entry` found nobody and
     the case waited in the queue while an entry agent sat idle at Tier 1 — and a case Tier 1
     held that *turned* critical climbed straight to the people, whose cases are never routed to
     an agent again. Then, with the lab's relay to the provider down, every run ended `failed`
     on *Connection refused*: #520 resumed a run only on a busy status (429, 5xx), so a provider
     that could not be reached at all left the case with an agent that never ran;
  2. **Routines were too narrow.** Every step needed a vault credential, even to ping; a routine
     read one device, the case's; a routine could not reuse another; and nothing told an agent
     what a routine takes and what it answers. The owner's example could not be written: on a
     Ciena Waveserver, `xcvrs show xcvr 32` — and *AdminState UP and LinkStatus DOWN* means *link
     Circuito ID FBDK/249935/002/ZFS down — contactar Zayo via email (ler work contact Zayo)* —
     was refused as a write: the checker read the first word as the verb;
  3. **A person's photo was missing from their posts** on a case's feed (the Broker's verdicts
     showed it): the feed resolved names but never photos. And there was no way to see who
     someone is — nothing opened from a photo or a name.
- **Decision**:
  1. **Tier 2 leads a critical case when there is a Tier 2; otherwise Tier 1 works it.**
     `pick_entry` falls back to the entry agent when nobody works at or above the priority's
     start; the loop climbs a case that turned critical only when `next_up` finds someone above,
     reading the case's customer (`noc_cases_routed` carries it) so a Tier 2 hired for another
     customer is nobody. **A provider not reachable** — refused, reset, timed out, no route; an
     SDK's `APIConnectionError` or `APITimeoutError` — is **transient** like a busy one: the run
     resumes after 60 s, up to #520's three resumes. A quota spent for the day still is not;
  2. **A routine is a tool, and routines form a tree** (DSL unchanged for what was stored):
     - **inputs** (`host`, `text`, `number`, each with a description): a routine runs with them
       alone, with no case — `POST /api/noc/playbooks/{id}/run` with `inputs`, the console's *Run
       now*, `noc_run_playbook`. Without a `match` it is a tool and never runs on its own. A run
       with no case uses only the routine's customer's credentials, or those of no customer;
       a case's run, only the case's customer's (fixed: it used to accept any customer's);
     - **its contract** — inputs, and every result its `report` ends may answer with their
       summaries — is computed from the document (`contract()`), served with the routine and shown
       on its page: how to call it, as an MCP tool's schema;
     - **steps with no credential**: `reach`, `ping` and `trace`, run by the appliance itself
       through the kernel's unprivileged ICMP socket (`SOCK_DGRAM`/`IPPROTO_ICMP`, errors read from
       `IP_RECVERR`), never a `ping` or `mtr` binary and never a capability; a trace reports per hop
       as mtr does and names where the path degrades. Bounded: 10 echoes, 30 hops of 5 probes,
       4 probes at once; the unspecified, multicast and broadcast addresses refused;
     - **any device**: each step may name its `host` (a template over the inputs and saved values),
       so one routine reads both ends of a circuit and compares them; **`save`** captures a value
       from an answer (a regex); **value tests** (`is`, `is_not`, `is_one_of`, `number_above`,
       `number_below`, `any`) branch on it; texts may cite it, and one the run never read shows
       *(not read)* — in what the NOC reads only, never in what is sent to a customer;
     - **`routine` steps** call another routine with inputs; its `result` is the step's answer.
       At most **three deep**, never a routine already on the way; every routine called must be
       one its author may read, at or below its tier, checked at write and at run;
     - **a `report` end** answers `result` (a short code) and a summary; nothing is applied;
     - **an agent writes one from a guide**: `GET …/playbooks/guide` (`noc_routine_guide`) gives
       every action, test, capture and end, with four worked examples that validate — the owner's
       Zayo XCVR, a ping that decides whether to read the port, two ends compared, a routine
       reused — and `POST …/playbooks/check` (`noc_check_playbook`) validates a draft as a write
       would, storing nothing, and returns its contract and what it calls;
     - **object-first CLIs**: `show` as the second word is read-only for a fixed set of objects
       (`xcvr(s)`, `port(s)`, `alarm(s)`, `chassis`, `interface(s)`, `lldp`, `log(s)`,
       `module(s)`, `ntp`, `pm`, `ptp(s)`, `slot(s)`, `software`, `system`); a write word anywhere
       in the command still refuses it;
     - **runs asked for on demand** are bounded: 120 s each, 8 at once, one per routine and caller;
     - **a trace into silence gives up**: after five hops in a row that answer nothing
       (`SILENT_HOPS`) — a firewall that drops ICMP no longer holds the run for the rest of its
       30 hops; the report's last hop is the last one that answered, never `???`;
     - **the contract names each result once**, with every summary its ends give;
     - **a check warns, never refuses, what is valid but almost surely not meant**
       (`routine_guide.lint`, `warnings` in the check's answer and under the form): a value test on
       `detail` of an `ssh` or `snmp_get` step — the step's one-line status, not the device's answer.
       Seen live: the agent's first Zayo routine tested `read.detail` for *LinkStatus : DOWN*, a
       branch that could never be taken; the warning names the test to write instead
       (`{"contains": "LinkStatus : DOWN"}`); the guide says so in its rules, and a write's answer
       carries the same warnings — the agent that met a refusal at the check stored without
       checking again;
     - **a replace keeps what it is not given** (F170): `customer_id` and `tier` left out of
       `noc_update_playbook` are the routine's own; `"customer_id": null`, said, makes it every
       customer's. Seen live: an agent replaced a Vivo routine's tree alone and made it every
       customer's. A check refused for a callee of one customer says to give `customer_id`;
  3. **A person's profile.** The feed resolves each author's photo with their name;
     `GET /api/people/{uid}` serves a profile — photo, name, username, role, since when, disabled,
     and a **Brief Summary** — read-only, under the photo's rule (#402): your own always, someone
     else's only for a role that sees people; a viewer's refusal is the same 404 as no such person;
     never an address. The summary is at most 600 characters, lines of printable text (a tab reads
     as a space; no other control character, no bidi override; at most one blank line in a row),
     **sealed** like the name (#453) and audited as `summary_set` — never its text. A photo or a
     name on a case's feed and holder, the NOC overview and a situation's history opens it
     (`#/people/<id>`).
  4. **An agent's empty answer is never a success.** Seen live with an OpenAI-compatible provider:
     after its tool calls, the model answered nothing — no call, no text — and the run ended
     `succeeded` with nothing done. Both runners now ask once more (`EMPTY_TURN`: continue the work
     with the tools, or say why it stops), recorded on the run as *an empty answer; nudged*; a second
     empty answer ends the run `failed`. **A mention's run is told what the post asks** (F171): its
     first message quotes the newest post by a person that names the agent as the run's task —
     seen live, an agent told only to read the feed worked the case instead and said it had done
     what was asked.
- **Consequences**: a test fails without each change — the tiers (`test_noc_tiers`), the resume
  (`test_noc_resume`), the empty answer (`test_noc_providers`), the mention's task
  (`test_noc_mentions`), the DSL and its probes on a fake socket (`test_noc_routine_dsl`), the API
  (`test_noc_routine_tools`) and the profile (`test_profile`); each defect is a finding, F162–F171.
  Two migrations, both additive: `0053` (a run's case may be `NULL`), `0054` (`app_user.summary`).
  The `/api` surface is 230 operations (+3: the guide, the check — both before
  `…/playbooks/{playbook_id}`, which would read them as an id — and a person's profile); three
  console modules are new (`admin/profile.js`, `parts/routinerun.js`, `parts/routinedoc.js`, the
  form's catalogue, split so that neither file exceeds its size guard). Outside Compose, `ping` and
  `trace` need `net.ipv4.ping_group_range` to include the appliance's group (MIGRATION.md); with it
  unset they answer *ICMP is not permitted here*, and the other steps are unaffected. Not done, and
  offered: a routine's steps run one after another, never in parallel; a profile is not scoped by
  customer — an editor limited to one customer sees another's people as they already see their names
  and photos (#402). Dependabot's pull requests 75 and 76 moved the test database to PostgreSQL 19.0
  and the lab to Python 3.15.2 alone — the product's Dockerfiles name their base through an ARG,
  which it does not read — against #532's choice and the parity those files state: they are closed,
  and Dependabot now proposes patches only for `postgres` and `python`; a new major or minor is a
  decision for the whole appliance, with its migration. Pull request 72 (`action-gh-release` 3.0.5,
  pinned by SHA) is taken here.
