# 313. Severity over time cannot be drawn, and what a later release needs is named

Release: v0.16.7

- **Decision** (decision 2): **no severity-over-time chart.** The refusal is recorded in
  `docs/plans/releases.md` with the column, the window and the route parameter a later release
  needs, which is the fifth time this project has answered a chart question with *"not yet"*.
- **Reason**: two independent blockers, either of which alone is fatal. **(a) There is no severity
  to plot** — see #312. **(b) There is no time to plot it against**: `alarm.first_seen` across the
  whole three-scenario estate spans **1.14 seconds** for 1 716 alarms, and `alarm.cleared_at` is
  non-null on **0** of them. A chart labelled *"last 24 hours"* over that data would draw one column
  and call it a day.
- **What a later release needs**, stated so it is not rediscovered: `SELECT severity_rank,
  COUNT(*) FROM alarm WHERE first_seen >= ? GROUP BY severity_rank, bucket` — the column is
  **`alarm.first_seen`**, the window is a **route parameter** on `/api/stats` or a new read, and the
  precondition is a corpus whose alarms **clear**, because an active-only corpus has no lifetime.
- **Trade-off accepted**: the maintainer asked for severity *"as a number and over time"* and this
  release ships only the number. Half the ask, honestly, beats all of it with the time axis
  invented.
- **Measured**: `MIN(first_seen)` 1789311053.91, `MAX(first_seen)` 1789311055.05 — **1.14 s**;
  `COUNT(cleared_at)` = **0** of 1 716.
