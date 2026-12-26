# 256. Each restructuring gesture gets its own capability

Release: v0.16.0

- **Decision**: four new capabilities, all `editor`: `situation.move`, `situation.merge`,
  `situation.split`, `alarm.clear`. **30 → 34.**
- **Reason**: `feedback.write` is the power to *record an opinion*; these are the power to
  *restructure the record*. A merge mutates `situation_alarm` and changes what every later label
  refers to; an editor who may say "this grouping is wrong" is not obviously an editor who may
  rewrite it. Part VIII resolves the ambiguity to *"it does"*, and `resolve_capabilities` is
  `ceiling ∩ policy`, so four capabilities let a deployment grant labelling without restructuring —
  a configuration one capability makes unreachable.
- **Trade-off**: four rows in three tables rather than one, and an admin has more to read. Accepted
  for the reason `situation.close` was already distinct from `feedback.write` (#126's neighbour):
  the split is what makes least privilege expressible at all.
- **Measured** (Phase 3): the authorization matrix's capability and route counts before and after
  are asserted by `test_rbac.py`, whose fail-closed sweep already covers every registered route as
  each of the four principals — so the four new routes are covered by construction rather than by a
  test somebody remembered to add.
