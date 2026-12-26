# 320. The package tree does not move, and the measurement is the argument

Release: v0.17.0

- **Decision** (decision 1): `src/netcorenoc/`'s five layer directories and `engine/`'s six domains
  stay exactly as v0.15.1 left them. #207–#210 are **confirmed, not superseded**.
- **Reason**: the brief asks whether `engine/` *earns* 59 files, and the honest answer is measured
  rather than felt. The cross-domain import graph is a near-DAG: `correlate` is a pure sink
  (28 edges in, 0 out), `operate` and `report` are pure sources (20 and 14 out, 0 in), and the only
  cycle is `dataset ↔ model` at 1 and 2 edges. A folder whose six members form a DAG is six
  boundaries, not one drawer. `store/` is a data layer, not a second domain layer: 23 of its 26
  modules contain SQL and **zero** import `engine` or `api`.
- **Trade-off accepted**: the release spends none of its latitude on the package tree, so a reader
  who expected a redrawn `src/` gets the same tree with better guards. Part VIII decides it —
  *"ambiguity about whether a move is worth it resolves to the named cost. No cost, no move"* — and
  Part VII.7 forbids a rename whose only argument is taste.
- **Also decisive**: prime directive 3 pins the trap path's *contents* by hash, and all five of those
  modules import absolutely. Moving anything they name rewrites their import lines, which changes
  their bytes. So the interiors of `correlate/`, `dataset/`, `operate/` and `ingest/` are closed to
  this release by its own first constraint, and a restructure of `engine/` that skipped them would
  move only `model/`, `evaluation/` and `report/` — the three with no measured cost.
- **Measured**: 129 `.py` under `src/netcorenoc`; `engine/` 59 files / 13 326 lines in six domains;
  15 cross-domain edges, 1 cycle; `store/` 26 modules, 0 upward imports.
