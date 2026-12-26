# 59. An out-of-scope situation member is redacted to a count and a type, never omitted silently

Release: v0.7.0

- **Decision**: list a situation if **at least one** member is in scope; show the rest as a count
  and an alarm class. (v0.7.0)
- **Reason**: omitting them turns a presentation control into a lie — an operator reading *"3
  alarms"* would triage an incident that spans 40 across a boundary they cannot see, and be
  confidently wrong. Hiding the whole situation fails the other way: a cross-boundary fibre cut is
  precisely what a scoped operator most needs to know about. Cardinality and type is strictly less
  than the situation id they already see.
