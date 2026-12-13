-- 0060: a clear that arrived before its raise (ADR #542). Forward-only, additive.
--
-- When the leader changes, one device's raise and clear can reach the appliance by two paths: the
-- raise received by the leader that is stopping — spooled, and handed over when that pod starts
-- again — and the clear received by its successor at once. The clear then finds no alarm to end,
-- and the raise, classified later, would open an alarm that nothing ever closes: the lab's cluster
-- left five open per hand-over. A clear that ended no alarm, for a key that has none, is kept here,
-- the newest per key; a raise older than it is stored as already cleared (`store/alarms.py`).
-- Pruned with the cleared alarms by the retention sweep.

CREATE TABLE alarm_early_clear (
    ne_id      integer     NOT NULL REFERENCES ne (id) ON DELETE CASCADE,
    class_id   integer     NOT NULL REFERENCES alarm_class (id) ON DELETE CASCADE,
    instance   text COLLATE "C" NOT NULL,
    cleared_at timestamptz NOT NULL,
    PRIMARY KEY (ne_id, class_id, instance)
);
CREATE INDEX idx_alarm_early_clear_class ON alarm_early_clear (class_id);
CREATE INDEX idx_alarm_early_clear_at ON alarm_early_clear (cleared_at);

COMMENT ON TABLE alarm_early_clear IS 'A clear that ended no alarm, kept so that an older raise arriving after it is stored already cleared (ADR #542).';
