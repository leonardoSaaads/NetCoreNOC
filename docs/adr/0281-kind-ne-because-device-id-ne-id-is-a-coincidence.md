# 281. `kind='ne'`, because `device.id == ne.id` is a coincidence and not a contract

Release: v0.16.3

- **Decision** (decision 2): `label.kind` gains **`ne`** and loses **`device`**. `0016` migrates
  every `device` row **by address** — `label ⋈ device.id ⋈ ne.ip` — never by id. Every reader joins
  `kind='ne'`, and `POST /api/labels {kind:"device"}` is refused (422) rather than aliased.
- **Reason**: Entities reads `ne` and the console wrote `label(kind='device', target_id=device.id)`,
  so a name written from the graph was invisible on Entities forever. A join fix would work **only
  while the two ids coincide**, and nothing makes them: no foreign key, no shared key, two
  independent `AUTOINCREMENT` sequences, and one migration (`0003`) that preserved ids on a
  backfill. That is F53's shape — a property that holds by accident — and the release that relies
  on it is not the one that breaks.
- **Measured**: `device.id == ne.id` for **25/25** addresses on a populated corpus database, and
  `sqlite_sequence` shows `device` and `ne` both at 25. The coincidence is real; the contract is
  absent. Migrating by address is correct either way.
- **Trade-off accepted**: one breaking request-shape change on a pre-alpha appliance with one
  client, declared in the behaviour-change list. The alternative — accepting `device` as an alias
  for `ne` — keeps two names for one concept, which is the thing being removed.
- **What it also repairs**: `POST /api/labels` already asked `scope.allows_ne(body.id)` about a
  **device** id. Under `kind='ne'` that call is correct by construction rather than by coincidence.
