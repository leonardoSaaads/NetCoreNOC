# 188. `forest` carries a seed, and the seed is inside `params_document`

Release: v0.14.0

- **Decision**: a seed in the document (and therefore in the fingerprint), with the draw a **pure
  function** rather than a stream. (v0.14.0)
- **Reason, in three parts**: two forests from the same rows with different seeds are different
  models, so a seed outside the document would let them share a fingerprint; a function has no state
  to advance, so a bag cannot depend on how many calls preceded it, which is why a resumed fit
  cannot silently differ; and **both halves are tested** — same seed byte-identical, *different*
  seeds differ — because a test of the first alone passes against an implementation that ignores the
  seed entirely.
