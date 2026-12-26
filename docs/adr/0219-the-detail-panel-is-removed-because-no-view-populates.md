# 219. The detail panel is removed, because no view populates it

Release: v0.15.2

- **Decision**: `app/context.js`, the `#context` region, its stylesheet rules and the unused import
  in `situations.js` are deleted. The shell becomes two regions. Rejected: populating it from
  Situations, which would build a second home for facts the expanded card already shows in place.
- **Reason**: the brief's reading is *"it belongs to Situations, and the shell should not render the
  region on views that do not use it."* Measured, **no** view uses it, so that reading reduces to
  not rendering it. `registry.js` states the rule this breaks — *"nothing here is a placeholder"* —
  and a permanently empty third of the screen is one. Removal was chosen over completion because
  nothing in phase 1 has a second thing to say about a selection.
- **Measured**: driven in Chromium as admin, editor and viewer over all 17 views, `#context` carries
  `context-idle` and the text *"Select something to see its detail here."* on **17 of 17** at
  1440 px, at a computed width of 320 px. Expanding a situation card does not change it.
- **Note**: the served surface goes from 90 method/path pairs to **89**, so #211's figure is a
  statement about v0.15.1's tree rather than a standing one. Removing one module is a deliberate
  diff in five places — `routes_static.STATIC_ASSETS`, `declare.UNAUTHENTICATED_PATHS`,
  `ROUTE_ORDER_BASELINE`, `UI_HASHES`/`UI_SIZES`, and the behaviour record — which is the
  deny-by-default machinery working rather than five chores.
