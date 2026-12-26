# 535. The schema asks for an identity, the server names nothing, and the catalog describes itself

Release: v0.31.0

- **Context**: two items ADR #534 offered, which the owner chose for this round. `/openapi.json`
  served the whole API's map to a caller the appliance does not know (the ROADMAP's F41 item),
  while `/api/reference` asked for `tokens.manage`; every answer carried `server: uvicorn`. And the
  catalog carried no `COMMENT ON` for its 86 tables. The owner asked that nobody who used the
  schema lose it: a script or generator that downloaded it, the console's link on Service tokens,
  and the agents.
- **Decision**:
  1. **The schema is served at `GET /api/openapi.json`** to any signed-in person or token
     (`self.read`, `unscoped`: the routes' shapes are the same for every caller and name no
     element). The appliance knows every caller of the map it serves; it gains nothing by hiding
     it from a viewer, whose console already calls those routes. Following the FastAPI and OWASP
     guidance, the protection is not the hiding: every route still enforces its own capability.
  2. **Nobody loses it**: `/openapi.json` answers **308** to the new address and serves nothing
     else, so a script that sends its token keeps its URL (a client keeps `Authorization` on a
     same-origin redirect); the console's link opens the new address with the session;
     **`netcorenoc openapi [--output FILE]`** writes the same document with no database, no network
     and no token (`api.app.openapi_document` builds the application from its routes alone), for a
     generator in a customer's build; agents and the MCP endpoint read `app.openapi()` in the
     process and never went through HTTP. The redirect is registered first, as a Starlette `Route`
     with GET and HEAD — where and how FastAPI registered its own — so the route order and the
     route shapes the declaration gate knows do not move; `add_route` is confined to it by a test.
  3. **No `server` header**: uvicorn's `server_header=False`. It told a caller nothing it needs and a
     scanner what to try; `date` stays.
  4. **The catalog describes itself** (migration `0055`): a one-line `COMMENT ON` for every table
     and every function — what a row is and, where it holds, the rule a reader must not miss
     (append-only, one row, sealed at rest). No comment names a secret or a key: every role that
     connects can read them. A test refuses a table or a function without one, or with one longer
     than 120 characters or on several lines; the reasons stay in the migrations.
- **Examined, and left as it is** — the database, read on the lab's data: no duplicate or
  prefix-redundant index; the two tables rewritten most (`varbind_profile`, `meta`) are updated
  100 % in place (HOT), on the fillfactors already set; types are `timestamptz`, identities,
  `jsonb`, no `serial`; of the twenty foreign keys without an index of their own, the only parent
  ever deleted is a vault credential, whose children are one mailbox row per customer, and the
  joins that use the others start from one-row tables. Seventy-eight indexes are unused in the
  lab, which proves nothing about a production year: dropping one needs `pg_stat_user_indexes`
  from a real deployment.
- **Consequences**: `tests/api/test_schema_access.py` (anonymous, each role, a token through the
  redirect, the offline document equal to the served one, the agents' tools, and over a real socket
  no `server` header) and `tests/store/test_catalog_comments.py`, each failing without its change.
  One route and one migration; the served surface, the route baseline, the unscoped count and the
  src and console pins move by those.
