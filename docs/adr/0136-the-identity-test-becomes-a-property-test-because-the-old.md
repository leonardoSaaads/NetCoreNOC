# 136. The identity test becomes a property test, because the old one could not fail

Release: v0.9.2

- **Decision**: a **deterministic** property test over an enumerated range reaching the degenerate
  cases, asserting the bounds, **every component ≥ 0**, and the sum. No RNG, so a failure names one
  case. (v0.9.2)
- **The half that matters**: component non-negativity is what discriminates the impossible case;
  **the sum alone cannot fail**, and the docstring says so in those words. But non-negativity is
  **necessary and not sufficient** — at `n = 60, m = 30` every component is non-negative and the
  identity closes while the label asserts nothing at all. Only the intersection discriminates that.
