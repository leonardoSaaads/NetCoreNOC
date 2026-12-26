# 80. `ROUTE_SCOPE` is descriptive now and enforcing later

Release: v0.7.2

- **Decision**: one entry per non-public route with a justification on every `unscoped`, and
  `admin_only` asserted at import against the permission map so it is derived rather than a second
  authority. (v0.7.2)
- **Reason**: injecting the check changes control flow, and control flow is behaviour — in a release
  whose entire value is that behaviour did not change, that one decision would make every other gate
  unfalsifiable. Declare now, prove the declaration, enforce later. Still descriptive.
