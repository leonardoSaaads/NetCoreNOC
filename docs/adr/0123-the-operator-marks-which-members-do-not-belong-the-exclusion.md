# 123. The operator marks *which* members do not belong: the exclusion set

Release: v0.9.1

- **Decision**: an exclusion set, not pairwise marking and not a full partition. (v0.9.1)
- **Reason**: measured against what one gesture yields. Pairwise yields **one** negative pair and is
  dominated at every bag size ≥ 3. A full partition asks a question the operator usually **cannot
  answer**, and an affordance demanding the unknown gets guessed at — **a guess recorded as an
  assertion is worse than no assertion**. On a nine-member bag with two marked, one click yields
  **fourteen** asserted negatives where today it yields none.
