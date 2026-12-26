# 247. The situation detail carries the threshold its links had to clear

Release: v0.15.3 · F84

- **Decision**: `GET /api/situations/{sid}` returns `threshold`, read from the scorer configuration
  the situation names in `scorer_config_id` — **not** from the active one — and `None` when that
  row is gone. No new route; the same additive shape as #240 and #241.
- **Reason**: the console has been passing `detail.threshold` to "Why these were grouped" since
  v0.13.0 and the route has never sent it, so the sentence *"every pair scored above the link
  threshold of X"* has always printed without the X. A score with nothing to compare it against is
  not a decomposition that can be checked, which is the whole of principle 2 — and the margin over
  the threshold is the number #245's summary is built on, so the redesign would have shipped with
  its best figure permanently absent. Reading the situation's OWN configuration rather than the
  active one matters because an admin may have retuned or rolled back since: the threshold this
  grouping cleared is a fact about when it was decided.
- **Measured**: `curl /api/situations/1` on a live appliance returned nineteen keys and no
  `threshold`; the console rendered "the threshold was not reported". Found by looking at the
  screen, not by reading the route — the old copy degraded to a grammatical sentence with the
  number missing, so nothing looked wrong.
