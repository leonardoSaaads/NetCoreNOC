# 58. Admin is never scoped

Release: v0.7.0

- **Decision**: the exemption is in the resolver, before any policy is read. (v0.7.0)
- **Reason**: this one rule is what makes every fail-closed branch in the release safe. If a
  malformed scope policy could hide elements from an admin, they could not see them, could not
  diagnose why, and would be one bad row from an appliance whose only fix is `sqlite3` on the host.
  Scoping an admin's *view* while leaving their *authority* intact would protect nothing anyway.
