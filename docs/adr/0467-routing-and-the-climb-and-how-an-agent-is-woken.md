# 467. Routing and the climb, and how an agent is woken

Release: v0.31.0

- **Decision** (`engine/noc/agent_loop.py`, `engine/noc/routing.py`, `engine/noc/webhook.py`,
  `api/agent_runtime.py`, `api/routes/case_agents.py`): a queued case with no agent goes to the
  **entry agent** with the fewest live cases, at Tier 1; it is routed, not taken — the take clock
  runs until the agent takes it. A case not concluded within its agent's escalation time **climbs**
  to the nearest working manager at the next tier (the handbook's With NOC Tier 2-4; Table 4.1:
  every 30 minutes for critical, Tier 4 by the 90th minute; major every hour, minor every two), and
  past the top to the NOC team — a case an agent had taken goes back to the queue for a person, a
  new cycle (`escalated`). A case a person took does not climb. A person routes a case nobody has or
  their own (`cases.manage` any); an agent delegates only its own cases, only to agents below it,
  and escalates its own. **How an agent is woken**: `webhook` — a POST signed with HMAC-SHA256 over
  the timestamp and the body (`X-NetCoreNOC-Signature`), carrying why, the case and where to work,
  never a credential; the run stays open until the agent reports it finished (`POST
  /api/noc/runs/{id}/finish`) or its time runs out. `claude` — the appliance runs the agent through
  the Anthropic API with the official SDK (the optional `agents` extra): the agent's instructions
  and the NOC's rules as the system prompt, its MCP tools as tools, each called in process with its
  own key; `claude-opus-5-5` by default, adaptive thinking at the agent's effort, the server-side
  refusal fallback on, the prompt cached; the API key is a vault credential a custodian let agents
  use; the run records each step, its summary and its cost, and the agent is paused when its monthly
  budget is spent. `external` — never woken. Heartbeats wake idle agents on a timer; wake-ups for an
  agent already queued are merged; a run past its limit ends `timed_out`.
- **Reason**: the owner's choices: both adapters, and routing with escalation through the hierarchy;
  the handbook's escalation reminders are what the hierarchy is for. A signed wake-up that carries
  no credential lets an agent anywhere be woken without the appliance ever sending a key.
