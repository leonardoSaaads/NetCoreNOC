# 43. The three configurability surfaces are resequenced across three releases

Release: v0.6.0

- **Decision**: v0.6.0 builds **only** the scoring seam; RBAC and scoping go to v0.7.0, customer
  models to what is now v0.16.0. (v0.6.0)
- **Reason**: three different risk profiles must not share a release. Scoring changes the *engine*
  and is gated by exact parity — a gate that only means something when nothing else can move a
  number. RBAC changes the *security perimeter*, where the failure is silent escalation. Customer
  models add a *new dependency and a new trust surface*. Reviewing them separately is the only way
  each review can be honest.
