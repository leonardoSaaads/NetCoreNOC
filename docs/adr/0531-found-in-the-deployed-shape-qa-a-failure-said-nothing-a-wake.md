# 531. Found in the deployed-shape QA: a failure said nothing, a wake crossed customers, a host became one element

Release: v0.31.0

- **Context**: a QA pass in the shape the appliance ships — Compose, two database roles, two
  customers' networks each behind its own broker, a viewer limited to one customer and an editor
  limited to the other, agents on Google AI Studio — driven in a real browser and against every
  `GET` of the API as each account. Isolation held on 28 screens and every read. Six defects did not:
  1. **A refusal rendered as nothing** (F159). 36 screens showed `error.detail || error.message`. A
     FastAPI validation failure's `detail` is a **list of objects**, and Preact drops an object
     child, so *Change password* with an empty field, among others, answered with an empty red
     line. F149's fix (`readableDetail`) had been applied to one screen;
  2. **Learning failed for someone limited to one broker**: one visible broker draws the
     one-network screen, which asked for the Default broker's models — a broker that person cannot
     read;
  3. **Waking an agent on a case crossed customers** (F160). `POST /api/noc/agents/{id}/invoke`
     took a `situation_id` and never checked it against the caller's customers, nor against the
     agent's (`assign` checks both, #515): an editor limited to Vivo woke an agent on a Claro case,
     and the agent read it;
  4. **An agent's webhook could name a metadata service**: `169.254.169.254` or `[fe80::1]` was
     accepted, a server-side request to the cloud's credentials endpoint;
  5. **A host's devices became one element** (F161). Docker's port proxy gives every UDP datagram
     sent from the machine it runs on the bridge's gateway as its source, so 40 simulated routers
     were one element, `172.18.0.1`, and correlation had nothing to tell apart — silently;
  6. ***Assign a case* said there was nothing to assign** while three cases were open, pending a
     carrier: it read the queue and the worked cases, and the server hands a pending one over too.
- **Decision**:
  1. one function words a failure, `api.js::failureText(error, fallback)`, and no screen reads
     `.detail` itself; a test fails on a module that does;
  2. the one-network screen asks for the broker the person sees (`modelsBroker()`);
  3. `invoke` checks the case against the caller's scope — **400 `no such case`**, the same answer
     as for a case that does not exist — and refuses an agent that does not serve the case's
     customer at **409**, as `assign` does. A test walks **every route** whose body carries a case
     (`situation_id`, `from_situation_id`, `to_situation_id`) and fails on one whose handler calls
     none of the scope checks; `/api/noc/exec` is exempt, its lease bounding it;
  4. a webhook is never a link-local address, as it is never multicast;
  5. a broker that receives on its own port and has an element at the container's gateway says so,
     to whoever reads every broker: *Traps arrive from `172.18.0.1`, this container's gateway …
     Send them from another machine, or through a proxy* (`source_rewritten`). Nothing is merged
     or rewritten back — the appliance cannot know the true source;
  6. *Assign a case* lists every live case (`view=live`).
- **Consequences**: each defect has a test that fails without its change. Not changed, and offered
  to the owner: `/openapi.json` is public (F41, deliberate); the `server: uvicorn` header; an editor
  limited to some customers may pause or wake an agent that serves every customer (#515 allows it);
  a body is validated before the caller's role is (422 before 403); and the API's shape — 229
  operations, no version prefix, two styles of delete (`DELETE` and `POST …/delete`), 139 of 140
  mutations documenting only 200 and 422, and the scope checks repeated in 15 modules, which is how
  `invoke` came to lack one. A single scope dependency is the remedy for the last.
