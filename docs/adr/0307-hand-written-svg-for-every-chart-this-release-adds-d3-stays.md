# 307. Hand-written SVG for every chart this release adds; d3 stays exactly where it is

Release: v0.16.6

- **Decision** (decision 4): every new chart is hand-written SVG in `app/charts.js`. d3 keeps the
  force graph and the timeline scatter it already draws, and gains nothing.
- **Reason**: the harness substitutes a recording double for d3, so a d3 chart is invisible to every
  assertion in this repository, and `health.js` has proved since v0.16.5 that the alternative works
  — including the part that matters, a gap that breaks the line.
- **Measured**, with two controls in the same rendered document: descendants of `<svg #graph>` =
  **0** and of `<svg #timeline>` = **0**, while that same document carries **21 hand-written
  `<svg>` elements and 42 `<path>`s** from `icons.js`, and `health.js`'s sparkline reports a series
  holding one `null` as **two polyline runs** (`"0.0,21.6 25.0,21.1"`, `"75.0,20.6 100.0,20.2"`).
  The zero is a property of d3, not of the harness.
- **What this closes and what it does not**: the estate map is hand-written, so the Graph screen's
  *second* projection is executed by tests where its first is not. The force drawing is still
  executed by nothing, and that sentence stays in `views/graph.js` and in the report.
