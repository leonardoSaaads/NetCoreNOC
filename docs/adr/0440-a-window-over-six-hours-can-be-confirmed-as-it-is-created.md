# 440. A window over six hours can be confirmed as it is created; a refused confirm says why

Release: v0.29.0

- **Context**, from the field: *"Pending confirmation · 16 h 52 min left · Confirm — clicking
  Confirm does nothing."* The window was long and started at once; the sweep expired it at its start
  (#370's safe failure), the list was stale, and the console's `act()` had no `catch`, so the 409 was
  thrown past it and nothing re-read the list.
- **Decision**: `confirm: true` on `POST /api/maintenance-windows` confirms in the creating
  transaction (status `scheduled`, or `active` if begun), audited as a separate confirm; refused
  with 403 for a service token or a role without `mw.confirm`. A refused confirm is said on the row
  and the list re-read; the 409 for an expired window names it. The list re-reads every 30 s and a
  pending row counts down to its expiry. The patch band defaults to 60 s (was 600 s) in the form and
  the API. The form: zone as a value, start and duration presets, Back/Next at the card foot.
