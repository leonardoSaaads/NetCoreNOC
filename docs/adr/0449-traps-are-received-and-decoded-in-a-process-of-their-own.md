# 449. Traps are received and decoded in a process of their own

Release: v0.31.0 · amends principle 6

- **Decision**: `python -m netcorenoc.ingest.worker` runs the receiver — allowlist, SNMP policy,
  SNMPv3, parse, quarantine, the same `TrapReceiver` — on a socket the main process binds and
  hands down, and sends JSON batches back on a pipe; the main process validates every field
  (`ingest/process.py::decode`) before it builds an event, so the boundary carries data, never
  code. Allowlist and policy changes are forwarded as the stored document; a process that dies is
  restarted on the same socket with its counters carried over, and says so.
  `NETCORENOC_INGEST_PROCESSES=0` keeps the receiver in the main process.
- **Arrival is the kernel's**: on Linux the socket asks for `SO_TIMESTAMPNS`, so a trap that
  waited in the socket buffer during a burst is timed from when it arrived (#447). The socket asks
  for a 32 MiB buffer and warns at start-up when the host grants less (`net.core.rmem_max`).
- **Principle 6 amended**: one runtime identity is now one appliance, two processes, one SQLite
  file. The database still has one writer, one connection and one lock; only the wire moved.
- **Reason, measured**: decoding a v2c trap costs 538 µs, and in one process it was taken from the
  core that correlates. A 20 000-alarm storm sent at 5 000/s overflowed a 4 MiB socket buffer —
  4 032 traps dropped by the kernel, counted by no process — and with 32 MiB granted, none: every
  trap was received and classified (`tools/storm_check.py`).
