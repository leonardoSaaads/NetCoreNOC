# 371. The ledger and the poll compose, and the ledger is the load-bearing half

Release: v0.21.0

- **The gap II.2 names**: an NE raises Loss of Signal at 11:40 inside the window and sends the trap
  **once**. Suppressed, the appliance has no record; at 12:00 the window closes with the fibre
  still dark and nothing will ever say so.
- II.2 offers two closures — a state ledger, or D3's end-of-window poll — and asks which. **They
  compose**: the ledger is what the appliance *saw* and costs nothing; a poll is what the element
  *says now* and needs a credential the operator may not have given. An appliance with no poll
  credentials must still surface the fault, so the ledger is the half that carries the property.
- **What the ledger holds**: per `(window, device, class, instance)` — raise seen, clear seen, and
  the two instants. Six scalars. **No varbinds, no severity, no community tag, no payload**, because
  storing those would be collecting the trap, which is what the operator said not to do.
- **The consequence is stated rather than hidden**: an alarm surfaced from the ledger says *"raised
  during the window, never cleared"* and does **not** say how serious it is, because the appliance
  genuinely does not know. Inventing a severity would be prime directive 2's fabrication.
- **Not an alarm, not shown, not correlated, not trained on, not in the dataset.** Two readers
  exist — the end-of-window sweep and the admin-only window detail — and each of the other four
  paths is a standing injection.
- **`ledger_enabled` defaults on and may be turned off**, with the risk in the operator's own words
  on the card: *"a fault that starts during this window and never clears will not be recorded at
  all."* The project's first principle is *"you may, and here is the risk"*, not a switch nobody is
  trusted with.
