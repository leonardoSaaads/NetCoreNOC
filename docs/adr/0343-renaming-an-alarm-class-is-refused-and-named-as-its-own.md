# 343. Renaming an alarm class is refused, and named as its own feature

Release: v0.17.1

- **Decision** (decision 6): the maintainer's *"renomear"* is **not** built here. The operator can
  already re-grade (`POST /api/labels` with `kind='severity'`) and this release makes that
  declaration outrank the new standard read. A display **name** for an alarm class is a different
  object and gets its own plan entry.
- **Reason**: a severity is an ordinal drawn from a fixed six-token vocabulary; a name is free text
  belonging to an alarm class, which raises questions this release has measured nothing about —
  whether it is scoped, whether it appears in the audit trail, whether it collides with
  `situation.operator_name`, and what it does to search. Half-building it is what Part VII.5 forbids.
- **Trade-off accepted**: the maintainer asked for three verbs — rename, re-grade, override — and
  this release delivers two. Stated plainly rather than implied by silence.
- **Measured**: `POST /api/labels` already accepts `kind='severity'` and v0.16.3's route is
  unchanged; `alarm_class` has no name column and `0016` adds none.
