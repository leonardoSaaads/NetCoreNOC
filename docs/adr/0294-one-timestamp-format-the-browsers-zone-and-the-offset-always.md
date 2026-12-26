# 294. One timestamp format, the browser's zone, and the offset always visible

Release: v0.16.4

- **Decision** (decision 7): every absolute timestamp renders `YYYY-MM-DD HH:MM:SS ±HH:MM` — the
  browser's zone, with its **offset from UTC in the text**, not only in a `title`. The IANA zone
  name stays in the `title` and is stated once, visibly, in the shell. Relative forms (*"4m ago"*)
  and the `.age` badges are zone-free by nature and are unchanged. No operator-chosen zone.
- **Measured**: nine timestamp surfaces render a time today and **zero** name a zone in visible
  text. `TIMEZONE` is referenced in exactly one place — an `overview.js` `title=` — so even there it
  is hover-only, which on the phone half of this release means it does not exist.
- **Why a fixed, sortable format rather than `toLocaleString()`**: the operator is correlating this
  console against a syslog in another window. `9/6/2026, 2:32:07 PM` and `06/09/2026 14:32:07` are
  the same instant written two ways by two browsers, and neither says which. An ISO-shaped stamp
  with an explicit offset is one string, comparable by eye and by sort.
- **Why the browser's zone and not a preference**: a chosen zone is a per-user row, a migration and
  a settings surface, for a value the browser already knows correctly. Naming the offset removes the
  ambiguity that the ask is actually about; choosing a different zone is a convenience on top of it.
  **ROADMAP.**
- **Trade-off accepted**: six characters per timestamp in dense tables. Taken, because an unlabelled
  `14:32:07` is the single cheapest way to make two windows disagree by an hour during an incident.
