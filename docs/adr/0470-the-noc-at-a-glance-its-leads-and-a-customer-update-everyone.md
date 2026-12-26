# 470. The NOC at a glance, its leads, and a customer update everyone working keeps

Release: v0.31.0

- **Decision** (`engine/noc/overview.py`, `store/noc_overview.py`, `api/routes/noc_overview.py`,
  `api/noc_gate.py`, `api/routes/noc_access.py`, migration 0038, `ui/app/views/nocoverview.js`):
  **Overview** is the NOC plane's first screen — the live cases counted as **Queue**, **Working**
  and **Pending**, each split by tier (the agents' Tier 1-4, or the NOC team), by priority and by
  holder, with the takes running late; a tile opens the cases it counts. Who holds what is named
  only to a reader who may see people. The case list narrows by priority (severity chips) and by
  tier, in the address, and shows the holder's photo. **The customer update is everyone's who works
  cases** — kept current as facts arrive, not only by its owner; setting a case pending with no next
  update ahead takes the cadence for its priority; **Send customer update** is in place and sends
  nothing yet (it says so). **Leads**: the KPIs and the playbooks are an admin's, an editor an admin
  named a lead (`noc_grant.role = 'lead'`, a person, never a token) or an agent's;
  `GET /api/noc/access` says which grants the caller holds, and the sidebar offers a lead's screens
  to leads only — every route still decides on its own.
- **Reason**: the owner asked to see what waits, what is worked and what is pending, by tier and
  priority; to filter the queue by severity; and to keep the measures and the playbooks to admins
  and chosen editors.
