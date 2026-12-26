# 338. Precedence: declared > standard > learned > vendor

Release: v0.17.1

- **Decision** (decision 1): an operator's declaration wins; then the severity the trap itself
  carried; then what the learner confirmed from this deployment; then a bundled vendor default.
- **Reason**: the ordering follows **how specific the evidence is to this alarm**. A declaration is
  this operator's instruction about their own network. A standard-vocabulary value is what the
  equipment said **about this alarm instance**, in a vocabulary the ITU defined — not an inference at
  all. A learned severity is inferred, but from *this* deployment's own stream. A vendor default is
  attested yet generic: it describes a product, not an instance and not a network.
- **What the losing order costs**: `declared > standard > vendor > learned` puts a vendor's
  publication above a measurement taken on the operator's own equipment. Its argument is that an
  attested fact beats a statistical inference — fair in the abstract, and weaker here because the
  learner's bar is high (`confirm_ordinality` needs monotonic median lifetimes across values), so a
  learned severity that exists at all has cleared more evidence than a table row ever will.
- **Trade-off accepted**: a vendor default that is right and a learned severity that is wrong will
  resolve to the wrong one. The operator's declaration is the recourse, and it is already built.
- **Measured**: the `vendor` arm is **specified and unpopulated** — see #339. The chain therefore
  resolves `declared > standard > learned` today, and adding vendor rows later changes no code.
