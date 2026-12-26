# 465. The NOC's agents: an organization of AI agents, each with its own key

Release: v0.31.0

- **Decision** (`engine/noc/agents.py`, `store/noc_agents.py`, `api/routes/agents.py`,
  `api/agent_hire.py`, migration `0037`): Paperclip's "company" is the NOC. An agent has a name, a
  role (head, supervisor, project manager, engineer, specialist, analyst), a title, an icon, a tier
  (1-4), a manager (`reports_to`; none means the NOC team — the people — at the top), what it is
  good at, its instructions, its adapter and its limits (heartbeat, escalation time, run time,
  monthly budget). The organization is a forest: a manager below the agent is refused as a loop;
  terminating one moves its reports up. **Its identity is a service token**, role `editor`, named as
  the agent so every act is recorded under its name, granted `agent` (the grant that lets it lease
  and use credentials). The key is shown once to the admin when the agent runs elsewhere; for the
  `claude` adapter the appliance keeps it sealed and never shows it; a `webhook` agent also gets a
  signing key, shown once and kept sealed. A new key retires the old token (revoked, leases ended).
  **A paused agent's key opens nothing** until a person resumes it — a kill switch that left the
  agent free to act would not be one. Capabilities: `agents.read` and `agents.run` (wake, pause,
  resume — a caller that is an agent only on the agents below it) are the NOC's, `agents.manage`
  (hire, change, terminate, key) an admin's. `playbooks.*` becomes `editor`, and writing or
  switching on a playbook also needs the agent grant or `secrets.grants` — a playbook uses
  credentials the way a lease does.
- **Reason**: the owner's design (Paperclip): a NOC organization with supervisors, project managers
  and engineers, each agent with its own page; the owner's choices that the organization holds only
  agents, with the people at the top, and that agents are run both elsewhere and by the appliance.
  An agent is a caller like any other, so nothing about it needs a second authorization path.
