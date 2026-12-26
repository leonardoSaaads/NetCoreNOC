# 242. `administration.py` — who may administer this appliance, in one module

Release: v0.15.3

- **Decision**: split `crosscutting/administration.py` out of `auth.py`: the bootstrap, the recovery
  naming, and `would_remove_last_admin`. Not re-exported from `auth` — call sites import the concern
  they are using. `auth.py` keeps scrypt, the policy, the throttle, `Principal`, sessions, tokens
  and the login flow.
- **Reason**: the size guard fired at **409 lines** against a 400 ceiling, and `DEBT_ALLOWLIST` is
  empty and stays empty (prime directive 10) — so the choice was to split or to argue for an
  exemption, and there was no invariant to cite for one. The seam is the concept this release
  created rather than an arbitrary cut: the bootstrap and the invariant are each other's
  counterweight (one makes the lost state unreachable through the product, the other makes it
  survivable when something outside the product creates it), and reading either alone leaves the
  reasoning half-stated. A re-export in the `rbac/` style was rejected because the dependency runs
  the other way — `administration` needs `auth.hash_password` — so it would be an import cycle.
- **Measured**: `auth.py` 409 → 275 body lines, `administration.py` 118. The move is 9 files' import
  lines and no behaviour: the record's only auth diffs are the two response shapes #240 and #241
  name. `BOOTSTRAP_PASSWORD_CHARS` moved with it, because its name says which module owns it.
