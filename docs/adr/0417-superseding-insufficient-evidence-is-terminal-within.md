# 417. Superseding "`INSUFFICIENT_EVIDENCE` is terminal within a release"

Release: v0.26.0

- **The position**: PREREGISTRATION-0.10.0 §6.2 — no later analysis in the same release may turn
  an `INSUFFICIENT_EVIDENCE` into another verdict, so a promotion could not be argued into being.
- **Why it ends**: it made sense for a release-scoped, pre-registered analysis over one frozen
  corpus. A site's labels grow every day, and an appliance that waited for the next release to ask
  again would never adapt. `INSUFFICIENT_EVIDENCE` is now terminal **for the labels it was
  computed on**: the next search, on more labels, asks again (#411).
- **What protects against arguing a verdict into being** now: the judgement is re-derived by the
  server on every switch request, never accepted from the client; the held-out part is the newest
  labels by time, so a search cannot choose its own test; every run and verdict is recorded.
