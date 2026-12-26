# 308. Evidence records the gap and draws what exists

Release: v0.16.6

- **Decision** (decision 5): **no training-metrics table, no migration, no pre-registration
  amendment.** The screen draws the verdict over time as its three states, each decision's four
  named quantities **uncomposed**, the seal's query count over decisions, the trigger census, and
  the retention census. `INSUFFICIENT_EVIDENCE` is a rendered state with its own wording, never an
  empty chart.
- **Recorded as *cannot be drawn***, in `docs/plans/releases.md`, with what a later release would
  need: a **loss curve**, a **residual distribution**, and **fold results**.
- **Measured**: `challenger_run` has 24 columns and **not one** holds a per-iteration loss, a
  residual or a convergence trace — `iterations`, `learning_rate` and `fit_seconds` are a count and
  two durations. **No module under `src/` mentions `shadow_opinion` and an `/api/` path**: migration
  `0009`'s posture is *no read below admin, on any route, in any format, ever*, and v0.9.0 added no
  route, so a residual chart is a security decision before it is a chart. `evaluation_fold` holds
  `(run_id, incident_id, repeat, fold)` — membership, not results.
- **What was found instead, and it is the correction to my own brief**: `promotion.metrics` already
  holds *"the four named quantities with clustered intervals, both arms"* per decision, and
  `promotion.decided_at` gives them a time axis. *"Which model is winning over time"* is a render,
  not a migration. `0013`'s own column comment is where that was written down.
- **Trade-off accepted**: on this corpus every verdict is `INSUFFICIENT_EVIDENCE` and the series is
  one flat band. That is the measurement, and a screen that made it look like more would be the
  triumphant number Appendix B names.
