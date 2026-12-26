# 191. `scoring.py` splits: the contract moves to `scorer_contract.py`

Release: v0.14.0

- **Decision**: split. (v0.14.0)
- **Reason**: trimming buys one release and pays for it by deleting the reasoning that makes the
  module readable; exempting spends the cohesion escape hatch on a module that has an obvious split
  — no invariant requires the contract and the default implementation to share a file. The
  dependency runs one way and cannot cycle.
