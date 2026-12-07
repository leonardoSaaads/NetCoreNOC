-- ADR #524: a closed case is frozen. Forward-only.
--
-- A case is closed a day after it was resolved with nothing since (`case_ops.close`). From then on
-- it is a record: what the customer was told, who worked it, how it ended. Until now its feed
-- still took posts and its customer update could still be sent, so a record a customer may already
-- have read could grow after the fact. The application refuses every act on a closed case with a
-- 409; these triggers are the floor under that, so no path added later — a loop, an agent's tool,
-- a script against the database — can change one.
--
-- * `noc_case`: a closed row is not updated. It may still be deleted, as a customer's end or the
--   retention deletes every row of a case together.
-- * its feed, its per-customer summaries and its queue cycles take no new row.

CREATE FUNCTION noc_case_closed_is_frozen() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM noc_case WHERE situation_id = NEW.situation_id AND status = 'closed')
    THEN
        RAISE EXCEPTION 'case % is closed', NEW.situation_id
            USING ERRCODE = 'restrict_violation', DETAIL = 'a closed case is frozen';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER noc_case_closed_unchanged BEFORE UPDATE ON noc_case
    FOR EACH ROW WHEN (OLD.status = 'closed')
    EXECUTE FUNCTION forbid_change('a closed case is frozen');
CREATE TRIGGER noc_case_post_closed BEFORE INSERT ON noc_case_post
    FOR EACH ROW EXECUTE FUNCTION noc_case_closed_is_frozen();
CREATE TRIGGER noc_case_summary_closed BEFORE INSERT OR UPDATE ON noc_case_summary
    FOR EACH ROW EXECUTE FUNCTION noc_case_closed_is_frozen();
CREATE TRIGGER noc_case_cycle_closed BEFORE INSERT ON noc_case_cycle
    FOR EACH ROW EXECUTE FUNCTION noc_case_closed_is_frozen();
