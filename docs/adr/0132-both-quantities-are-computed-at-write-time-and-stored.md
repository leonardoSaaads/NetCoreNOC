# 132. Both quantities are computed at write time and stored

Release: v0.9.2

- **Decision**: store both; reuse the scope object the perimeter already resolved. (v0.9.2)
- **Reason**: deriving one at read time gives two quantities belonging to **the same assertion**
  different availability profiles, and every consumer for the rest of the project's life would have
  to know which is which. A second scope resolution is a second answer that can drift.
