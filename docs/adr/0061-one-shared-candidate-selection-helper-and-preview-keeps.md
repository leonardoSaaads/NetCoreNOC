# 61. One shared candidate-selection helper, and preview keeps its bounds as arguments

Release: v0.7.0

- **Decision**: one selection function; preview's bounds become aliases of the correlator's.
  (v0.7.0)
- **Reason**: two copies with a test proving they agree *today* is the debt being closed. Sharing
  the engine's mutable window and storm accounting instead would drag engine state onto an HTTP path
  for a read-only question. The alias removed the second copy of the numbers, which was the actual
  drift risk.
