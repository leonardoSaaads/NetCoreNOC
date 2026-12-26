# 112. The coverage denominator is the population the report can see evidence of

Release: v0.8.1

- **Decision**: the union of the situations the report can see evidence of. (v0.8.1)
- **Reason**: clamping hides the inconsistency, and a clamped 100 % is indistinguishable from a real
  one. Shrinking the numerator discards evidence to make an arithmetic property hold. With the union
  the numerator is a subset of the denominator **by construction**, so no clamp is needed.
