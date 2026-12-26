# 107. One pair table with a lifecycle column, not two tables — chosen against the measurement

Release: v0.8.0

- **Measured**: two tables won every operation — 21.52 vs 23.92 MB, promotion 12.57 vs 18.42 ms,
  query 0.06 vs 0.44 ms, deletion 297 vs 326 ms.
- **Decision**: **one table**, against the measurement. (v0.8.0)
- **Reason**: a pair row references two observation rows. With two tables, promotion must either
  preserve ids across four independently-autoincrementing tables or **rewrite every reference as it
  moves** — a correctness hazard on the per-label path whose failure mode is a dataset row silently
  pointing at the wrong observation. With one table **nothing moves**. A correctness hazard on the
  path that produces the release's entire output is not worth 29 ms.
