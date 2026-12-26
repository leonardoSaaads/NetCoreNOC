# 47. Provenance by reference: `situation.scorer_config_id`, not a copy of the parameters

Release: v0.6.0

- **Decision**: immutable append-only configuration rows, a one-row active pointer, and the id
  stored on each situation. Rollback re-points and never mutates. (v0.6.0)
- **Reason**: copying the parameters creates a second source of truth that can disagree with the
  table, and deriving *"what was active at time T"* from the audit log is archaeology a
  post-incident review cannot afford to get wrong. A foreign key answers the question by lookup.
