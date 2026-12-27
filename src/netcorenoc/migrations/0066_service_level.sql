-- 0066: a customer's service level, when somebody turns it on (ADR #587), and whose a closed case
-- was (ADR #586). Forward-only, additive.
--
-- Every customer's contract measures its circuits its own way, so what is kept is only what all of
-- them start from: when a circuit was down, and how much of it counts.
--
-- 1. `noc_sla` — whether a customer has it on, what its contract asks (`goals`, a JSON list that
--    `engine/noc/sla.py` reads) and the zone its months begin in. No row, no service level.
--
-- 2. `noc_outage` — one circuit, down from then to then. One put on a case ends when the case is
--    restored (`follows`) until a person writes its end; a trigger keeps it, as one keeps the case's
--    own restore clock, so no path can forget. A case merged into another takes its outages along.
--
-- 3. `noc_case.customers` — whose elements a case had the day it closed. Its alarms are pruned with
--    time and an element changes hands; the record of what happened does not.

CREATE TABLE noc_sla (
    organization_id integer PRIMARY KEY REFERENCES organization (id),
    enabled         boolean NOT NULL,
    goals           text COLLATE "C" NOT NULL DEFAULT '[]' CHECK (length(goals) <= 8000),
    zone            text COLLATE "C" NOT NULL DEFAULT 'UTC' CHECK (length(zone) BETWEEN 1 AND 64),
    begins          text COLLATE "C" NOT NULL DEFAULT 'alarm' CHECK (begins IN ('alarm', 'case')),
    since           timestamptz NOT NULL,
    version         integer NOT NULL DEFAULT 1,
    updated_at      timestamptz NOT NULL,
    updated_by      text COLLATE "C" NOT NULL
);

CREATE TABLE noc_outage (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    circuit_id   bigint NOT NULL REFERENCES noc_circuit (id) ON DELETE CASCADE,
    situation_id bigint REFERENCES noc_case (situation_id) ON DELETE SET NULL,
    began_at     timestamptz NOT NULL,
    ended_at     timestamptz,
    follows      boolean NOT NULL DEFAULT false,
    counts       boolean NOT NULL DEFAULT true,
    less_s       double precision NOT NULL DEFAULT 0 CHECK (less_s >= 0),
    reason       text COLLATE "C" NOT NULL DEFAULT ''
                 CHECK (reason IN ('', 'maintenance', 'customer', 'force_majeure', 'other')),
    note         text COLLATE "C" NOT NULL DEFAULT '' CHECK (length(note) <= 500),
    version      integer NOT NULL DEFAULT 1,
    created_at   timestamptz NOT NULL,
    created_by   text COLLATE "C" NOT NULL,
    updated_at   timestamptz NOT NULL,
    updated_by   text COLLATE "C" NOT NULL,
    UNIQUE (circuit_id, situation_id),
    CHECK (ended_at IS NULL OR ended_at >= began_at)
);
CREATE INDEX idx_noc_outage_circuit ON noc_outage (circuit_id, began_at);
CREATE INDEX idx_noc_outage_case ON noc_outage (situation_id) WHERE situation_id IS NOT NULL;

CREATE FUNCTION noc_outage_follows_case() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    target noc_case%ROWTYPE;
BEGIN
    IF NEW.resolution = 'merged' THEN
        SELECT c.* INTO target FROM situation s JOIN noc_case c ON c.situation_id = s.merged_into
        WHERE s.id = NEW.situation_id;
        IF NOT FOUND THEN  -- nobody works the other one: still down, until a person says
            UPDATE noc_outage SET follows = false
            WHERE situation_id = NEW.situation_id AND follows;
            RETURN NULL;
        END IF;
        UPDATE noc_outage o SET situation_id = target.situation_id,
            ended_at = CASE WHEN target.restored_at IS NOT NULL
                       THEN GREATEST(o.began_at, target.restored_at) END
        WHERE o.situation_id = NEW.situation_id AND o.follows AND NOT EXISTS (
            SELECT 1 FROM noc_outage t
            WHERE t.circuit_id = o.circuit_id AND t.situation_id = target.situation_id);
    END IF;
    UPDATE noc_outage SET ended_at = CASE WHEN NEW.restored_at IS NOT NULL
                                     THEN GREATEST(began_at, NEW.restored_at) END
    WHERE situation_id = NEW.situation_id AND follows;
    RETURN NULL;
END
$$;
CREATE TRIGGER noc_outage_follows_case AFTER UPDATE OF status ON noc_case
    FOR EACH ROW WHEN (OLD.restored_at IS DISTINCT FROM NEW.restored_at)
    EXECUTE FUNCTION noc_outage_follows_case();

ALTER TABLE noc_case ADD COLUMN customers integer[];
CREATE FUNCTION noc_case_keeps_customers() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.customers := ARRAY(
        SELECT DISTINCT COALESCE(n.organization_id, b.organization_id)
        FROM situation_alarm m JOIN alarm a ON a.id = m.alarm_id JOIN ne n ON n.id = a.ne_id
        JOIN broker b ON b.id = n.broker_id WHERE m.situation_id = NEW.situation_id ORDER BY 1);
    RETURN NEW;
END
$$;
CREATE TRIGGER noc_case_keeps_customers BEFORE UPDATE OF status ON noc_case
    FOR EACH ROW WHEN (NEW.status = 'closed' AND OLD.status <> 'closed')
    EXECUTE FUNCTION noc_case_keeps_customers();

COMMENT ON TABLE noc_sla IS 'A customer''s service level: whether it is on, and what its contract asks (ADR #587).';
COMMENT ON COLUMN noc_sla.goals IS 'A JSON list: what is measured, its limit, over how many months, of which circuits.';
COMMENT ON COLUMN noc_sla.begins IS 'When an outage put on a case begins: at the first alarm of its situation, or when the case was opened.';
COMMENT ON COLUMN noc_sla.since IS 'When it was last turned on: before then, only what a person wrote by hand.';
COMMENT ON TABLE noc_outage IS 'A circuit, down from then to then, and how much of it counts (ADR #587).';
COMMENT ON COLUMN noc_outage.follows IS 'Its end is its case''s restoration, until a person writes one.';
COMMENT ON COLUMN noc_outage.counts IS 'False when none of it counts: planned maintenance, the customer''s own side.';
COMMENT ON COLUMN noc_outage.less_s IS 'How much of it does not count: the wait for access to the site.';
COMMENT ON COLUMN noc_case.customers IS 'Whose elements were in it the day it closed (ADR #586); NULL until then.';
COMMENT ON FUNCTION noc_outage_follows_case() IS 'Trigger: ends a circuit''s outage when its case is restored, or moves it to the case that took it in.';
COMMENT ON FUNCTION noc_case_keeps_customers() IS 'Trigger: writes on a closing case whose elements were in it.';
