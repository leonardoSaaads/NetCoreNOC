# 155. `agreement.py` is split rather than exempted, and the seam a finding created

Release: v0.10.1

- **Decision**: split into what is measured over a set of bags, and what a bag *is*. (v0.10.1)
- **Reason**: raising a guard to fit a corrective release is something this project has never done,
  and a release about repairing guards is the worst place to start. **The finding is what made the
  seam load-bearing**: before it, incident identity was a `COALESCE` in a select list and there was
  nothing to own. Three names stay importable from the old module, because a split is not a reason
  to move a caller's import.
