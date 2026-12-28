# 599. One trap for every fault is one alarm for each

Release: v0.34.0

- **Context**: Cisco's optical equipment sends one notification for every fault, `ceAlarmAsserted`, and says which one
  in a column. An alarm is a device, a trap and a place, so *loss of signal* and *signal degraded* on one port were
  one alarm: the second was a repeat of the first, and the clear of either ended both.
- **Decision**: where a MIB has one notification for all faults, the column that says which one is part of the alarm's
  place: `1040 type 34`. The clear carries the same column and ends its own alarm.
- **Read by name, not guessed**: the columns are listed in `ingest/vocabulary/trappack.py`, and today there is one,
  CISCO-ENTITY-ALARM-MIB `ceAlarmHistAlarmType`. Anything else is as it was.
- **The place stays the place**: grouping, topology and a routine's `{port}` read it without the kind.
- **Trade-off**: an alarm of this kind that was active before the upgrade keeps its old place. Its clear ends another
  one, so clear it by hand once.
