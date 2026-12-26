# 407. The model family: a boosted generalised additive model, in pure Python

Release: v0.26.0

- **Decision**: `engine/model/gam.py` (serving) and `gam_fit.py` (fitting): cyclic gradient boosting
  of per-feature step functions, at most three leaves per step, stochastic row subsampling, and up
  to four pairwise interactions chosen by the FAST heuristic, centred so the intercept carries the
  base rate — the GA²M/EBM construction (Lou, Caruana & Gehrke, KDD 2012; Lou et al., KDD 2013;
  Friedman, *Stochastic gradient boosting*, 2002; InterpretML's EBM). No dependency.
- **Why this family**: its decision is a sum of per-feature lookups, so the explanation of every
  link is **exact** — the terms add up to the logit — not a post-hoc approximation (Part VI.1). It
  serves in a handful of dictionary reads per pair, on the ingest path, with no lock or I/O. A
  tree ensemble of the same accuracy would need an approximate explainer; a neural model would
  need a dependency and would still need one.
- **Kind**: `gam` in `model_version.KIND_GAM`, beside the v0.14.0 kinds, which stay loadable.
