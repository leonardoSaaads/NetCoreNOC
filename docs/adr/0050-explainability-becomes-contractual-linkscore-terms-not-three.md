# 50. Explainability becomes contractual: `LinkScore.terms`, not three fixed columns

Release: v0.6.0

- **Decision**: a sequence of named contributions; the store keeps writing the three columns, which
  is what keeps the schema, the API, the UI and the tests byte-identical. (v0.6.0)
- **Reason**: three fixed columns would force a future scorer to fabricate a class affinity it does
  not compute, or to lose its explanation — and the project's whole claim is that a grouping is
  auditable by inspection. General *requirement*, specific *storage* is the only combination that
  preserves today's bytes and leaves room for a scorer with five terms.
