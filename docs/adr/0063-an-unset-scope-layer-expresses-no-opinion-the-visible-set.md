# 63. An unset scope layer expresses no opinion; the visible set is the union of the layers that do

Release: v0.7.0

- **Decision**: generalising #54 — **unset** means *no opinion*, **set** (even to empty) means
  *exactly these*; visible is the union over the layers that express one. (v0.7.0)
- **Reason**: it satisfies every clause at once and adds the case a plain override gets wrong — role
  unset with the principal set gives the principal's set, so a per-principal restriction actually
  restricts. Intersecting would break the additive case that motivated the union in #57. It is also
  the stricter reading.
