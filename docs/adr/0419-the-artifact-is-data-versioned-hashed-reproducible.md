# 419. The artifact is data, versioned, hashed, reproducible and bounded

Release: v0.26.0

- **Format**: `linkmodel.json` (`netcorenoc.gam/1`) — features by name, bin edges, per-bin
  scores, intercept, threshold, grouping biases. `gam.validate` checks exact keys, finite numbers,
  strictly increasing edges, only features this build serves, at most 64 bins a shape, at most 8
  interactions of at most 16 × 16 bins, every score within ±25 (no hard switch), and 256 KiB,
  before a scorer exists. No `pickle`, no `eval`, no import, no field that names
  code: a customer can replace the file, and this appliance holds credentials.
- **Manifest**: `linkmodel.manifest.json` — the document's SHA-256 (checked at load: integrity,
  not security), dataset digest, seed, commit, command, every trial, the ablation, the final fit's
  traces, every held-out number with its interval and n, the quality bar and its verdict, and the
  benchmark pairs. The console shows its provenance.
- **Reproducible**: `make train` from the same commit and seed writes a byte-identical document
  (a test re-fits with the same seed and compares hashes; a different seed changes it).
