# 199. The historical-document taxonomy is retired, and the guard that pinned it is rewritten

Release: v0.15.0

- **Decision**: the live-document set becomes **all of `docs/` except the decision log**, and
  `test_the_historical_exclusion_is_exactly_the_record_taxonomy` is rewritten to assert the new,
  smaller exclusion rather than the old one.
- **Reason**: the exclusion was the guard's biggest risk when it named four directories; it is a
  much smaller risk naming one. `DECISIONS.md` stays excluded for the original reason — it is the
  record, and an entry that said what v0.6.0 believed is not a claim about what is true today.
