# 64. The admin's recovery capabilities are unremovable — structurally, not by validation

Release: v0.7.0

- **Decision**: a tiny recovery set re-added for the admin role inside the resolver. (v0.7.0)
- **Reason**: it preserves the central invariant *exactly*, because the set is a subset of the admin
  ceiling — a union with a subset cannot leave it. No stored policy, by any path, can produce an
  appliance an admin cannot repair. A validation check would guard only the paths it sits on. The
  set is the *recovery* surface only: governance can still restrict day-to-day authority.
