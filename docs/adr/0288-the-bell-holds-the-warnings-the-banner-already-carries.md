# 288. The bell holds the warnings the banner already carries, and its link is derived

Release: v0.16.4

- **Decision** (decision 1): the navbar gains a bell holding **every** entry of `stats.warnings`
  plus each open ingest gap. The banner above the work area keeps the ingest gap and loses the
  warning strip — one home, not two. A warning links to Settings when its text names a parameter
  the console already knows about; one that names none renders as text with **no link and no
  affordance**.
- **How the link is derived rather than listed**: `parameters.js` already holds `SETTINGS` and
  `RESTART_REQUIRED` — label, key and environment variable — because the Settings screen renders
  them. `warningTarget` asks whether a warning's text contains a parameter's label or its
  environment variable. Add a parameter and its warnings link themselves; delete one and the link
  disappears. A pair table written here would be Appendix B's guard that lists what it checks.
- **Why no link rather than a link to something**: an ingest gap, a crashed background task and a
  stale situation have no setting that resolves them. A control that navigates somewhere unhelpful
  teaches an operator that the bell's links are noise, which costs the three that work.
- **Measured, and it corrects this entry's own first draft.** Predicted two of nine; driven
  against `warningTarget` in a browser with one representative string from every producer
  `runner.py` composes, it is **3 of 10**: the empty allowlist and the missing TLS certificate,
  plus the denied-trap warning, whose repaired F107 wording names the allowlist by label where the
  old one named it by value. The other seven — a crashed background task, the entity cap, a
  storage error, a stale situation, shadow training, degraded capture, a broken audit chain —
  resolve to nothing and render as text. Reported as a fraction rather than as *"linking works"*;
  the seven are the reason the no-link case had to be designed rather than assumed away.
- **Trade-off accepted**: a warning whose wording changes to stop naming its parameter silently
  loses its link. That is a weaker failure than a stale pair table, which keeps a link and points
  it at the wrong place.
