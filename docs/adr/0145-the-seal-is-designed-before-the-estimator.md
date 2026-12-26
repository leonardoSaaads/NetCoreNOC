# 145. The seal is designed before the estimator, and its unreadability is structural

Release: v0.10.0

- **Decision**: build the seal first, the estimator second — the phase ordering is part of the
  decision. (v0.10.0)
- **Reason**: retrofitting isolation onto an estimator that already holds a store handle is how a
  structural guarantee decays into a convention. Building the seal first means the estimator is
  written against an interface that never offered the sealed ids, so reading them is not a rule it
  must obey but a thing it **cannot express**.
