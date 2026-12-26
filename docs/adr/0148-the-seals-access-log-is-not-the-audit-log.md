# 148. The seal's access log is not the audit log

Release: v0.10.0

- **Decision**: a separate table with its own append-only triggers, logging **refusals too**.
  (v0.10.0)
- **Reason**: the audit log records **operator** actions reachable from HTTP; nothing about the seal
  is, and no principal performs it. The two answer different questions: *who touched this appliance*
  versus *how many times has this analysis looked at its own answer*. A log of successful reads
  answers *"how often was the holdout spent"* and not *"how often did somebody try"* — and the
  second is what a reviewer of a four-release tuning loop needs.
