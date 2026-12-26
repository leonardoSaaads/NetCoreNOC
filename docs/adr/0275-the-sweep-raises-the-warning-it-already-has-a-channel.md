# 275. The sweep raises the warning it already has a channel for, and writes no audit row

Release: v0.16.2

- **Decision** (decision 3): after each maintenance pass, `MaintenanceMixin` counts the live
  situations that are idle **and** still hold an active alarm and exposes them through
  `engine.stale_situation_warnings()`, which `runner.py` composes into the operator-warning list
  beside the seven that are already there. No audit row, and no new mechanism.
- **Reason**: *"nobody has touched this in an hour and an alarm is still on"* is the most actionable
  sentence this appliance can produce, and the channel that carries *"the trap allowlist is empty"*
  and *"shadow training failed"* to `/api/stats` is exactly the right one. Building a second
  mechanism for the most important message would be the argument against the first one.
- **Why not an audit row**: the pass runs every five seconds for the life of the appliance. A row per
  pass is 17 280 rows a day recording that nothing changed, and the audit chain is a record of
  **actions**, not of observations — `entity.promote` and `severity.confirm` are written when the
  appliance *decides* something, which is the discriminator.
- **Why not in `engine.py`**: prime directive 4 — the trap path's hashes are unchanged, so the count
  is taken in `maintenance_loop`, which left `engine.py` in v0.9.0 (#121) and is the point that
  already runs after the pass has released the lock. `_idle_active_count` is a class-level default on
  `EngineBase` for the reason `scorer_model_version_id` is (#254's neighbour): `Engine.__init__` is
  in the file that may not change.
- **Measured**: the warning is derived from the same expression the sweep partitions on, so the
  number in the warning and the situations the console badges cannot disagree.
