# 381. The Timeline is bounded by its window, never by a row count

Release: v0.22.0

- **The defect (F155, items 13-15).** `/api/timeline?limit=1000` returned the rows most recently *seen*
  and the axis followed them: on the lab, **1 000 marks spanned 124 seconds** under a control that
  said a day, and a hundred raw rows listed the trap OID first.
- **Three reads under `/api/activity/*`** — per-band raises for the Overview, per-element lanes, and
  bursts (consecutive marks of one trap on one element less than 5 minutes apart are one row with a
  count, via a `LAG`/`SUM` window). Each counts everything inside the window in SQL; each is paged
  or bucketed, never truncated. Measured after: 2 027 marks in 2 h fold into 69 rows.
- **Every filter is a WHERE clause through `_timeline_scope`**, the one construction of "which alarms
  may this principal see" (F35, F38). An element outside the scope answers what a nonexistent one
  answers.
- **A fault that keeps firing is counted as re-reported.** A repeating trap increments an alarm
  rather than raising a new one, so a second cut left no mark and the screen said "nothing was
  raised" during an outage — found in the live pass. `repeated` counts alarms raised before the
  window and seen in it.
- **d3 is gone** from this screen; the lanes are a hand-written strip the DOM harness can read.
