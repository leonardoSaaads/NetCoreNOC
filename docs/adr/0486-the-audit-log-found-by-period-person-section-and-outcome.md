# 486. The audit log, found by period, person, section and outcome

Release: v0.31.0

- **Decision** (`store/audit_log.py`, `api/routes/audit.py`, `crosscutting/audit_sections.py`):
  `GET /api/audit` takes `since`, `until`, `actor`, `section`, `outcome`, `q` (a substring of the
  action, the actor or the object; wildcards escaped) and `before` (a cursor), each a bound
  parameter; the read is audited **with the filters it used**. `GET /api/audit/facets` returns the
  people in the log with their counts, each section with its count, and the period covered. Every
  action in the catalogue is filed under one of seven sections — sign-in, people, situations,
  models, settings, the NOC, the audit log — and a test fails if a new one is left out.
- **Decision** (`ui/app/views/audit.js`): the filters are the screen; rows open in place (source
  address, details); "Load older" pages back; "Download view" saves the rows on screen as CSV; the
  whole chain still exports as NDJSON. Chain integrity is one line, prune is folded under Retention.
