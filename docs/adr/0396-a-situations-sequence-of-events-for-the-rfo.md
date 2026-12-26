# 396. A situation's sequence of events, for the RFO

Release: v0.23.0

- `#/timeline?sid=N` shows the situation's alarms as an ordered chain: one step per (element,
  trap), with its offset from the first — to the hundredth of a second, since a storm's chain is
  that fast — its count and severity, on a real time axis. The first step is marked as where the
  chain starts: the likeliest trigger, which is a reading and not a verdict.
- "Copy as text (RFO)" gives the same rows as plain text for the outage report.
- Trap names come from the catalogue rules as well as learned labels, so a step reads as a name,
  not an OID.
