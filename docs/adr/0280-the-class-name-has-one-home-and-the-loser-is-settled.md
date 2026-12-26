# 280. The class name has one home, and the loser is settled by `0008`'s own rule

Release: v0.16.3

- **Decision** (decision 1): `alarm_class.name` and `alarm_class.vendor` are **dropped**. The
  declared class name lives in `label`; the derived one is computed at read time from
  `known_oids.trap_name(oid)`, and the vendor from `known_oids.vendor_of(oid)`.
- **Reason**: the brief asks which of two homes readers use, and the count is a tie — both are read
  by exactly `list_classes`, `situation_detail` and `format.js::alarmName`. The tie breaks on
  `0008`'s registered storage rule instead: *store what cannot be recomputed, derive what can*. Both
  columns are **pure functions of `oid`, which is in the same row**, so both are stored derivations
  and have been since `0001`. What an operator types cannot be recomputed; that is the difference,
  and it is the only one that matters.
- **Measured**: on a ten-scenario replay, stored `name == trap_name(oid)` for **48/48** classes and
  stored `vendor == vendor_of(oid)` for **48/48**. Dropping them changes no served value today, and
  stops the stored copy going stale the day `IANA_ENTERPRISES` gains an entry.
- **Trade-off accepted**: two reads that composed the precedence in SQL (`timeline_marks`,
  `list_state_clears`) now compose it in Python through one function, `types.class_display`. Two
  `COALESCE(cl.label, c.name, c.oid)` copies become one implementation, which is the point.
- **Not decided here**: `alarm_class` keeps `first_seen`/`last_seen`; they record observation, not
  derivation.
