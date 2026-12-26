# 346. The ALARM-MIB column number is used and not named

Release: v0.17.1

- **Decision**: `1.3.6.1.2.1.118.1.2.2.1.4` is described everywhere as *the arc the lab's NEs emit*
  and **never** as a named `alarmActiveEntry` column.
- **Reason**: RFC 3877 is unreachable from this build environment (`www.rfc-editor.org` answers 403
  to the egress proxy), so which column `.4` is cannot be checked here. A draft of
  `tests/test_known_oids.py` called it `alarmActiveResourceId`; counting the columns in the RFC's
  table from memory puts `.4` elsewhere, and a citation that is probably wrong is worse than none —
  it is exactly the defect #337 exists to close, committed in the commit that closes it.
- **Why it costs nothing**: `standard_severity` is keyed on the **value**, not the OID (#337). The
  OID it returns is a pointer for the operator — *this is the varbind to look at on your device* —
  not a claim about a registry. The read works at whatever OID the device chose and would be
  unaffected if the lab moved it.
- **Trade-off accepted**: the console can say which varbind carried the severity but not what that
  varbind is called. Naming it is one reachable RFC away and is a documentation change, not a code
  one.
