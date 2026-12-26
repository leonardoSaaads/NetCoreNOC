# 315. A declaration does not fill `alarm.severity`, and the census resolves it at read time

Release: v0.16.7

- **Decision**: the census reads **the declared severity of the alarm's class first, then the
  learned severity of the alarm**, which is the precedence `app/format.js::severity` has applied
  since v0.16.3. One `LEFT JOIN` onto `label`, never a second rule.
- **Reason**: v0.16.3 stores an operator's severity as `label(kind='severity', target_id=<class>,
  qualifier='')` and **never writes `alarm.severity`** — precedence is a read-time decision so that
  a disagreement between an operator and the appliance survives as evidence (#284). A census that
  read the column alone would report an operator's own declaration as unplaced.
- **Trade-off accepted**: the declaration is per **alarm class**, so declaring one severity moves
  every active alarm of that class at once. That is what the declaration means, and the panel's
  source line says the count is resolved declared-first.
- **Measured**, end to end against a booted appliance: `POST /api/labels {kind: severity, id: 1,
  label: critical}` → `200 {"status":"labelled"}`; `alarm.severity` afterwards: **1 716 of 1 716
  still NULL**; the resolved census afterwards: **critical 1, unplaced 1 715**. Neither back-filled
  nor applied to new alarms — the column is never written by the declaration path at all.
