# 458. Agents get a signed, short, bound lease — never a secret

Release: v0.31.0

- **Decision** (`engine/noc/lease.py`, `api/routes/noc_access.py`): agent access is off per
  credential until a custodian switches it on (stepped up). A service token an admin named an
  *agent* may then ask for a lease: a JWT signed HS256 under a subkey of the secrets key, carrying
  the credential's id, reference and version, host, port, kind, access level, the agent's row
  identity, a random id, and 15 minutes of life (60 s–1 h). It carries no secret. The header is
  compared whole (no `none`, no algorithm confusion). The store keeps only a SHA-256 of the lease
  id; changing the credential, switching agents off or withdrawing the agent ends its leases.
  `POST /api/noc/leases/introspect` answers RFC 7662's question to the lease's own agent or a
  custodian (inactive is `200 {"active": false}` with a reason), and every active answer is audited
  as a **use**; at most twenty live leases per agent.
- **Reason**: "agents must never have the passwords, only tokens, like JWT". A lease bound to the
  agent's own bearer token is useless if copied out of a model's context; the secret stays on the
  appliance's side for the executor — the next step, `docs/plans/noc-phase2.md` — to use on the
  agent's behalf.
