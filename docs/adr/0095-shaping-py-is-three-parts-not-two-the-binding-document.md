# 95. `shaping.py` is three parts, not two — the binding document is corrected in place

Release: v0.7.4

- **Decision**: fields, scope, and projections, with the architecture document superseded **in
  place** by a dated note. (v0.7.4)
- **Reason**: the projections are not a third *axis*; they are the **consumer** of the other two.
  Either two-way split would put response-body construction inside the module that owns the scope
  decision, or scope handling inside the module that owns field rules. A binding document that turns
  out to be wrong is worth more corrected than obeyed.
