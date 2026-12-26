# 316. The census is one more query on `/api/stats`, not a new route

Release: v0.16.7

- **Decision** (decision 7): `/api/stats` gains a nested **`severity`** object. **No new route, no
  new route parameter, no migration.**
- **Reason**: `/api/stats` is the single read the Overview already makes on every poll, and it
  already carries four nested members (`receiver`, `resources`, `warnings`, `ingest_gaps`) beside
  its ten scalars. A second route would be a second round trip on the screen that must paint
  fastest, and a second thing to authorise, for a number that is read at exactly the same moment as
  the ten already there. `store/read_models.stats()` is a list of literal `COUNT(*)` statements over
  small tables; this is the same shape three previous releases used.
- **Trade-off accepted**: `/api/stats` grows a fifth nested member, and the route's response is
  measurably larger for clients that do not draw the panel. The alternative was measured and is
  worse.
- **Measured** on the 1 716-alarm estate, 25 runs each: the learned-only `GROUP BY` at **0.387 ms**
  median (0.545 ms max); the resolved query, with the `label` join the decision above requires, at
  **0.563 ms** median (0.740 ms max). Plan: `SEARCH a USING INDEX idx_alarm_status`, `SEARCH s USING
  INDEX sqlite_autoindex_label_1 LEFT-JOIN`, one temp B-tree for the grouping. The route's other
  seven counts are unchanged and every key it already served keeps its name and type.
