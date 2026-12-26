# 364. D5 ships in the same release as D4, because a severity rule cannot precede a severity

Release: v0.21.0

- **The dependency is mechanical.** D4 lets an operator write *"on host A, collect only critical
  alarms"*. That rule is evaluated at ingest, on a trap that has just been decoded. If nothing has
  placed a severity on that trap by then, the rule admits nothing on any estate — the feature would
  ship, pass its unit tests against synthetic ranks, and do nothing in the field.
- **The measurement that settled it** (II.1): in the v0.20.0 lab, after fourteen cut/repair cycles,
  30 alarms existed, **29 carried an X.733 severity word, and 0 of 30 rows had a severity placed**.
  v0.17.1 had added the standard read to the **census** (the read model), which made the Overview's
  numbers right and left every row unplaced. There is no census at ingest.
- So D5 is not a favour done to a neighbouring feature; it is D4's precondition, and the scope
  order in `docs/plans/releases.md` puts it first for that reason.
