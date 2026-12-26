# 496. A broker's screens read that network alone; a person may be limited to brokers

Release: v0.31.0

- **Decision** (`api/broker_view.py`, `crosscutting/shaping/scope.py:within`): `broker_id` on
  `/api/stats`, `/graph`, `/situations`, `/timeline`, `/entities`, `/inventory`, `/events`,
  `/activity/*` and the maintenance list narrows the caller's scope to that broker's elements — a
  **view, never a grant**: what is kept is what the principal could already see, through the same
  predicate every read already applies. The map filters by element id, never by address (two
  brokers may reuse one), and its edges are the broker's own.
- **Decision**: the visibility selector **`broker:<id>`** names every element of a broker, beside
  `ne:`, addresses, CIDRs and globs; an address selector matches that address in every broker. Its
  input stays admin-written (F35): only an admin creates a broker or moves an element. `GET
  /api/brokers` is scoped: a person limited to some brokers is shown those, counted over their own
  elements.
- **Decision** (maintenance): the list stays general, with a broker filter (the windows for it and
  the windows over its elements); a window may be created **for a broker**, and then covers that
  network's hosts only (a 422 names an element of another).
- **Reason**: Grafana's "All" variable over one set of panels, and a person's view as narrow as
  their customer's networks.
