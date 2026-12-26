# 436. A move of several alarms is one gesture; moving every member is a merge

Release: v0.29.0

- **Context**, from the field: an operator moved twenty alarms from a wrongly split situation into
  the right one. The console sent twenty single-alarm moves, each asserting *"this alarm does not
  belong with the rest"* against a rest that still held the alarms being moved with it — negative
  labels about pairs the operator had just kept together — wrote twenty history rows, left the
  source as an empty `(no members)` situation, and folded the decision bar so Confirm disappeared.
- **Decision**: `POST /api/situations/{sid}/move` takes `alarm_ids` (1–4 096) and writes ONE
  `situation_event` (`alarm_id` NULL, the set in `situation_event_moved`, migration 0028) and ONE
  `split` label: the moved set against the members it left; pairs inside the set are asserted
  neither way (#124's reading of a marked split). A move that would take every member is refused
  with 409 and the console sends the merge instead, so no empty situation is left. Only a verdict
  folds the decision bar; a restructure leaves Confirm offered. The history folds identical
  consecutive gestures within five minutes into one row.
