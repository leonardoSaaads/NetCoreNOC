# 393. "What is happening" counts ACTIVE alarms over time; a Top 10 ranks the assets

Release: v0.23.0

- **The defect**: the chart counted *raises per bucket*. Ten critical alarms raised at once and
  still active drew a spike and then zero — which reads as "resolved". The operator's question is
  how many are active, so that is what is drawn: a sweep over each alarm's interval
  `[first_seen, cleared_at)` gives the count active at the end of each bucket, per band, with the
  census's severity precedence. The last point equals the severity card, by construction.
- Drawn as a stacked area, critical at the bottom; the header states the level *now* and never a
  sum over the window (adding up how many were active at 24 points means nothing).
- **Top 10 assets**: `GET /api/activity/top` ranks elements by alarms active now in the severities
  chosen — Critical, + Major, + Minor, All — each with its trend. The count links to the element's
  timeline, the name to the graph. Ranked in SQL, scoped.
- The Overview is a 12-column grid whose rows are level: no card leaves a hole beside it. The
  situations card moved up and summarises New and Open with the six newest.
