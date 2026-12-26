# 492. Routines: a customer's and a tier's, run by an agent in one call

Release: v0.31.0

- **Context**: Playbooks (ADR #463) matched every customer's cases alike and ran only as automation
  before the NOC was called. A provider's fault is worked its own way, an agent typed the same
  commands case after case, and a check on a core router is not a first-line agent's.
- **Decision** (migration `0046_routines.sql`): `noc_playbook.organization_id` (NULL: every
  customer) and `tier` (1–4, the least tier of agent that may see and run it);
  `noc_playbook_run.started_by` and the outcome `advised`.
- **Decision** (`engine/noc/runbook.py`, `stepact.py`): a routine applies to a case when it is for
  the case's customer (or every customer) and its match fits; a customer's own routine is chosen
  before one for every customer. `advise` runs the same read-only walk on demand — each check a
  `noc.exec` row under whoever asked and a line on the case's feed — and **hands back the leaf as
  advice, never applied**, bounded to 120 s, one run per case at a time.
- **Decision** (`api/routes/playbooks.py`): `POST /api/noc/playbooks/{id}/run` (MCP
  `noc_run_playbook`). Tier is enforced on every read, write and run: a hired agent sees and writes
  at or below its tier, any other token with the agent grant is held to tier 1, a person who passes
  the lead gate sees all; a routine above the caller answers 404 like one that does not exist. The
  case named in the body is checked against the caller's scope (`situation_in_scope`). Listing with
  `situation_id` returns only the enabled routines that apply. Viewers never reach routines
  (`playbooks.read` and the lead gate).
- **Decision** (`views/routines.js`, `parts/routineform.js`): NOC → Routines, grouped by customer,
  filtered by customer, tier and a word; a routine opens as its flow of checks with its runs ("By"
  names who asked). Writing one is a guided form — templates, who it is for (customer, tier), when
  it runs, steps (reach, SSH, SNMP; a test; then/otherwise), how it ends — compiled to the same
  validated tree; a tree the form cannot draw is edited as JSON. `#/playbooks` still opens it.
- **Reason**: Ansible's shape — declarative steps, a fixed set of modules, nothing evaluated — per
  customer, with least privilege by tier, and an agent's troubleshooting as one audited call.
