# 193. The lower bound of the admission band is discrimination, not the clock

Release: v0.14.0

- **What was measured**: comparing like with like, the degenerate-versus-working gap is **0.019 µs**
  in one shape and **0.001 µs** in the other, against **0.095 µs** of run-to-run spread on a single
  unchanged arm. Over the same corpus the two produce **10 976 links and 0**.
- **Decision**: **spread** over the fixed probe set, **and decision** (at least one probe linked and
  at least one not). Both hardening-only; an optional wall-clock floor exists as a mechanism-class
  setting defaulting to zero, and the surface says it is a proxy. (v0.14.0)
- **Reason**: the plan calls the degenerate model *"the fastest available"*; measured, it is neither
  faster nor slower, so **the clock carries no signal about this failure in either direction** — a
  stronger argument for the floor than the plan's. The discrimination checks have no off switch, so
  a wall-clock floor **adds** to them. For a model whose parameters cannot be inspected — the
  cartridge — **a behavioural floor is the only form threshold-reachability can take**; see
  [F62](../findings.md) for the measured limit of its decision half.
