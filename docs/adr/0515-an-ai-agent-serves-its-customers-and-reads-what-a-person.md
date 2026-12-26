# 515. An AI agent serves its customers, and reads what a person released

Release: v0.31.0

- **Context**: telecom regulation and demanding customers ask that an AI agent never see another
  provider, and see of its own customer only what it needs.
- **Decision (customers)**: an agent is hired for every customer or only some. Its customers are kept
  in its row, which routing reads — a case goes only to an agent serving its customer, on the way in,
  up the chain and by hand — and as its token's `org:` entry in the visibility policy, which every
  route it calls already enforces, written in the same transaction (`api/agent_scope.py`).
- **Decision (release)**: a customer's contacts, documents and circuits are each **closed to agents**
  until a person working cases opens that item (`POST /api/noc/customers/{id}/release`, audited
  `noc.customer.release`); closed, the item does not exist for an agent. An agent can never open one.
  What existed before migration 0051 starts closed: privacy is the default.
- **The hire form** keeps a summary of the agent beside it, filling the right of a wide screen.
