# 129. `LabelContext`, and the bag resolution leaves the engine

Release: v0.9.1

- **Decision**: a frozen context collapsing four arguments, and the bag resolution moves with it.
  Net: the engine 580 → **569**. (v0.9.1)
- **Reason**: the context gives the two rules about a label's *contents* a place to live — dropping
  an exclusion that arrived on a `confirm`, and returning nothing when nothing was asserted. Both
  are decisions about what a label records, which is the label module's subject. The engine's
  exemption covers the *ingest path*, not code that happens to sit near it.
