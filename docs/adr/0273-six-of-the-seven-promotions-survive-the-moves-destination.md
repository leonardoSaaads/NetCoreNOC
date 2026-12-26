# 273. Six of the seven promotions survive; the move's DESTINATION is the one that goes

Release: v0.16.2

- **Decision** (`PREREGISTRATION-0.16.2.md` §2.2, decision 1): `store.promote_situation` keeps six of
  its seven call sites — the verdict, the move's **subject**, the merge's subject, the split's
  subject, the rename and the manual clear — and loses `routes/lifecycle.py`'s second call, which
  promoted the situation an alarm was moved **into**.
- **Reason**: `open` means *"an operator is working it"* (#254). The other six name a situation the
  operator was **looking at**; the destination of a move is an **id they typed**. `lifecycle.js`
  offers no picker deliberately — the id is what an operator pastes from a chat during an incident —
  so the destination is the one situation in the estate that a gesture promotes without anybody
  having read it.
- **The harm is concrete, not theoretical**: promotion moves a card out of the **New** tab, which is
  where the operator who has *not* looked at it would find it. The gesture was therefore hiding a
  situation from the queue that exists to surface it — a smaller relative of the defect this release
  is named for.
- **Why the merge is not symmetrical**: `operator_merge` **resolves** the peer (`resolution='merged'`),
  so a merge has no live second situation to promote and no second call site to decide about.
- **Not changed**: the new situation an `operator_split` creates stays `new`. Adding a promotion
  there would be adding an implicit one in the release that removes one, and §2.2 is explicit that a
  restructuring gesture says the *previous* grouping was wrong and not that the result is right.
- **Measured, before the change**: `tools/corpus_census.py --gestures` reports `asserting_bags 10`,
  `asserting_incidents 10`, `asserted_negative_pairs 2 222` (1 050 from one bag) — the plan's §0
  figures, reproduced on this tree. A bare promotion writes no label, so removing one is predicted
  to move none of them: `PREREGISTRATION-0.16.2.md` §4.1, the expected branch, and §4.3 says what to
  do if the number rises instead.
