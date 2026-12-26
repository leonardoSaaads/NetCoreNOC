# 539. A routine's draft is kept on the server: a check sends what changes, a write names the draft

Release: v0.31.0

- **Context**: the owner's request for this round: make `noc_check_playbook` validate a draft
  already stored instead of receiving the whole document at every check — today the largest cost
  of the routine scenario. In the lab (#537) an agent writing the `ask10` routine sent the whole
  tree to every check and once more to store it: **12 whole-tree sends** in runs 38 and 39 (11
  checks), 3 in run 41. Each send is output the model writes — the slowest and dearest tokens —
  and, because a tool call stays in the conversation, input that every later turn reads again;
  #537's clearing of old tool *answers* cannot reach a tool call's *arguments*. A change to an
  existing routine was the same: read the tree, send it back whole.
- **Decision**:
  1. **The check keeps what it checked** (`noc_playbook_draft`, migration `0057`) and answers its
     `draft_id`, valid or not — an invalid draft is kept so the next check can fix it.
  2. **A fix is a JSON merge patch** (RFC 7396) on the draft: `{"draft_id", "patch"}`. A routine's
     steps are an object keyed by name, so one step's command, one branch list or one step removed
     (`null`) is a few dozen bytes; an array is replaced whole, which is how a step's `next` is
     meant to be read. Chosen over JSON Patch (RFC 6902): no paths or array indexes for a model to
     get wrong, and the patch has the routine's own shape. `engine/noc/routine_draft.py` merges it
     (the RFC's Appendix A is the test), refuses a patch nested deeper than 32 and a draft that is
     not one object of at most the routine's 64 KiB (400, nothing kept).
  3. **A write names the draft**: `noc_create_playbook` and `noc_update_playbook` take `draft_id`
     in place of `document` (exactly one of the two), validate it as a tree sent whole is, and
     drop it in the write's own transaction. The tool count does not change.
  4. **A change starts from the routine**: `{"playbook_id", "patch"}` takes the routine's tree,
     customer and tier as it stands. The draft records the version it was taken from, and **an
     update from it refuses a routine that changed under it** (409, *check again from the routine
     as it is now*) — a write never silently undoes somebody else's (the lost update conditional
     requests exist for, RFC 9110 §13).
  5. **A draft is its author's alone** (`user:<id>` or `token:<id>`): another caller's, or one
     past its day, answers as one that does not exist (404); a draft of a routine is read under
     that routine's tier and customer gates every time it is used. It is scratch, not a record:
     at most 20 an author, gone after a day untouched, pruned when a draft is written. The check's
     tool loses `readOnlyHint` and `idempotentHint`, since it now writes the caller's own scratch.
  6. **The console** keeps one draft per open form (its next check replaces it, a 404 after a day
     starts afresh) and still saves the tree it holds.
  7. **A free-form object stays text for Gemini when it is optional** (`agent_openai._free`):
     FastAPI 0.165 writes `dict[str, Any] | None` as `anyOf [object, null]` with no `default`, so
     once `document` became optional the adapter stopped asking for it as JSON text (#534) and the
     lab's first two runs ended in `MALFORMED_FUNCTION` right after the guide. The check sees
     through the nullable wrapper; `document` and `patch` are both asked for as text.
- **Measured** in the compose lab with the same agent (Gemini, Tier 1), asked in a case's feed in
  Chromium — one run each, so a direction rather than a mean:

  | | before (#537) | after |
  |---|---|---|
  | Whole-tree sends to write the `ask10` routine | run 41: **3**; runs 38–39: **12** | run 47: **1** |
  | The write's arguments | the tree (~1.4 KB) | `draft_id` and a note (~150 chars) |
  | Run 41 → run 47: tokens in / out, tool calls | 119 055 / 2 715, 11 | 95 165 / 1 415, 10 |
  | A change to a routine (one summary) | the whole tree, read and sent back | run 48: **0** — a 90-character `patch`, then `draft_id` (469 tokens out) |

  A harder routine (run 49, `save` and a trace) was again one send and a write by `draft_id`;
  every check in these runs was valid at the first try, so the fix-by-patch path is held by the
  tests, not yet seen live. The console's *Check* keeps one draft (Chromium: the second check
  sends the `draft_id` the first answered).
- **Consequences**: `api/cases/routine_drafts.py` (the rules, for the check and both writes);
  `RoutineCheckIn` and `PlaybookIn.draft_id` (`api/models/cases.py`); the store's
  `noc_draft*`; the tool's description, the MCP guide's step 12 and the routine guide's rules say
  *send the tree once*. Tests: `tests/lifecycle/test_noc_routine_draft.py` (the merge, the limits)
  and `tests/api/cases/test_noc_routine_drafts.py` (patched and stored by its draft, a change from
  the routine and the 409, a draft its author's alone, what is refused, twenty for a day). Schema
  57; the src, console and behaviour pins move.
