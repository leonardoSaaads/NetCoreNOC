# 328. Superseding #322 — the `eval/` move is withdrawn, because it removes no cost

Release: v0.17.0

- **Decision**: **#322 is superseded.** `eval/corpus_gen.py` and `eval/background_gen.py` stay where
  they are; no `eval/generators/` directory is created. `tools/` is unchanged. #322's reading of what
  `eval/` holds stands; its proposed move does not.
- **Reason**: #322 named the cost as *"the generators write into the corpus the frozen gate is a
  baseline of, in the same directory, with no record"* — and then proposed a directory as the remedy.
  Writing it out made the flaw plain: **moving a generator one level down prevents nothing.**
  `make corpus` would still rewrite `eval/corpus/`, the gate would still be re-measured against a
  changed subject, and the only difference would be the path in the traceback. That is precisely the
  rename Part VII.7 forbids — *no rename whose only argument is taste* — and Part VIII decides it:
  ambiguity about whether a move is worth it resolves to the named cost, and this move's named cost
  survives the move.
- **What replaced it**: #327's corpus digest, which removes the actual cost. The silent regeneration
  is now a red test that names whether the count, the event total or a scenario's bytes moved.
- **Trade-off accepted**: `eval/` still holds four kinds of thing under one name — a gate (harness,
  metrics, baselines), a DSL, two generators and a simulation package — and a reader still has to
  learn that. The honest ranking is that the legibility complaint is real and small, and the
  correctness complaint was the one worth a commit. `eval/README.md` states the four roles, which is
  what the directory split would have communicated at none of its cost.
- **Measured**: the move would have touched `Makefile`, `pyproject.toml`'s `known-local-folder`,
  `tests/test_scoring.py`'s module denylist and five prose references, and changed no guard's verdict
  on any input. Neither generator is imported by anything — both are scripts — so the move had no
  import graph to simplify either.
