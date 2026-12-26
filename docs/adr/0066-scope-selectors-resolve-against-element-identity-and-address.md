# 66. Scope selectors resolve against element identity and address only, never operator-writable data

Release: v0.7.1

- **Decision**: remove operator-writable labels from the authorization decision entirely. (v0.7.1,
  F35)
- **Reason**: guarding the one write path that reaches editor-writable data leaves the escalation
  reachable by a future second path, and nothing would fail a test when it opened. Removing the
  input makes it **unexpressible**. The cost is real and stated: a label glob in an existing policy
  now matches by address or not at all.
