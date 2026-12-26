# 412. Autonomy: four grades, attributed, explained, self-suspending, with a kill switch

Release: v0.26.0

- **Decision**: `engine/operate/autonomy.py`. Four grades, each its own switch (`grouping`,
  `naming`, `closing`, `severity`), all off until an admin turns one on. Every act writes an
  `autonomy_decision` row with the model that made it and its evidence (the schema refuses an
  empty explanation), and an audit event under the actor `model:<ref>`.
- **Self-suspension**: each act is judged later by what the operators did (a restructure after an
  accepted grouping, a rename after a model's name, an operator's severity, a stale-cleared alarm
  raising again). Below `agreement_floor` over the last `window` judged acts (at least
  `min_judged`), autonomy writes an all-off row set by `autonomy`, with the rate in the reason, and
  the bell says so. Only an admin turns it back on.
- **Kill switch**: `POST /api/autonomy/stop`, `editor+`, idempotent, in the top bar of every screen
  while any grade is on. Stopping is cheap to grant; starting is admin.
- **Never**: acts on the formula's situations (it has no probability), undoes an operator, or runs
  on the ingest path. The model's name goes in its own column, `situation.model_name` (0026):
  `operator_name` keeps exactly one writer, the rename route (`test_gesture_boundary`), the
  console shows operator, then model, then derived, and says which. This supersedes v0.16.0's
  "no model proposes a name" (#257) for the one case an admin opts into: a model's name above a
  grouping can lean on an operator's judgement of it, which is why naming is its own grade,
  attributed, and judged by the renames that follow.
