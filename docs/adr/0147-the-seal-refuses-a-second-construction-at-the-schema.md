# 147. The seal refuses a second construction at the schema, not at the caller

Release: v0.10.0

- **Decision**: a constant column with `UNIQUE` and a `CHECK`, and a constructor that **inserts
  without checking first**. (v0.10.0)
- **Reason**: check-then-act is a race, and more importantly a rule living in whichever caller
  remembered it. The refusal must hold against a method written next year and against somebody at a
  `sqlite3` prompt, because the failure mode is not an accident: **a seal that can be rebuilt is a
  seal that can be rebuilt *after* seeing a result.** The test re-cuts against a **larger** corpus,
  so a silent re-derivation shows as a changed membership rather than as a no-op.
