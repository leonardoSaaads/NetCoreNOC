# 55. A malformed **capability** policy falls back to the ceiling; a malformed **scope** policy denies

Release: v0.7.0

- **Decision**: fail-open for capabilities, fail-closed for scope, with a warning and an audit row
  in both directions. (v0.7.0)
- **Reason**: failing closed on capabilities is a denial of service with no recovery path — the
  admin cannot reach the write capability to repair the policy that locked them out. Failing open on
  scope is a disclosure bug. Safe in both directions **only because admin is never scoped** (#58).
  The capability fallback is the shipped compiled baseline: the strictest state that is also
  recoverable.
