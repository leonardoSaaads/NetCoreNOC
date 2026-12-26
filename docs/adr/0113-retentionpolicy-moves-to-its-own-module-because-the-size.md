# 113. `RetentionPolicy` moves to its own module, because the size guard required it

Release: v0.8.1

- **Decision**: a new module; every name re-exported, so **no import site anywhere else changed**.
  (v0.8.1)
- **Reason**: cutting the reasoning to fit is what #108 rejected, and the reasoning being cut is
  what a reviewer of a data-destroying policy most needs. The allowlist must stay empty and this is
  not debt. Raising a second ceiling in two releases is how a ratchet becomes a comment. The seam is
  real: a retention policy participates in no capture decision; it is passed *to* one.
