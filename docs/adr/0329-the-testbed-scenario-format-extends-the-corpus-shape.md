# 329. The testbed scenario format extends the corpus shape and cannot carry truth

Release: v0.17.0

- **Decision** (decision 9): a new format in `testbed/scenarios/*.json`, reusing the corpus's event
  shape (`source`/`trap_oid`/`varbinds`) and adding three things: `hosts` (named NEs with an address,
  an IANA PEN and the ONUs behind them), `phases` instead of one flat timeline, and `per_onu` fan-out.
  The loader **refuses a `truth` key at any depth**.
- **Reason**: the existing DSL (`eval/scenario_dsl.py`) and the corpus JSON each answer a different
  question — a declarative simulator for `tests/test_operation.py`, and a *labelled* gate input. The
  lab needs neither: it needs a timeline an operator can interrupt, which is what `phases` are, and it
  must never produce a label, which is what the refusal is. Extending the corpus shape rather than the
  DSL keeps `trap_replay.encode_trap` as the one PDU encoder in the repository.
- **What replacing the DSL would have cost**: `eval/scenario_dsl.py` is driven by two test modules and
  `make sim`; folding the lab into it would have put an operator-triggered phase machine inside a
  module whose callers want a deterministic offline replay, and coupled the lab's evolution to a gate.
- **Why the refusal is stronger than a check**: making truth *unrepresentable* beats checking that it
  does not leak. The walk is recursive because `eval/corpus/*.json` keeps `truth` **inside each
  event**, so a top-level check would accept a fully labelled corpus file copied into the lab.
- **Trade-off accepted**: two scenario formats now exist in the repository. That is the honest cost of
  the boundary — one format that could carry truth and be pointed at a live appliance is the thing
  `PREREGISTRATION-0.10.0.md` §6 forbids.
- **Measured**: `pon_fiber_cut.json` resolves to 19 cut events over two hosts and 12 repair events;
  two loads are identical; `scenario.load(eval/corpus/fiber_cut.json)` raises verbatim.
