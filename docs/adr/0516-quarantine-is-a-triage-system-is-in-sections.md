# 516. Quarantine is a triage; System is in sections

Release: v0.31.0

- **Quarantine** groups the refused datagrams of the last hour, day or week by source and reason,
  each reason in words with what to do and the screen that fixes it (`api/quarantine_view.py`,
  `GET /api/quarantine/summary`, audited like the list).
- **Settings → System** is four sections beside a side navigation — General, Data retention,
  Guarantees, Restart (`parts/system.js`) — instead of one long page.
