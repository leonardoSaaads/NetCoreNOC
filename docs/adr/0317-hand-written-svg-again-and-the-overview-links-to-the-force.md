# 317. Hand-written SVG again, and the Overview links to the force graph rather than embedding it

Release: v0.16.7

- **Decision** (decisions 3 and 5): everything this release draws is **hand-written**, reusing
  `app/charts.js`'s three types. **No topology projection is added to the Overview**; the estate map
  keeps *"where"* and gains a visible link to the Graph screen, which owns the force scene.
- **Reason for the link rather than a second projection**: #310 already put a deterministic
  projection on the Overview because the force graph cannot compare two elements. Adding a third
  drawing of the same two tables would answer no question the first two do not — and the d3 scene is
  invisible to every assertion in this repository, because `tests/domharness/env.mjs` substitutes a
  recording double for d3. Embedding it would double the untested surface to say something already
  said.
- **Measured**, on the three-scenario estate: `edge` holds **1** row of `kind='device'` and its
  weight is **0.0**, so `graph_snapshot`'s `min_edge_n` filter returns **zero** edges. A topology on
  the Overview would draw **two unconnected circles**. The class-level graph has 23 edges, but class
  co-occurrence is not network topology and labelling it as one would be the untrue chart this
  release exists to avoid.
- **Trade-off accepted**: an operator who wants topology takes one click. The link is in the
  estate map's own caption, where the question is asked.
