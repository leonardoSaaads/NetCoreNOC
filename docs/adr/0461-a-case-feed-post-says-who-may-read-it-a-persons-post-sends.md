# 461. A case feed post says who may read it; a person's post sends a pending case back

Release: v0.31.0

- **Decision** (`engine/noc/feed.py`, `noc_case_post`, `api/routes/case_feed.py`): posts are
  append-only (a trigger refuses edits and deletes). Visibility per post: `internal` — whoever
  holds `cases.work`, people and agents; `specified` — its author, the people it names, and
  `cases.manage`; `all` — everyone who may read the case. Posting is `cases.post` (viewer, the
  customer's side); a reader who cannot read `internal` cannot write it. **A person's post on a
  pending case returns it to the NOC queue** in the same transaction, unless they own it; an
  agent's post does not. The case's own history (taken, updated, set pending, requeued) is in the
  same stream as internal events. Below editor, every text — fields and posts — shows addresses as
  their network, matched by pattern, and people as "NOC engineer", "NOC agent" or "Operator".
- **Reason**: the owner's three visibilities, and "if an operator posts on the feed, the case must
  go back to the NOC queue". The handbook's own warning — internal text must never reach a
  customer — is why every post carries its visibility on screen.
