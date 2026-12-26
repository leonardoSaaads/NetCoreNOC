# 296. The allowlist warning names how many entries, not which

Release: v0.16.4 · F107

- **Decision**: `receiver_warnings` says *"the trap allowlist (N entr(y|ies))"* instead of
  interpolating the allowlist, and points at Settings, where an admin who may act on it reads the
  value. The text is otherwise unchanged and the warning still fires on the same condition.
- **Reason**: `stats.read` is a **viewer** capability and the warning list passes through no
  shaping, so the estate's management prefixes reached every reader whose graph is coarsened to
  `/24` in the same session. F9 records that the allowlist reveals security posture and #227 already
  settled the identical question for the boot banner — *"a count answers 'did it load what I set'
  without publishing the estate's addressing"*. The same sentence decides this.
- **Why not shape the warning instead**: `coarsen_situation_name` is whitespace-token-wise and an
  allowlist is one comma-joined token; making the coarsener comma-aware would widen a rule that
  every other caller relies on being narrow. Removing what should never have been published is
  smaller than teaching a coarsener a new grammar.
- **Measured**: viewer receives `graph ip: 127.0.0.0/24` and, before the change, the literal
  `10.20.30.0/24,192.168.77.5` in `stats.warnings` of the same session. **Control**: with
  `denied = 0` the string is absent, so it is the warning and not the coarsener.
- **Not fixed here**: the stale-situation count is computed over the whole estate and reaches a
  scoped viewer unchanged — F32's oracle through the same unshaped key. It is a per-scope count
  taken where the sweep runs, which is engine work; **F107**, open.
