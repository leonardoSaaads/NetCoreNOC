# 615. One port, one alarm, and a screen that keeps up

Release: v0.34.1

- **Context**: a dark fibre with three 10G services was cut and spliced in a Kubernetes laboratory, with traps, syslog
  and the reading of the ports all on. Each part was right and together they were not: a port was two alarms, one of
  them ended while the port was down, others never ended, and a circuit spliced for a minute was still *affected*.
- **Decision: a port is one alarm, whoever tells of it.** This ends the first trade-off of #606. A trap says a port's
  number and a line its name. A line takes the number when exactly one is known for that name on that device; a trap
  joins the alarm a line opened under the port's name. Either recovery ends it, and what both said is kept. Two ports
  that share a name stay two.
- **The reading of the ports follows both.** A port up at two readings ends the alarm kept under its name too, and one
  that is down keeps it: a name is never read as *there is no such port*.
- **A trap that says a state is read by its state.** OSPF and BGP send one trap for *lost* and *full* alike. A
  neighbour that is `full` or `2-way`, or a peer that is `established`, is a recovery the first time it is seen.
- **A glance between readings.** The ports of an element that has just spoken are read again within three seconds, to
  show and nothing more: an alarm still needs two readings of the clock. The open circuits, a circuit and a case's
  impact are read again when the alarms change, which the live stream already tells, and the clock stays underneath.
- **A number in free text is not a port.** `-10.5 dBm`, `km 18.4`, an hour or an address say nothing about port `10/5`.
  Only the alarm's own instance and the interface tables of the MIB are read that loosely.
- **After the splice the case speaks in the past**: *was in alarm*, *Restored*. And the circuits a fault put down are
  added to the service level at one press; which of them count is still a person's to say.
- **Trade-off**: a port whose number nobody ever told, and whose name two ports answer to, may still be two alarms of
  one situation.
