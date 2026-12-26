# 173. The situation card keeps the held-card behaviour; the reconciler is a roadmap line

Release: v0.13.0

- **What measurement changed**: the renderer's diff **already** gives the property the gesture
  invariant asserts — a button node is object-identical across two re-renders and stays connected.
- **Decision**: hold the **payload** of an expanded card, count the updates withheld, release both
  on collapse. (v0.13.0)
- **Reason**: relying on node identity is the trap. **Node identity is not meaning identity.** An
  operator who has ticked members 2 and 4 is asserting something about *those two alarms*; if an
  update re-members the situation underneath them, every DOM node survives and the marks now refer
  to alarms the operator never saw. Freezing the payload freezes the thing the operator is actually
  judging.
