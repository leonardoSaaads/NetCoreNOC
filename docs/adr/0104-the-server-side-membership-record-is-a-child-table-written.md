# 104. The server-side membership record is a child table, written from the server's own state

Release: v0.8.0

- **Decision**: a child table, written from the server's state at verdict time, always.
  Client-reported membership is a **separate, optional, untrusted** half. (v0.8.0)
- **Reason**: a digest proves that something changed and cannot say what it was — and after a merge
  there is nothing left to compare it *against*. A list in a column makes the only useful query a
  string scan. The divergence between the two halves is a metric, not an error.
