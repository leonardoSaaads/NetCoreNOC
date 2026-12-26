# 456. Only custodians hold the vault, only people step up, and the second factor is a stated placeholder

Release: v0.31.0

- **Decision**: capabilities `secrets.read`, `secrets.write`, `secrets.reveal` (editor ceiling),
  `secrets.lease` (viewer ceiling) and `secrets.grants` (admin). **A capability is necessary and
  never sufficient**: every vault route also requires a *custodian* — a person signed in (never a
  token, whatever its role) who is an admin or an editor an admin named (`noc_grant`,
  `api/noc_gate.py`). Reading a secret, changing or deleting one, switching agents on, and naming a
  custodian or an agent take a **step-up** in the same request: username (must be the session's
  own), password, and an authenticator code (`crosscutting/stepup.py`). Switching agents off and
  withdrawing a grant never do — the off switch must always be reachable. A failed step-up is
  audited under the attempted act with `denied` and counts against the sign-in throttle. Creating
  a credential needs custody but no step-up, as the owner specified. The second factor answers
  `not-enrolled` until TOTP enrolment exists; the field is drawn disabled with the sentence why,
  and every audit row records the answer. Vault routes are `unscoped`: the custodian list is their
  boundary, not visibility scoping (`noc_map.py`). Ten audit actions, `noc.*`.
- **Reason**: "only admins and well-selected editors", "password and 2FA to view or modify", "the
  user who created, consulted, and the bot that used the token" in the log. Accepting any six digits
  would be a control that controls nothing, so the placeholder says what it is.
