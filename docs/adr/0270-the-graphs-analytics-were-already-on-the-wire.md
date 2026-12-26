# 270. The graph's analytics were already on the wire

Release: v0.16.1

- **Decision**: "which elements alarm most" and "which relationships are strongest" are rendered
  from `active_alarms`, `weight` and `n` — three numbers `/api/graph` has served since v0.13.0 —
  computed in the client. **No route was added, and no charting library** (Part VII rules 1 and 2).
- **Reason**: v0.15.2 found `/api/stats` serving eleven keys while the console rendered five, and
  this is the same finding on a different route: the drawing encoded `active_alarms` as a radius
  that **saturates at 24 px** (F77) and `weight` as an opacity, so the screen answered both
  questions in quantities that cannot be read off. The numbers were being thrown away.
- **`n` is shown beside `weight` and that is not decoration**: a pair seen six times can already
  reach an affinity of 0.83 (F61, measured), so a table printing the score alone would present a
  claim from six observations and one from hundreds as the same fact.
- **The graph gains no new gesture kind.** An assertion that two *elements* are unrelated is not in
  `PREREGISTRATION-0.16.0.md` §2's registered map, and inventing one to satisfy decision 1 is what
  Part VII rule 5 forbids. What it gains is that its **existing** gesture — renaming a device,
  `label.write`, double-click only since v0.13.0 — is now a button in a table, so it is reachable
  from a keyboard for the first time on a screen whose own caption said it was not.
- **Measured**: the tables are ordinary DOM, so the harness executes them —
  `tests/test_ui_invariants.py` now asserts both, with a control on an empty graph. The drawing
  itself is still not covered and the file still says so.
