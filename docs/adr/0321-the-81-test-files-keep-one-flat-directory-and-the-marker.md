# 321. The 81 test files keep one flat directory, and the marker stays at one

Release: v0.17.0

- **Decision** (decision 2): no test directories, no new markers, no en-masse rename. A contributor
  adds `tests/test_<subject>.py` beside the rest, and `dom` remains the only marker.
- **Reason**: the cost of the flat layout was looked for and not found. What a newcomer actually
  needs is *"where is the fibre cut?"*, and `tests/` answers that by filename already —
  `test_correlate.py`, `test_receiver.py`, `test_scenarios.py`. Splitting into `unit/`,
  `integration/` and `ui/` would rewrite 57 of 81 paths that are named as text somewhere in this
  repository, against no defect anyone can point at. A restructure whose benefit is symmetry and
  whose cost is 57 rewritten references is the trade the maintainer refused.
- **Trade-off accepted**: `tests/test_ui_invariants.py` is 4 048 lines and the 400-line module guard
  covers `src/` and `ui/` but not `tests/`. That is a real gap and it is **F118**, not a move: a
  guard extended to test files would go red on 9 files today, which is a decision with an owner
  rather than something to bury in a restructure (directive 12).
- **Measured**: 81 `test_*.py`, 89 `.py`, 38 792 lines, one marker, 74 DOM tests executed; 57 of the
  81 named as text somewhere, but every one of those in prose, a citation or a `-k` selector, and
  none in a guard that would silently stop guarding.
