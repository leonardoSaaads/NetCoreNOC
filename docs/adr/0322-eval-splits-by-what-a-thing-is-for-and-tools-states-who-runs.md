# 322. `eval/` splits by *what a thing is for*, and `tools/` states who runs it

Release: v0.17.0

- **Decision** (decision 3): `eval/` keeps its name and its harness, and the generators move under
  `eval/generators/`; the corpus stays at `eval/corpus/`. `tools/evidence/` — six per-release scripts
  — moves to `tools/evidence/` unchanged, and `tools/` gains a README stating which of its scripts an
  operator runs and which a release runs.
- **Reason**: the measured cost is a loaded gun, not an aesthetic. `eval/corpus/` is the subject the
  frozen gate is a baseline *of*, and `eval/corpus_gen.py` **writes into it** — `make corpus`
  regenerates the corpus that `make eval` gates on, in the same directory, with no record. Putting
  the generators one level down does not by itself prevent that; #324's re-baseline log is what makes
  the re-cut auditable, and the directory split is what makes the two roles legible to a reader.
- **Trade-off accepted**: `eval/` still holds three kinds of thing (a gate, a DSL, a simulation
  package). Splitting it into three top-level directories was rejected because `tests/test_structure.py`
  pins the top-level tree and `eval/simulation/` is imported by `tests/test_simulation.py` and
  `test_operation.py` by bare module name through `known-local-folder` — a top-level move would
  rewrite that isort configuration for no measured defect.
- **Measured**: `eval/` 3 068 lines across 12 modules plus 10 corpus scenarios (3 159 events) and one
  baseline; `tools/` 2 113 lines across 10 scripts, 4 operator-facing and 6 release-facing.
