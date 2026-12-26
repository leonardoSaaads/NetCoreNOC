# 119. Both shadow mechanisms ship, because their disagreement is the measurement

Release: v0.9.0

- **Decision**: offline reconstruction **and** online shadow, and they are not alternatives.
  (v0.9.0)
- **Reason**: offline measures quality at no ingest cost and **cannot measure skew by construction**
  — recomputing from the stored features is tautologically consistent with them. Online measures
  real behaviour and says nothing about quality. **The divergence between them is the skew test**,
  and a non-zero rate means the quality figures in the same report describe features that were never
  served.
