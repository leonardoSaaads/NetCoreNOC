# 620. What a trap says is read from its MIB

Release: v0.35.0

- **Context**: an alarm is a device, an event and a place. The place was the first value of a trap that was not an
  interface, and 4 738 of the 11 089 notifications the catalogue describes begin with the time or a sequence number:
  each notice of a Cisco ONS 15454 or a Nokia 1830 was an alarm of its own, which no clear ended. In the laboratory an
  OLT's cut of sixteen ONTs was read as one place. Two vendors ship a module of the same name, so 4 600 of Huawei's
  objects had 3Com's numbers. And a BRAS that lost its RADIUS raised a *warning*, because the trap's name has `Auth`.
- **Decision**: `tools/trappack_build.py` reads what each value is for from the objects a notification lists, and ships
  it beside the names (`trapcolumns.tsv.gz`): a place, a name, a value that varies, the device's own serial, a severity
  or a state with the numbers its MIB spells. The parts of a place are kept together, `0/1/3/12`.
  A trap that says a severity or a time and nothing else is about the whole device, so its clear finds it.
- **A fault and its end**: a state that says *cleared* ends the alarm. A name ends its opposite when its module
  declares both (`…ServerAvailable` and `…ServerUnavailable`); alone it is news. `Recov` is a recovery, and a server
  down is *major* whatever it serves: 61 recoveries had opened alarms of their own, 26 of them *major*.
- **Nothing is guessed**: a pair with two recoveries, a value no MIB explains, and a name no category matches stay as
  they were. The catalogue on the screen still corrects any of them.
- **Trade-off**: an alarm active before the upgrade keeps the place it had, so the recovery that comes after may not
  find it. It is cleared by hand, once, as in #599.
