# 511. A broker is removed after a step-up, and kept as removed

Release: v0.31.0

- **Context**: removing an empty broker answered "internal error". As soon as a broker exists its
  lane appends its decider's mode and its league's decisions, and those tables are append-only: the
  broker's row could not be deleted under them. The owner also asked that removing a broker, and
  issuing a proxy a new token, ask first and then for the password and the authenticator code.
- **Decision**: a broker that never received anything — no element, situation or window — is
  **removed**, not deleted (migration **0051**): its row stays, switched off, with who removed it
  and when; nothing lists or routes to it, its proxy's token is replaced by a digest nobody holds,
  and its name, slug and port are unique among the brokers that exist only, so they are free
  again. A broker with history is switched off instead, as before; its page says what it holds.
- **Decision (step-up)**: `POST /api/brokers/{id}/delete` and `POST /api/brokers/{id}/token` take
  the person's username, password and current authenticator code (`api/stepup_gate.py`, split from
  the vault's gate for both planes); a refusal is audited before it is answered. The console asks
  the question in plain words first, then the step-up (`brokeradmin.js`). Both stay `brokers.write`,
  which a limited admin does not hold (#508).
