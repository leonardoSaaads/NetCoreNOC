# 118. Training runs in the maintenance loop, because no unlocked slow-loop point existed

Release: v0.9.0

- **Decision**: reuse the existing periodic loop; take the lock only to read the rows and to write
  the result, never for the fit. (v0.9.0)
- **Reason**: fitting under the store lock is forbidden — it is the *same* lock object the batch
  commit takes, so a two-second fit is a two-second ingestion stall. A separate task is a third
  supervisor entry and a second cadence for work that is already periodic. The maintenance loop is
  the *only* place in the periodic path where the lock is provably not held — a property a reviewer
  checks by reading twelve lines rather than by tracing a scheduler.
