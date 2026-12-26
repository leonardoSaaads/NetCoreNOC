# 258. A card that self-cleared while held shows the change, does not apply it, and records the

Release: v0.15.1

     verdict against the membership the operator saw (v0.16.0)

- **Decision**: the answer Part IV.3 §6 settles, implemented by **reuse and not by a second
  mechanism**: the held card keeps its frozen payload (#173), a badge says the situation resolved
  underneath it, and any verdict it sends is recorded against `feedback_member` with
  `source='server'` taken at the instant of the gesture — F46's repair, F48's demonstration,
  unchanged.
- **Reason**: the alternative is a second reconciliation path for "the state changed while you were
  deciding", and two paths that must agree about what the operator saw are two chances to disagree.
  `record_label` already writes the server's own bag at verdict time; `situation_event` writes the
  same ordered, positional, server-authoritative shape for the gestures that have no `feedback`
  row. There is one snapshot rule in the tree and it now has two writers, not two rules.
- **Trade-off**: the operator can act on a card that is up to one poll interval behind, and the
  badge is the whole of the mitigation. That is the trade #173 already accepted; nothing here makes
  it worse, and the new gestures fail loudly rather than silently when the situation has resolved —
  a move out of a resolved situation is a 409, not a silent no-op.
