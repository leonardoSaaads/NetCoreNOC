# 190. Attribution is exact marginal Shapley, tabulated per cell at registration

Release: v0.14.0

- **What the plan's cost sentence gets wrong**: it says marginal values *"cost eight evaluations"*.
  Against a 256-row background they cost **1 536**, which at up to a hundred pairs per activation is
  tens of milliseconds per trap on the ingest path. The plan is ratified and **is not edited**; the
  discrepancy is carried forward as an opinion for the next release.
- **Decision**: precompute, do not approximate. (v0.14.0)
- **Reason**: approximating changes the registered method to fit an implementation budget — the
  analysis-plan analogue of moving a floor after seeing the data. Precomputing changes nothing about
  the numbers: Shapley is **linear in the model**, and a tree is **constant on the cells its own
  thresholds cut**, so each cell's contributions are computed once and scoring is three binary
  searches.
