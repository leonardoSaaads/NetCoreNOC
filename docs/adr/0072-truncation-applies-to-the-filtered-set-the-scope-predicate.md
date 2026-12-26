# 72. Truncation applies to the filtered set: the scope predicate moves into the SQL

Release: v0.7.1

- **Decision**: bind the element ids in the query, with the parameter count bounded. (v0.7.1, F38)
- **Reason**: filtering after truncation makes the defect rarer and therefore harder to find — the
  count still depends on out-of-scope volume, which is the worst property a disclosure control can
  have. It also gives parity **by construction**: the unrestricted branch runs byte-identical SQL.
