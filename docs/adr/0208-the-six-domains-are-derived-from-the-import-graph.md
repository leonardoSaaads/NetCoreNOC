# 208. The six domains are derived from the import graph, and the derivation is what chose them

Release: v0.15.1

- **Decision**: `correlate/` (9), `dataset/` (6), `model/` (9), `evaluation/` (9), `report/` (8),
  `operate/` (5). Departures from the shape the brief sketched: `scorer_contract` joins `scoring` in
  `correlate/`; `retention_policy` joins `capture` in `dataset/`; `scorer_lifecycle` is `operate/`,
  not `model/`, because it is an `EngineBase` mixin; `shadow_render` and `shadow_report` join
  `report/`, which is what the brief's own suspicion about `shadow_report` versus `agreement_report`
  was pointing at; and the brief's `shadow/` and the promotion half of its `evidence/` are one
  domain, `evaluation/`. (v0.15.1)
- **Reason**: a domain boundary that the imports cross in both directions is a boundary the code
  does not have. Grouping by name would have kept `shadow_report` away from the two report modules
  it is a sibling of, and split the judge from the promotion gate that reads its verdict.
- **Measured**: over the same 190 edges, the chosen partition has **zero** cycles between domains
  and yields a strict order — `correlate` imports no other domain, then `dataset`, `model`,
  `evaluation`, then `report` and `operate`, which nothing but the process entry points import. The
  brief's sketch has **nine** cycles across five of its six groups.
