# 91. `COHESION_EXEMPT` — "cohesive by design" is not "unfinished"

Release: v0.7.3

- **Decision**: a second list, module → the invariant that forbids splitting it, with five
  constraints each enforced by its own test — the reason must cite an invariant **by name**, a
  module may be in one list or the other, entries carry **no owner and no date**, an exempt module
  may not grow, and at most two entries may exist. (v0.7.3)
- **Reason**: the debt allowlist means *"too big, will be fixed by release N"*. `engine.py` will
  never be fixed, because there is nothing to fix. Filing it as debt would put a promise in CI
  nobody intends to keep, and the first time the date slipped the honest response would be to move
  it — which is how a ratchet becomes a comment. The absence of an owner is the semantic difference,
  and a test asserts it.
