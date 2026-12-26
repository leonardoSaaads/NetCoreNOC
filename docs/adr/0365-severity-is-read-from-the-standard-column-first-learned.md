# 365. Severity is read from the standard column first, learned second, and unplaced is a value

Release: v0.21.0

- **Order, stated once**: the trap's own word in the X.733 vocabulary (provenance `standard`), then
  a learned severity field the NE has confirmed (`learned`), then **nothing** (`unplaced`).
- **The standard read is not an inference.** RFC 3877's `alarmActiveResourceId` neighbourhood
  registers a perceived-severity column (`1.3.6.1.2.1.118.1.2.2.1.4`) whose values are the ones
  ITU-T X.733 standardised. Reading it for what the standard says it is needs no learning, no
  confirmation and no ordinality test — which is why it wins over the learned path rather than
  being one more candidate in it.
- **`alarm.severity_source` is added by `0019` and backfilled to `learned`** for every non-NULL
  severity, because the learned path was the only writer that had ever existed. That is a fact
  about the code, not a guess about the data.
- **Unplaced is honest.** No default, no `indeterminate` stand-in. A severity rule refuses a trap
  with no placed severity, and `tests/test_maintenance_window.py` asserts that rather than leaving
  it to be discovered.
- **The defect this exposed beyond the brief.** The severity column was the most-observed varbind
  on every NE, so it crossed `ENTITY_PROMOTE_OBS=200` first and was promoted to the **entity**
  role uncontested — the lowest-scoring of five candidates, winning because it was the only one
  over the floor. `_resolve_entity` then made the finest chain value the dedup instance, so alarms
  became keyed on severity words: the alarm row `id=27` held `inst='major'` with `count=8`, **six ONUs
  collapsed into one row**, and entities named `major`, `cleared`, `critical` and `minor` existed
  in the inventory. `0019` withdraws the entity role from varbinds whose promoted keys are *all*
  X.733 tokens, and `varbind_profile.speaks_severity` stops it recurring.
