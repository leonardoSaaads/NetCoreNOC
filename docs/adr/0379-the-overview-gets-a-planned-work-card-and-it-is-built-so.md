# 379. The Overview gets a planned-work card, and it is built so that it cannot take the dashboard down

Release: v0.21.1

- **The Overview answered *"what is broken?"* completely and *"is any of this on purpose?"* not at
  all.** A quiet estate at 02:00 looked identical whether nobody had touched it or somebody had a
  window open over half of it. The per-device marker (F146) answers that once you are already
  looking at the device; this answers it before you go looking.
- **A running window leads, and it is a sentence rather than a row.** It is the only state that
  changes how the rest of the screen should be read: while it is in force, the alarm counts above
  it are incomplete by construction. Scheduled work is context; running work is a caveat.
- **Three upcoming rows, then a link.** A fourth is a scroll on a summary whose subject is one
  click away.
- **Its own fetch, its own error state, its own failure.** `/api/maintenance-windows` needs
  `mw.read`; a deployment that withheld it, or an appliance mid-migration, answers 403 or 500 here.
  This is v0.12.0's `Promise.all` lesson as a component boundary — the panel renders one quiet line
  and the other panels are untouched. **A blank Overview during an incident is the worst thing this
  console can do**, and a card added for convenience must not be able to cause one.
- **A redacted row still shows that the window exists** — *"Maintenance on 3 hosts"* — because
  prime directive 4 does not stop at the device card.
