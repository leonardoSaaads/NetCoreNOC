# 135. A truncated assertion is its own population, not a denominator

Release: v0.9.2

- **Decision**: report it separately. (v0.9.2)
- **Reason**: discarding it destroys evidence; folding it in lets a known-incomplete count
  contribute to a quantity that may become a threshold — the whole failure this release repairs, in
  a smaller font. Separate reporting lets the next release decide, in advance, whether a floor is
  expressed over all rows or over untruncated ones.
