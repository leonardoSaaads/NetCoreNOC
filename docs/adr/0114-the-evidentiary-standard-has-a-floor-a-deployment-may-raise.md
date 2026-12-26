# 114. The evidentiary standard has a floor a deployment may raise and can never lower

Release: v0.9.0

- **Decision**: floors resolve as `max(project floor, deployment policy)`, absent by default.
  (v0.9.0)
- **Reason**: **the asymmetry is the whole argument** — *softening admits a bad model; hardening
  rejects a good one.* A rejected good model costs a release; an admitted bad one costs the
  operator's trust in every grouping the product makes afterwards, and no later fix recovers it. So
  the monotone direction is toward evidence, always. This is `ceiling ∩ granted` applied to evidence
  instead of authority.
