-- 0059: two appliances on one schema — a leader and its standby (ADR #542). Forward-only, additive.
--
-- On Kubernetes two appliance pods share one schema: the one holding the instance lock leads and
-- does everything; the other waits for the lock as a standby (NETCORENOC_STANDBY), binds no trap
-- port and runs no loop. Each pod has its own trap spool on its own disk.
--
-- `spool_handoff`: a leader that crashed leaves traps in its spool that it accepted — and, for a
-- proxy's batch, acknowledged — but never classified. When that pod comes back it is a standby and
-- cannot classify them, so it hands them over here, in the same transaction that moves its own
-- spool cursor past them, and the leader appends them to its spool. Each record once: the key is
-- the spool's identity and the record's number in it. The payload is the spool record as it was,
-- with the time the trap arrived, so a late record cannot pass for a new one (`store/alarms.py`).
--
-- `appliance_instance`: each appliance process on this schema as it last reported itself, so the
-- leader can say whether a standby is there to take over, and since when each one holds its role.

CREATE TABLE spool_handoff (
    spool     text COLLATE "C" NOT NULL CHECK (spool ~ '^[0-9a-f]{32}$'),
    seq       bigint      NOT NULL CHECK (seq > 0),
    payload   bytea       NOT NULL CHECK (octet_length(payload) BETWEEN 1 AND 262144),
    handed_by text COLLATE "C" NOT NULL CHECK (length(handed_by) BETWEEN 1 AND 253),
    handed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (spool, seq)
);

CREATE TABLE appliance_instance (
    name    text COLLATE "C" PRIMARY KEY CHECK (length(name) BETWEEN 1 AND 253),
    role    text COLLATE "C" NOT NULL CHECK (role IN ('leader', 'standby')),
    since   timestamptz NOT NULL,
    seen_at timestamptz NOT NULL,
    version text COLLATE "C" NOT NULL CHECK (length(version) BETWEEN 1 AND 40),
    CHECK (seen_at >= since)
);

COMMENT ON TABLE spool_handoff IS 'Trap records a standby found unclassified in its own spool, handed to the leader once each (ADR #542).';
COMMENT ON TABLE appliance_instance IS 'Each appliance process on this schema, leader or standby, as it last reported itself (ADR #542).';
