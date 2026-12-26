# 454. Phase 2 begins: the console has two planes, the Broker and the NOC

Release: v0.31.0

- **Decision**: the product is split, in the console and in the tree, into the **Broker** (phase 1 —
  traps in, situations out, the models that decide, the inventory) and the **NOC** (phase 2 —
  working the situations that reach the operations centre, with people and AI agents). A segmented
  `Broker | NOC` switch sits in the top bar (`ui/app/plane.js`); a registry entry carries
  `plane: "noc"`, and the sidebar shows one plane's groups at a time. The plane is the route's, so a
  link lands in its plane and back crosses planes; the switch returns to the last screen seen in a
  plane, held in memory (no browser storage, F2). It narrows what is **offered**, never what is
  **authorised**: `router.resolve` reads no plane. A principal who can reach no NOC screen sees no
  switch. Server side the NOC is a seventh engine domain, `engine/noc/`, importing `crosscutting`
  and the store and nothing in the other six — the broker does not know it exists — with its routes
  in `api/routes/secrets.py` and `api/routes/noc_access.py` and its route map in
  `crosscutting/rbac/noc_map.py`, folded into `ROUTE_PERMISSIONS`/`ROUTE_SCOPE` by `route_map.py`.
- **Reason**: the owner opened phase 2 and asked for the distinction in the header first. The rule
  that kept phase 2 out of the tree (`architecture.md`, "no placeholder anywhere") is kept as it
  was meant: the NOC arrives as one group with one working screen, and nothing unbuilt is
  announced. Phase 2's first open question — where an action executes relative to the store lock —
  gets its first answer here: never on the ingest path, never holding `store.lock` across network
  I/O (`engine/noc/probe.py`).
