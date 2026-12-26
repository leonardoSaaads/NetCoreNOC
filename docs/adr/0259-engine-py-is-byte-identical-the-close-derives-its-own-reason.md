# 259. `engine.py` is byte-identical; the close derives its own reason

Release: v0.16.0

- **Decision**: `engine/operate/engine.py` is not edited by this release. `TRAP_PATH_HASHES` and
  `TRAP_PATH_BODY_HASHES` are unchanged. Everything the state machine needs on the engine side is
  reached without touching it:
  - `store.create_situation` writes `status='new'` (the engine calls it unchanged);
  - `store.close_situation` **derives** `self_cleared` or `idle` from whether the bag still holds an
    active member, instead of taking the reason as a parameter;
  - the in-memory membership fix-ups the four operator gestures need are free functions in
    `engine/operate/membership.py` taking the engine, not a new mixin on it;
  - `new` -> `open` promotion happens in the routes, which already hold the store.
- **Reason**: the brief's Part V.6 names five modules the trap path must keep byte-identical and
  `engine.py` is not among them — but `TRAP_PATH_BODY_HASHES` names five and `engine.py` **is**, in
  place of `scoring.py`. The two lists disagree. Holding the stricter reading satisfies both, and it
  buys the strongest claim this release can make: a release that added a state machine, an append-only
  event log, five operator operations and four capabilities changed **no byte** of the file that
  carries *"ingestion is sacred"*.
- **Why deriving is not a compromise.** `_close_situation` calls the store on both paths with
  `(sid, ts)`, and what tells the two apart — whether any member is still active — is in the database
  at the instant of the call, which is the only instant at which it is still true. Passing it in
  would have made the ingest path *say* what it already *demonstrates*.
- **Trade-off accepted**: an empty bag would answer `all_cleared` True, so the derivation guards on
  the member count and an empty situation resolves as `idle`. That is Appendix B's *"an invariant
  that cannot fail"* met head-on: `SUM(status='active') = 0` is true of every empty set, and the
  guard is what stops it meaning *"the network fixed itself"* about a situation with nothing in it.
- **Honest limit**: a situation the idle sweep reaches whose members all happen to be cleared is
  recorded `self_cleared`. It is the right answer — the alarms did clear — and it is reachable only
  when a clear did not travel through `_handle_clear`.
