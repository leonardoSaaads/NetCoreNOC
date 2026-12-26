# 405. What decides links: a shipped model by default; the additive formula is opt-in

Release: v0.26.0

- **Decision**: three families can decide, chosen in Settings → Correlation and stored append-only
  in `decider_setting` (0026): the **shipped model** (the default on every appliance, new or
  upgraded), a **site model** (the shipped model adapted to this appliance's labels, #411), and the
  **additive formula** (v0.25.0's four weights and threshold, unchanged, opt-in). A switch needs a
  reason and is audited (`decider.set`); switching to *site* re-derives the paired judgement on the
  server and is refused (409) unless it is `BETTER` — the request names a mode, never a verdict.
- **Fail-safe**: a shipped model that is absent, malformed, or does not match its manifest's
  SHA-256 is refused with the reason; the engine then runs the additive formula as configured (the
  active configuration, else the coded defaults), so every situation still records the
  configuration that formed it, and says why in the bell. Correlation never stops for want of a
  model.
- **What each family gets**: a trained model gets two-stage recall and correlation clustering
  (#418); the formula keeps the 120-second window and connected components, because that is what
  its documentation promises and an operator who opts back into it gets what the page says.
- **Applying a v0.14.0 promotion** (`POST /api/promotion`, `applied`) now also writes `site`: a
  promoted model was fitted on this site's labels, so it is a site model.
- **Reachability is tested**, not asserted: `tests/test_decider.py::
  test_the_additive_formula_is_opt_in_and_still_reachable` is one of Part VIII's injections.
