# 519. An agent that advises: the supervisor helps Tier 1 and never does its work

Release: v0.31.0

- **Context**: the owner wants a Tier 2 supervisor (a stronger model) above a Tier 1 agent that
  helps it — and never takes the case or does Tier 1's work.
- **Decision**: an agent may be hired to **advise** (`advises`, migration 0051). It is never an
  entry agent (a CHECK and a 400), a case is never routed to it (409), and an escalation climbs past
  it to the next manager or the NOC team, waking it (trigger `escalation`) with a feed event "X was
  asked to advise". Its token is refused, at the perimeter (`api/advisor_gate.py`), every route that
  works a case — take, update, pending, release, resolve, customer update, email, delegate,
  escalate, open — and a lease or a command on a device; those tools are not offered to it (MCP
  `tools/list`, the appliance's own loop). It reads, posts and mentions (#518): its prompt says to
  advise the owner by name, say what to verify before believing a provider or a customer, and say
  nothing when the case is going well. An agent still holding cases cannot become an advisor (409).
