# 265. The situation card is a `views/parts/` module; the screen is the list

Release: v0.16.1

- **Decision**: `SituationCard`, `Detail` and `situationName` move from `views/situations.js` to
  `views/parts/card.js`. The screen keeps the list, the three tabs and the search box.
- **Reason**: the server-side search took `situations.js` to 411 lines and 20 224 bytes, over the
  400-line rule *and* over the module-graph guard's ceiling (a third of the 52 738-byte file
  v0.13.0 replaced). The honest repair to a module that is over budget is not to write less prose
  in it — it is to notice it had been two things for a while. The seam is the one the file already
  had: one half **finds** a situation, the other **judges** one. `views/parts/members.js` was cut
  out of the same file for the same reason a release earlier (#239's seam, applied again).
- **Trade-off**: one more static asset — the allowlist, the route-order baseline, the hash table,
  the size table and four lines of the behaviour record all move with it. Accepted: that ripple is
  the cost of the guard being real, and it is the same ripple `members.js` paid.
- **Measured**: 411 lines / 20 224 bytes → 213 / 10 465 and 234 / 11 473. Both halves under both
  ceilings, and no module in the console is now the old single file renamed.
