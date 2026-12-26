# 325. What the corpus is a baseline of, and what the behaviour record cannot see

Release: v0.17.0

- **Decision** (decision 7): the corpus is a baseline of **grouping decisions on ten scenarios**, and
  nothing else. It is not a baseline of scoring arithmetic, not a sample of any customer's network,
  and not evidence for a promotion. The behaviour record's blind spots are declared in
  `behaviour_identity.py`'s own header, where the next release reads the instrument, and the one that
  is mechanically checkable is now checked.
- **Reason**: both instruments were measured rather than trusted, and both are narrower than their
  reputation. The eval gate collapses correctly when a grouping decision changes — forcing
  `linked=False` moves the hash to `bb890b78…` and prints two gated regressions — but **halving the
  class-affinity term moved no aggregate metric at all**, because no link on this corpus crossed the
  threshold differently. The record, meanwhile, drives **nine query parameters across four routes
  with no query string**, `q` — the v0.16.1 server-side search — among them.
- **Trade-off accepted**: the query-parameter gap is declared rather than closed. Driving them would
  change the record, which directive 2 forbids this release; declaring them makes the next release's
  choice explicit instead of accidental.
- **Measured**: 10 scenarios, 3 159 events, 20 distinct varbind OIDs, none a severity field. Gate
  sensitivity: `linked=False` → red; `term_a × 0.5` → identical; corpus directory moved → identical
  at `c2e8a0ce…`; one scenario added → `28b77470…`. Record: module rename with import-only rewrites →
  identical at `acd2763b…`; one added response key → `f0dbd63d…`; one route docstring edited → moved
  by four `/openapi.json` lines.
