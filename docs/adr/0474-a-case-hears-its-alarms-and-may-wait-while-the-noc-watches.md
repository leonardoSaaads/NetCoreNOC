# 474. A case hears its alarms, and may wait while the NOC watches

Release: v0.31.0

- **Decision** (`engine/noc/hearing.py`, `store/noc_hearing.py`, `engine/noc/case_loop.py`,
  migration 0040): every half minute the case loop reads each live case's alarms beside what the
  case heard last (`noc_case_alarm`: active or not, and the alarm's count) and tells the case what
  changed in one event on its feed — an alarm that **joined** its situation, one that **raised
  again** after it had cleared (read from the count, so a port that went down and up between two
  looks is heard: "raised again, cleared since"), one that **cleared**. A **pending** case whose
  fault came back or grew returns to the NOC queue (cycle reason `alarm`); a case being worked is
  told and stays with its owner. The first look at a case is its baseline and says nothing, so an
  opening, a restart or this release never floods a feed with old news. Only what moved is
  written. An alarm the case was told of less than five minutes ago (`told_at`) waits, its changes
  adding up, so a port flapping for an hour is a line every five minutes, not one every half
  minute; a new alarm joining is never held, nor a fault back on a pending case, which returns to
  the queue at once. An alarm that a newer live situation also holds is named with it ("[now in
  situation #95]", a link in the console): a fault back hours after its situation resolved is a new
  situation on the Broker, and the case still validating the old one is where its owner looks. A
  new pending status, **`pending_monitoring`** ("watching for stability"), says what the NOC does
  after a flap, a restore or a repair. The status an agent sets pending is now a closed
  vocabulary in the tool's schema, so an agent picks one over MCP instead of learning it from a
  400; and a case asked to validate a resolution says why in words ("every alarm cleared, the
  network fixed it"), not the Broker's code.
- **Reason**: the round's lab (Huawei, MikroTik and Ciena elements, hours of flaps, cuts, optical
  degrades and lost management, worked by agents over MCP and by people in the console) found a
  case pending on the field team whose trunk failed again when a switch lost power: its alarm
  raised again at 19:13:56 and the case said nothing for 51 minutes, until its next update. Then,
  hearing, one case took six lines in two and a half minutes of a flap; and a case validating an
  optical cut's repair heard the cut come back without being told the Broker had opened it again as
  two new situations.
