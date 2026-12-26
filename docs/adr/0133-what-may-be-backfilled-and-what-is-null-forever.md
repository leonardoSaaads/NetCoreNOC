# 133. What may be backfilled, and what is `NULL` forever

Release: v0.9.2

- **Decision**: **derivation may be backfilled; fabrication may not.** Recomputing from evidence
  already stored is derivation; inventing a quantity whose input is gone is fabrication, and must be
  `NULL` — counted and reported as unknown, **never assumed zero**. (v0.9.2)
