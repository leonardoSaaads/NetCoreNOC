# 53. The stored capability policy is an **intersection** with the ceiling, not a grant table

Release: v0.7.0

- **Decision**: resolved capabilities are `ceiling ∩ policy`; write-time rejection is a usability
  affordance and never the security control. (v0.7.0)
- **Reason**: an intersection cannot exceed its first operand, so an above-ceiling policy row is not
  *rejected* but **inert** — however it got there: a bypassed endpoint, a direct `sqlite3` write, a
  bad migration, a future second write path. That is the difference between *escalation is
  forbidden* and *escalation is impossible*. It also makes the property testable **as a property**,
  over hostile inputs rather than over the inputs a test happens to send.
