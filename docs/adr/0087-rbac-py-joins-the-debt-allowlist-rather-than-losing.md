# 87. `rbac.py` joins the debt allowlist rather than losing the table or the prose

Release: v0.7.2

- **Decision**: 436 lines, owner named, seam recorded. (v0.7.2)
- **Reason**: splitting the single-source table to satisfy a line count is the worst available
  trade, and deleting the prose removes exactly what a contributor adding a route needs at the point
  of the table. The guard did its job — it noticed — and debt that is written down and dated is not
  the same failure as debt that is invisible.
