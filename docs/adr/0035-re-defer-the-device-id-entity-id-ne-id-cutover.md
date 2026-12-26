# 35. Re-defer the `device_id` → `entity_id`/`ne_id` cutover

Release: v0.1.0 – v0.4.0

- **Decision**: not in v0.4.0; recorded in the roadmap rather than left silently half-done. (v0.4.0)
- **Reason**: a hardening release, and the cutover is behaviour-adjacent churn on the hottest path
  with no safety benefit. Still open.
