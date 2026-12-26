# 501. Routines on each customer's page, and every version a routine had

Release: v0.31.0

- **Context**: routines (ADR #492) are each customer's troubleshooting — the checks an agent runs
  in one call (`noc_run_playbook`) instead of leasing a credential and typing commands. The owner
  asked for them beside the customer's book (Instructions, Workbook, Additional docs, Circuits,
  Access, Email), and for trees "the models improve over time". An edit overwrote the tree: only a
  counter said it had changed, so nobody could tell what an agent changed, why, or whether the
  change helped.
- **Decision**: a customer's page gains **Routines**: its own routines and the shared ones that
  also run on its cases, each opened as its tree, its runs and its versions; a lead writes a new
  one for that customer from there. The screen is a lead's, as Routines is (ADR #470).
- **Decision**: **every version is kept whole** (`noc_playbook_version`, migration 0049) with who
  wrote it, when, and a one-line `note` — what changed and why ("ping before SSH: case 41 was a
  dead path"). A routine's page lists its versions with how each one's runs ended (runs already
  record the version they ran), and opens an earlier one's tree; *Start an edit from it* is how a
  version is restored — as a new version, so the history only grows.
- **Decision (MCP)**: `noc_update_playbook` takes `note`; `noc_get_playbook` returns the versions
  and how each fared; `noc_get_playbook_version` reads an earlier tree. The agents' guide: a routine
  that ran on your case and missed — wrong advice, or a check it lacked found the cause — is
  improved with the whole tree and a note naming the case.
- **Reason (security)**: an earlier version is read under the same rules as the routine itself, and
  under its own: a version above the caller's tier, or for a customer the caller does not serve, is
  the 404 of one that does not exist — a routine moved from Claro to every customer does not show
  Claro's old tree to Vivo. Versions are append-only, like the runs they explain.
