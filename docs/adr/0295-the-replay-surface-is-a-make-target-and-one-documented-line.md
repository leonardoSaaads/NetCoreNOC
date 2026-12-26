# 295. The replay surface is a make target and one documented line

Release: v0.16.4

- **Decision** (decision 8): `make replay` gains a `SCENARIO` variable defaulting to `fiber_cut`,
  `make replay-list` prints what is available, and `docs/operate.md` carries the one-liner. No
  harness, no scenario DSL wrapper, no container.
- **Reason**: `make replay` already existed and was pinned to one fixture, so an operator who wanted
  a different scenario had to know `eval/corpus/` exists, that its files are JSON, and that
  `tools/trap_replay.py` takes a path. The gap the maintainer named is knowing the tree, and a
  variable plus a listing target closes exactly that.
- **Why not more**: `eval/scenario_dsl.py` and `tests/test_operation.py` already exist and the ask
  is ergonomics. Part VII rule 4 forbids the framework, and a wrapper around two tools that already
  work would be a third thing to keep in step with both.
- **Measured**: ten corpus scenarios and three DSL scenarios are reachable today; before this
  change one of the thirteen had a make target.
