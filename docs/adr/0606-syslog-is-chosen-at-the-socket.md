# 606. Syslog is chosen at the socket, and read by whole sentences

Release: v0.34.0

- **Context**: a trap is a device's word on one fault; syslog is its whole diary, and one device in a loop writes
  thousands of lines a second. Much that matters is written only there.
- **Decision**: syslog comes in on the port the traps use, off until an admin turns it on for a broker. What enters is
  chosen where the datagram is read, in the ingest process or in the proxy beside the devices, for the price of three
  digits: the level (notice and worse), and a quota of lines a second (100). One device never takes more than half of
  it, and its last quarter is kept for errors and worse. Traps are never counted. What is refused is counted by reason.
- **A message is written as the device writes it**: `Interface {port} is down`, never a regular expression. A line costs
  one pass for each message and no line can make it slower. napalm-logs reads vendors' lines by templates for the same
  reason. An admin makes a line that came into an alarm by pressing it.
- **A line that is no alarm is kept** beside its device, the same line of a day once with a count, for as long as the
  history is and at most 200 000 rows for each broker. A case shows what its devices wrote around it.
- **What a line may hold is hidden first** (ADR #603), and a limited reader sees its own elements' lines.
- **Trade-off**: a trap names an interface by its number and a line by its name, so a fault told both ways is two alarms
  of one situation, each cleared by its own recovery. Since v0.34.1 it is one alarm (#615).
- **Trade-off**: UDP only. RFC 5425's TLS and RFC 6587's TCP need a listener and certificates of their own; a relay
  (rsyslog, syslog-ng) beside the devices gives both today.
