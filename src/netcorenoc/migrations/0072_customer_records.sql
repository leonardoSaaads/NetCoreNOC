-- Migration 0072: how long each customer's closed cases are kept, and whose each audit row is
-- (ADR #611).
--
-- 1. **`customer_keeping`**: for how many days after a case closes its files, and what was written
--    in it, are kept. None: for good, as it was. Nothing is erased until somebody asks for it.
-- 2. **`erase_cases`** is a function and not a privilege, as `prune_audit_log` is: it runs as the
--    schema's owner and finds by itself the cases whose time is over. The runtime role can still
--    change no post, no file and no closed case, so an injected call erases nothing early.
-- 3. **A case of several customers goes only when each one's time is over**: what one must keep,
--    another's rule does not take.
-- 4. **What stays**: the case's row, with its dates, priority, cause and how it ended, and its
--    outages. The service level and the NOC's figures are computed from them.
-- 5. **`audit_log.customers`**: whom a row is about, kept with it and under its hash, so a customer
--    can be shown its own rows. Rows written before this have none, and their hashes do not change.

CREATE TABLE customer_keeping (
    organization_id integer PRIMARY KEY REFERENCES organization (id) ON DELETE CASCADE,
    files_days integer CHECK (files_days BETWEEN 30 AND 3650),
    cases_days integer CHECK (cases_days BETWEEN 30 AND 3650),
    updated_at timestamptz NOT NULL,
    updated_by text COLLATE "C" NOT NULL CHECK (length(updated_by) <= 160)
);
ALTER TABLE customer_keeping ENABLE ROW LEVEL SECURITY;
CREATE POLICY customer_rows ON customer_keeping USING (
    (SELECT every_customer()) OR organization_id = ANY ((SELECT customers_told())::integer[]));

ALTER TABLE noc_case ADD COLUMN erased_at timestamptz;
CREATE INDEX idx_noc_case_kept ON noc_case (status_at) WHERE status = 'closed' AND erased_at IS NULL;

ALTER TABLE audit_log ADD COLUMN customers integer[];
CREATE INDEX idx_audit_log_customers ON audit_log USING gin (customers) WHERE customers IS NOT NULL;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY customer_rows ON audit_log USING (
    (SELECT every_customer()) OR customers && (SELECT customers_told()));

-- The two guards that say no to everybody say yes to `erase_cases`: inside it, and as the
-- tables' owner, which is whom it runs as.
CREATE OR REPLACE FUNCTION forbid_change() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF TG_OP = 'DELETE' AND TG_TABLE_NAME = 'audit_log'
       AND current_setting('netcorenoc.prune', true) = 'audit_log' THEN
        RETURN OLD;
    END IF;
    IF current_setting('netcorenoc.prune', true) = 'case' AND TG_TABLE_NAME IN
       ('noc_case', 'noc_case_post', 'noc_case_reading', 'noc_agent_run_step')
       AND (SELECT relowner FROM pg_class WHERE oid = TG_RELID) = current_user::regrole THEN
        RETURN CASE TG_OP WHEN 'DELETE' THEN OLD ELSE NEW END;
    END IF;
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation', DETAIL = TG_ARGV[0];
END
$$;
CREATE OR REPLACE FUNCTION noc_case_file_kept() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('netcorenoc.prune', true) = 'case'
       AND (SELECT relowner FROM pg_class WHERE oid = TG_RELID) = current_user::regrole THEN
        RETURN OLD;
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.removed_at IS NULL AND NEW.removed_at IS NOT NULL
       AND (NEW.id, NEW.situation_id, NEW.post_id, NEW.kind, NEW.name, NEW.mime, NEW.size,
            NEW.sha256, NEW.about, NEW.created_at, NEW.host)
         IS NOT DISTINCT FROM
           (OLD.id, OLD.situation_id, OLD.post_id, OLD.kind, OLD.name, OLD.mime, OLD.size,
            OLD.sha256, OLD.about, OLD.created_at, OLD.host)
    THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'a file is evidence: it may only be taken out, once'
        USING ERRCODE = 'restrict_violation';
END
$$;

CREATE FUNCTION erase_cases(what text, upto integer) RETURNS SETOF bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path FROM CURRENT AS $$
DECLARE
    sid bigint;
BEGIN
    IF what NOT IN ('files', 'cases') THEN
        RAISE EXCEPTION 'erase what?' USING ERRCODE = 'invalid_parameter_value';
    END IF;
    PERFORM set_config('netcorenoc.prune', 'case', true);
    FOR sid IN
        WITH rule AS (
            SELECT organization_id AS id, make_interval(days =>
                CASE what WHEN 'files' THEN files_days ELSE cases_days END) AS kept
            FROM customer_keeping
            WHERE CASE what WHEN 'files' THEN files_days ELSE cases_days END IS NOT NULL)
        SELECT c.situation_id FROM noc_case c
        WHERE c.status = 'closed' AND c.erased_at IS NULL AND cardinality(c.customers) > 0
          AND c.customers <@ ARRAY(SELECT rule.id FROM rule)
          AND c.status_at < now() - (
              SELECT max(rule.kept) FROM rule WHERE rule.id = ANY (c.customers))
          AND (what = 'cases' OR EXISTS (
              SELECT 1 FROM noc_case_file f
              WHERE f.situation_id = c.situation_id AND f.content IS NOT NULL))
        ORDER BY c.status_at, c.situation_id LIMIT upto FOR UPDATE OF c SKIP LOCKED
    LOOP
        IF what = 'files' THEN
            UPDATE noc_case_file SET content = NULL, removed_at = now(), removed_by = 'retention'
            WHERE situation_id = sid AND content IS NOT NULL;
        ELSE
            DELETE FROM noc_notification WHERE situation_id = sid;
            DELETE FROM noc_case_change WHERE situation_id = sid;
            DELETE FROM noc_case_reading WHERE situation_id = sid;
            DELETE FROM noc_case_file WHERE situation_id = sid;
            DELETE FROM noc_case_mail WHERE situation_id = sid;
            DELETE FROM noc_case_post WHERE situation_id = sid;
            DELETE FROM noc_case_summary WHERE situation_id = sid;
            DELETE FROM plugin_memo WHERE situation_id = sid;
            DELETE FROM plugin_ticket WHERE situation_id = sid;
            DELETE FROM plugin_delivery WHERE situation_id = sid;
            DELETE FROM noc_agent_run_step WHERE run_id IN
                (SELECT id FROM noc_agent_run WHERE situation_id = sid);
            UPDATE noc_agent_run SET summary = '', error = '' WHERE situation_id = sid;
            UPDATE noc_playbook_run SET trace = '[]' WHERE situation_id = sid;
            UPDATE noc_outage SET note = '' WHERE situation_id = sid;
            UPDATE noc_case SET title = '', description = '', executive_summary = '',
                current_analysis = '', noc_next_step = '', customer_next_step = '', solution = '',
                erased_at = now() WHERE situation_id = sid;
        END IF;
        RETURN NEXT sid;
    END LOOP;
    PERFORM set_config('netcorenoc.prune', '', true);
END
$$;
REVOKE ALL ON FUNCTION erase_cases(text, integer) FROM PUBLIC;

COMMENT ON TABLE customer_keeping IS 'How long a customer''s closed cases are kept; no row or no days: for good (ADR #611).';
COMMENT ON COLUMN customer_keeping.files_days IS 'Days after a case closes until its files'' bytes are erased.';
COMMENT ON COLUMN customer_keeping.cases_days IS 'Days after a case closes until all that was written in it is erased.';
COMMENT ON COLUMN noc_case.erased_at IS 'When what was written in it was erased, by its customers'' rules (ADR #611).';
COMMENT ON COLUMN audit_log.customers IS 'Whom the row is about, under its hash; NULL: no customer, or written before 0072.';
COMMENT ON POLICY customer_rows ON customer_keeping IS 'Seen and written only for the customers the statement was told (ADR #610).';
COMMENT ON POLICY customer_rows ON audit_log IS 'A row about no customer is the appliance''s own (ADR #610).';
COMMENT ON FUNCTION erase_cases(text, integer) IS 'Erase the files, or all that was written, of closed cases past their keeping (ADR #611).';
