# 597. Clears, by the vendors' other names

Release: v0.34.0

- **Context**: the pairs of a fault and its clear (#475) were read from names that end in *Clear*, *Resume* or *Up*.
  In the optical lab most clears cleared nothing: Nokia ends its names with *RaisedNotif* and *ClearedNotif*, Cisco
  says *Asserted* and *Cleared*, others *Deassert*.
- **Decision**: the forms the shipped MIBs really use are read, each with its counterpart, and a trailing *Notif*,
  *Notification* or *Trap* is set aside before the comparison and required to be the same on both.
- **Measured** on the shipped pack: 1 445 pairs became 2 974. Of those known before none changed, and one is no longer
  taken because two recoveries now name the same fault; it is learned from the traffic, as before.
- **A severity sent as a number** is read where the MIB says what the numbers mean: Cisco's `ceAlarmHistSeverity`,
  1 critical, 2 major, 3 minor. No other column's numbers are guessed.
- **Trade-off**: a pair is only taken inside one MIB module and only when the names leave no doubt. The rest is still
  learned from two alternations on one port.
