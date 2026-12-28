-- 0068: the NOC is asked once to confirm that a fault is over (ADR #601). Forward-only, additive.
--
-- `noc_case.confirm_asked_at` — when the case was last set to `validate`. The case loop asks when the
-- situation resolves, and only then: a case taken back to be confirmed, or to wait for its RCA, stays
-- where its owner put it. Kept by a trigger on the status, as `restored_at` is (0036), so that no path
-- can forget it.

ALTER TABLE noc_case ADD COLUMN confirm_asked_at timestamptz;

CREATE FUNCTION noc_case_confirm_asked() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.confirm_asked_at := NEW.status_at;
    RETURN NEW;
END
$$;

CREATE TRIGGER noc_case_confirm_asked BEFORE UPDATE OF status ON noc_case
    FOR EACH ROW WHEN (NEW.status = 'validate' AND OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION noc_case_confirm_asked();

UPDATE noc_case SET confirm_asked_at = status_at WHERE status = 'validate';

COMMENT ON COLUMN noc_case.confirm_asked_at IS 'When the NOC was last asked to confirm that its situation is over (ADR #601).';
COMMENT ON FUNCTION noc_case_confirm_asked() IS 'Trigger: writes when a case is set to validate.';
