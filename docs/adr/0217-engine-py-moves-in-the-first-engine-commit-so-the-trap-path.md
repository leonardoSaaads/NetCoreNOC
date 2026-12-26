# 217. `engine.py` moves in the first `engine/` commit, so the trap path cannot be last

Release: v0.15.1

- **Decision**: the move order is `crosscutting/`, `engine/operate/`, `engine/report/`,
  `engine/evaluation/`, `engine/model/`, `engine/dataset/`, `engine/correlate/`, `ingest/` — not
  the risk order the brief specifies, which puts every trap-path module last. (v0.15.1)
- **Reason**: **a package and a module of the same name cannot coexist.** The moment
  `src/netcorenoc/engine/` acquires an `__init__.py`, `import netcorenoc.engine` resolves to the
  package and `engine.py` becomes unreachable — so it moves in whichever commit creates `engine/`,
  and `operate/` is that commit. A namespace package does not help: `netcorenoc.engine` would
  resolve to the module and `netcorenoc.engine.report` to nothing.
- **What actually protects the trap path is the pin, not the ordering**: `TRAP_PATH_HASHES` moves
  with each file in the same commit, and its five values are unchanged for the whole release. The
  brief's ordering is a proxy for that discipline; where the two conflict, the discipline wins.
- **Measured**: three of the five pinned modules — `capture`, `correlate`, `learn` — still move in
  the last three commits. `engine` moves second and `receiver` last.
