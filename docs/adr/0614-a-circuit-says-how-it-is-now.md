# 614. A circuit says how it is now

Release: v0.34.0

- **Context**: "is my circuit up?" is what a customer asks first. A circuit had a status somebody typed, and a case said
  whom a cut reached; neither answers it when no trap came.
- **Decision**: one word for each circuit and the fact behind it. **Affected**: a port of its path is down, a device of
  it does not answer, or no way is left. **At risk**: it stands on what protects it. **Up**: every port that is read is
  up. **No alarms**: nobody reads its ports, and it says so rather than *up*. **Not located**: its path names no device
  here.
- **The ports of the circuits' own paths are read every minute**, through the broker, where both sides agreed (#613).
  Only those: a device with a thousand ports is asked about the two a circuit passes.
- **A port that is down without a trap is an alarm**, the same `linkDown` on the same port, after two readings in a row:
  a trap that comes later joins it. A port read up twice clears it, for the recovery that was lost. A port somebody
  switched off is no alarm, and the circuit still says that it is down.
- **A port in alarm is read until it is up**, up to the newest 500, whoever passes it. In the lab, circuits stayed
  *affected* for hours because the trap of a recovery was lost. This part is the broker's alone: its own devices, its
  own access, and no switch, because the NOC is given nothing but the end of the alarm.
- **A sheet names a port as people do** (`1/3/2`, `Te0/0/1`). It is matched by its name, else by shelf, slot and port,
  else by its description, and only when exactly one answers: a wrong port would say that a circuit is well. Where a
  hop names no port, one described with the circuit's designation is looked for, and not finding it is no news.
- **Traffic, errors and light**, kept every five minutes for seven days and drawn. A counter that went back or ran
  faster than its port is a gap, not a number. Light has no standard object: each vendor's is a line of a table
  (`engine/watch/optics.py`), from their MIBs as LibreNMS reads them.
- **It is the customer's alone**, for people and agents, as the circuit is; the broker is told ports, never whose.
- **Not built**: ninety days of history, and telling the customer by itself. The owner left both out of this round.
- **Trade-off**: it is as good as the paths written. Measured with net-snmp and simulated devices; the optical tables
  were read in the vendors' MIBs, not on their equipment.
