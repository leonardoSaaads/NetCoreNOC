# 62. Per-principal policy is keyed on the principal's identity, not its display name

Release: v0.7.0

- **Decision**: key on the primary key that already exists. (v0.7.0)
- **Reason**: keying on a name silently applies one operator's restriction to an unrelated service
  token that shares it — a cross-principal authorization bug appearing only once somebody picks a
  colliding name. The identity is what session revocation and the audit log already use, so a policy
  row, an audit row and a revocation all name the same thing.
