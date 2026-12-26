# 388. The "outlived a maintenance window" marker stays, scoped, and can be acknowledged

Release: v0.22.0

- **Item 8, pushed back.** The request was to remove the marker. Measured: surfacing was correctly
  scoped (only alarms still active when a window closed), but the marker never expired. **A fault
  that outlived a maintenance window must surface**, so it stays.
- **Scoped**: drawn while the alarm is active, unacknowledged, and has not been re-reported since
  it was surfaced (`last_seen <= surfaced_at`). A recurrence is a fault of now.
- **Acknowledged**: `POST /api/alarms/{aid}/outlived/ack` (`alarm.acknowledge`, editor, scoped,
  audited) records who saw it. The alarm stays active and stays in its situation; the ack is not in
  any dataset table. A re-surfacing resets it.
