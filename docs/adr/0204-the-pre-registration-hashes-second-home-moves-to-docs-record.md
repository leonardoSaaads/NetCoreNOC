# 204. The pre-registration hashes' second home moves to `docs/record.md`

Release: v0.15.0

- **Decision**: the second home becomes `docs/record.md`. The four hashes are **copied, not
  recomputed** — from
  `docs/gates/{v0.9.0-phase-1,v0.10.0-phase-0,v0.11.0-phase-0,v0.14.0-phase-0}.md` at `3ecf237`, and
  each entry names the commit and the file it came from.
- **Reason**: the two-sided discipline is what the guard is for — one hash alone could be edited
  quietly in the same commit as the plan, two in different files make that an obviously deliberate
  diff. The discipline survives the move; only the second file changes.
