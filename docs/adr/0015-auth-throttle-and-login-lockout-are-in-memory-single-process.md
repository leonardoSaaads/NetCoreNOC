# 15. Auth throttle and login lockout are in-memory, single process

Release: v0.1.0 – v0.4.0

- **Decision**: in memory, matching the existing rate limiter; lockouts still audited durably.
  (v0.2.0)
- **Reason**: a single-node NOC tool restarts rarely, so the reset-on-restart window is acceptable
  and recorded as residual risk. Durable lockout is a roadmap item if this ever runs multi-node.
