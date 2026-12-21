-- 0062: a backup or a restore drill asked for from the console, taken by the backup service
-- (ADR #556). Forward-only, additive.
--
-- Settings → System → Availability offers "Back up now" and "Rehearse a restore" beside the check
-- that is overdue. On Kubernetes the appliance creates CloudNativePG's own `Backup`. On Docker
-- Compose it holds no Docker socket and no superuser, so it cannot run either itself: it asks, in
-- one row per kind, and the backup service (`deploy/backup/netcorenoc-backup.sh`, which already has
-- the tools, the backup volume and a role that reads every table) looks every 30 s, takes the
-- request through `take_backup_request()` and records what it ran in `backup_run` as always.
--
-- One row per kind: asking again while a request waits changes nothing, and a newer request
-- replaces one already taken. `taken_at` is when the service took it; the result is the newest
-- `backup_run` of that kind finished after `requested_at`.

CREATE TABLE backup_request (
    kind         text COLLATE "C" PRIMARY KEY CHECK (kind IN ('backup', 'restore_drill')),
    requested_by text COLLATE "C" NOT NULL CHECK (length(requested_by) BETWEEN 1 AND 120),
    requested_at timestamptz NOT NULL,
    taken_at     timestamptz,
    CHECK (taken_at IS NULL OR taken_at >= requested_at)
);

-- The backup service takes the oldest request waiting, once: as `netcorenoc_backup`, which holds no
-- UPDATE on any table. SECURITY DEFINER with this schema's search path, as `record_backup_run`.
-- `requested_at` is the appliance's clock and `now()` the server's: never earlier than the request.
CREATE FUNCTION take_backup_request()
RETURNS text
LANGUAGE sql SECURITY DEFINER SET search_path FROM CURRENT AS $$
    UPDATE backup_request SET taken_at = greatest(now(), requested_at)
    WHERE kind = (SELECT kind FROM backup_request WHERE taken_at IS NULL
                  ORDER BY requested_at LIMIT 1 FOR UPDATE SKIP LOCKED)
    RETURNING kind
$$;
REVOKE ALL ON FUNCTION take_backup_request() FROM PUBLIC;

COMMENT ON TABLE backup_request IS 'A backup or restore drill asked for from the console, one row per kind, until the backup service takes it (ADR #556).';
COMMENT ON COLUMN backup_request.taken_at IS 'When the backup service took the request; NULL while it waits (ADR #556).';
COMMENT ON FUNCTION take_backup_request() IS 'The backup service takes the oldest waiting request, once; NULL when none waits (ADR #556).';
