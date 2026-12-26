# 161. The parameters are a canonical JSON document with a per-kind validator, not typed columns

Release: v0.11.0

- **Decision**: one document column, one hash, one validator per kind. (v0.11.0)
- **Reason for rejecting typed columns**: **one migration per scorer kind, forever** — a schema
  requiring a migration to learn a new kind has put the release cadence inside the database.
- **Reason for rejecting "the fail-safe wrapper will catch it", the part a build gets wrong**: the
  wrapper catches an **exception at score time**, not a **parameter set that scores without raising
  and destroys grouping** — an all-zero weight vector raises nothing, returns a finite score and a
  full term breakdown, and gives every pair the identical logit while every guard stays green. **A
  payload validator without degeneracy rules is a type check wearing a safety check's name.** The
  document is **not** a plugin surface: no adapter column, no registry, no entry point.
