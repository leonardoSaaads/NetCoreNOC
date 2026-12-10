-- 0058: availability — what was backed up, what was rehearsed, and a broker gone quiet (ADR #540).
-- Forward-only and additive.
--
-- A backup nobody restored is a hope, and an appliance that cannot say when it was last backed up
-- or last restored cannot warn that it is overdue. `backup_run` is that record: each backup the
-- appliance takes (`netcorenoc backup`), each one a sidecar or a timer takes (`netcorenoc
-- availability record`), each restore rehearsed on a fresh host, timed, and each check that the
-- two key files kept apart still open this database. Append-only: a record of what could be
-- restored is evidence, and the runtime role holds no UPDATE or DELETE on it (`grant_runtime`).
--
-- `broker.silence_alert_s`: a broker whose network has sent nothing for this long raises a warning
-- — a proxy that lost its link, a firewall change, a router that stopped sending traps. NULL is no
-- alert, the default: a quiet lab network is not an outage. Five minutes to seven days.

CREATE TABLE backup_run (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind        text COLLATE "C" NOT NULL
                CHECK (kind IN ('backup', 'base_backup', 'restore_drill', 'key_check')),
    tool        text COLLATE "C" NOT NULL CHECK (tool ~ '^[a-z0-9][a-z0-9_.+-]{0,39}$'),
    started_at  timestamptz NOT NULL,
    finished_at timestamptz NOT NULL,
    ok          boolean     NOT NULL,
    bytes       bigint CHECK (bytes IS NULL OR bytes >= 0),
    detail      text COLLATE "C" NOT NULL DEFAULT '' CHECK (length(detail) <= 2000),
    recorded_by text COLLATE "C" NOT NULL CHECK (length(recorded_by) BETWEEN 1 AND 120),
    recorded_at timestamptz NOT NULL,
    CHECK (finished_at >= started_at)
);
-- The newest of each kind: what Settings → Availability and the overdue warnings read.
CREATE INDEX idx_backup_run_kind ON backup_run (kind, finished_at DESC);
CREATE TRIGGER backup_run_append_only BEFORE UPDATE OR DELETE ON backup_run
    FOR EACH ROW EXECUTE FUNCTION forbid_change('a backup record is evidence of what could be restored');
CREATE TRIGGER backup_run_no_truncate BEFORE TRUNCATE ON backup_run
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_truncate();

-- The backup service records its runs through this one function, as `netcorenoc_backup`: a role that
-- may read for `pg_dump`, stream WAL, and execute this — and write nothing else (`db migrate` grants
-- it when NETCORENOC_DB_BACKUP_ROLE names it; deploy/postgres/20-netcorenoc-backup.sql makes it).
-- SECURITY DEFINER, so the role needs no INSERT on the table; `recorded_by` is the session's own
-- role, never a value the caller chose; `search_path` is this schema's, fixed when it is created.
CREATE FUNCTION record_backup_run(p_kind text, p_tool text, p_started double precision,
                                  p_finished double precision, p_ok boolean, p_bytes bigint,
                                  p_detail text)
RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path FROM CURRENT AS $$
    INSERT INTO backup_run (kind, tool, started_at, finished_at, ok, bytes, detail, recorded_by,
                            recorded_at)
    VALUES (p_kind, p_tool, to_timestamp(p_started), to_timestamp(p_finished), p_ok, p_bytes,
            left(coalesce(p_detail, ''), 2000), left(session_user, 120), now())
    RETURNING id
$$;
REVOKE ALL ON FUNCTION record_backup_run(text, text, double precision, double precision, boolean,
                                         bigint, text) FROM PUBLIC;

ALTER TABLE broker ADD COLUMN silence_alert_s integer
    CHECK (silence_alert_s IS NULL OR silence_alert_s BETWEEN 300 AND 604800);

COMMENT ON TABLE backup_run IS 'Backups, restore drills and key checks, as run; append-only evidence of what could be restored (ADR #540).';
COMMENT ON COLUMN broker.silence_alert_s IS 'Warn when this broker''s network sent no trap for this long; NULL is no alert (ADR #540).';
COMMENT ON FUNCTION record_backup_run(text, text, double precision, double precision, boolean, bigint, text) IS 'The backup service''s one write: records a run as the calling role (ADR #540).';
