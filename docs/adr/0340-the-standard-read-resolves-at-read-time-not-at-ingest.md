# 340. The standard read resolves at READ time, not at ingest

Release: v0.17.1

- **Decision**: the standard severity is computed from `alarm.varbinds` when an alarm is read, in
  `store/read_models.py`, beside the declaration lookup. **`engine.py::_resolve_severity` is not
  touched**, `alarm.severity` keeps meaning *learned*, and no migration is added.
- **Reason**: v0.16.7 already decided this shape for the operator's declaration (#315: *a declaration
  does not fill `alarm.severity`, and the census resolves it at read time*). The standard read is the
  same kind of thing — a resolution over evidence already stored — so it belongs in the same place.
  Three things fall out for free: the **trap path's file contents are unchanged** (prime directive 5),
  there is **no per-packet cost** (Part I.3), and `make eval` cannot move, because nothing at ingest
  changes.
- **Trade-off accepted**: the resolution runs per read rather than once per trap. It is a dictionary
  lookup over varbinds already parsed into JSON on the row, and the census already parses them for
  `closed_alarm_varbind_lifetimes`; the read path was already doing this work for the declaration.
- **Measured**: `engine.py` SHA `85cff6b1…` unchanged; `make eval` byte-identical at `c2e8a0ce…`;
  no migration, `user_version` stays 16.
