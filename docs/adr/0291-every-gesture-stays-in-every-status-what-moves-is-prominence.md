# 291. Every gesture stays in every status; what moves is prominence, keyed on JUDGED

Release: v0.16.4

- **Decision** (decision 4): no gesture is removed from any status. The card derives
  `judged` — whether this situation's history already contains a kind in `ASSERTING_KINDS` — and a
  judged situation puts Confirm/Split and the restructure block behind one **Adjust the grouping**
  disclosure that names what was already recorded, by whom and when. An unjudged one renders them
  as it does today.
- **Correcting the brief.** §I.4 says *"the restructure block renders the same on every status."*
  Measured in a browser, it does not: `card.js` already gates it on `detail.status !== "resolved"`,
  and Close is already hidden there too. What is true is that `new` and `open` are identical and
  that a judged situation looks exactly like an unjudged one.
- **Why `judged` and not `status`.** `open` means *"an operator is working it"* (#254) and is
  reachable by a **rename** or a bare promote, neither of which asserts anything about the
  grouping — v0.16.2 registered that promoting and affirming are two acts. Hiding Confirm under
  `open` would break the ordinary path (promote, investigate, then judge) for the sake of a status
  that does not mean what the brief reads it as.
- **What `resolved` offers, settled by measurement rather than by preference.** The server accepts
  a verdict on a resolved situation (`confirm` **200**, `split` **200**) and refuses all three
  restructuring gestures (`operator_split`, `merge`, `move` — **409**, *"that situation has
  resolved; reload the card"*). Control, the same calls on a live situation: **200**. The console
  therefore keeps confirm and split there and keeps merge/move hidden — it agrees with the server
  instead of inventing a second rule.
- **What this forecloses, stated**: nothing on the evidence side — the review path is the live path,
  one click behind a disclosure. On the correction side, an operator reviewing history still cannot
  re-shape a resolved grouping; reopening is a decision nobody has made (#254) and it is a ROADMAP
  line, not a side effect of a click. Also measured: a confirm on a resolved situation leaves
  `status = resolved`, because `promote_situation` is `WHERE status='new'`.
- **`ASSERTING_KINDS` is mirrored, not restated**: `situation_events.py` holds the literal and
  `format.js` holds its mirror, with a guard that reads both files and fails if they disagree.
