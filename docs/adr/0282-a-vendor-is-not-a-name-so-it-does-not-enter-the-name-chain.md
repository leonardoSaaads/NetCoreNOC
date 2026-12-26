# 282. A vendor is not a name, so it does not enter the name chain

Release: v0.16.3

- **Decision** (decision 3): `format.js::alarmName` is unchanged — `class_label || class_name ||
  class_oid`. A new `classVendor(alarm)` returns the vendor **only when the name chain fell through
  to the raw OID**, and the class cell renders it as a subordinate, muted qualifier beside the OID.
- **Reason**: appending the vendor inside `alarmName` would make `Huawei` occupy a slot the whole
  chain reserves for a *name*, and an operator reading a name column would be told a manufacturer
  when the appliance still does not know what the trap means. Rendering it beside the OID says
  exactly what is true: *this is an unnamed Huawei trap, here is its OID*.
- **Measured**: 48 classes, **2 named, 46 vendored, 0 declared**. So the qualifier reaches 46 of the
  46 rows that would otherwise be a bare OID, and the *name* is still absent for 46 until an
  operator declares one. Both halves are reported; the first alone would be the triumphant number
  Appendix B warns about.
- **Trade-off accepted**: the class cell holds two strings where it held one. It is two strings on
  the rows that had the least information, and one on the rows that had a name.
