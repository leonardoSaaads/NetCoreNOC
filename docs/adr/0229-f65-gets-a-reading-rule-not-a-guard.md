# 229. F65 gets a reading rule, not a guard

Release: v0.15.2

- **Decision**: `record.md` gains one sentence — a `netcorenoc.<module>` path in prose that does not
  resolve is a pre-v0.15.1 path, and `git log --follow` resolves it — beside the rule it already
  states for `docs/gates/…`. No guard is added.
- **Reason**: a guard that read module paths out of docstrings would have to be kept green through
  every future move, which is a standing cost paid to fix references that are already resolvable,
  and it would be a second reason to edit a docstring during a refactor. The precedent is one file
  up: the same shape, the same defence, the same answer.
- **Measured**: 50 occurrences (F70), 44 of them in `src/`. Zero are imports — `mypy --strict`
  passes over 214 files.
