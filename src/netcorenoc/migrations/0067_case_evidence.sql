-- 0067: what a routine puts in a case beside its words (ADRs #594, #595). Forward-only, additive.
--
-- 1. `noc_case_reading` — a number read on a device: optical power, OSNR, error rate, the distance
--    to the end of a fibre, with the limits it should have kept when it was read. `value` is NULL
--    when the device answered without it (its signal lost), which is a finding too. Rows and not a
--    column of the post, so that a case can show how one of them moved.
--
-- 2. `noc_case_file` — an OTDR trace or a picture, as the bytes that came. What it is was decided
--    from them (`engine/noc/casefiles.py`); `about` is what a list shows without reading them.
--
-- Both belong to a post, are read by whoever may read it, and are evidence as it is: never changed
-- and never deleted, like the feed.

CREATE TABLE noc_case_reading (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    situation_id bigint NOT NULL REFERENCES noc_case (situation_id),
    post_id      bigint NOT NULL REFERENCES noc_case_post (id),
    host         text COLLATE "C" NOT NULL CHECK (length(host) <= 253),
    name         text COLLATE "C" NOT NULL CHECK (length(name) BETWEEN 1 AND 40),
    label        text COLLATE "C" NOT NULL CHECK (length(label) BETWEEN 1 AND 40),
    value        double precision,
    unit         text COLLATE "C" NOT NULL DEFAULT '' CHECK (length(unit) <= 12),
    low          double precision,
    high         double precision,
    taken_at     timestamptz NOT NULL
);
CREATE INDEX idx_noc_case_reading_case ON noc_case_reading (situation_id, id DESC);
CREATE INDEX idx_noc_case_reading_post ON noc_case_reading (post_id);

CREATE TABLE noc_case_file (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    situation_id bigint NOT NULL REFERENCES noc_case (situation_id),
    post_id      bigint NOT NULL REFERENCES noc_case_post (id),
    kind         text COLLATE "C" NOT NULL CHECK (kind IN ('otdr', 'image')),
    name         text COLLATE "C" NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    mime         text COLLATE "C" NOT NULL
                 CHECK (mime IN ('application/octet-stream', 'image/png', 'image/jpeg')),
    size         integer NOT NULL CHECK (size BETWEEN 1 AND 4194304),
    sha256       text COLLATE "C" NOT NULL CHECK (length(sha256) = 64),
    content      bytea NOT NULL,
    about        text COLLATE "C" NOT NULL CHECK (length(about) <= 4000),
    created_at   timestamptz NOT NULL
);
CREATE INDEX idx_noc_case_file_case ON noc_case_file (situation_id);
CREATE INDEX idx_noc_case_file_post ON noc_case_file (post_id);

CREATE TRIGGER noc_case_reading_append_only BEFORE UPDATE OR DELETE ON noc_case_reading
    FOR EACH ROW EXECUTE FUNCTION forbid_change('a reading is evidence of what a device answered');
CREATE TRIGGER noc_case_file_append_only BEFORE UPDATE OR DELETE ON noc_case_file
    FOR EACH ROW EXECUTE FUNCTION forbid_change('a file is evidence of what a device answered');

COMMENT ON TABLE noc_case_reading IS 'A number a routine read on a device for a case, with the limits it should have kept (ADR #594).';
COMMENT ON COLUMN noc_case_reading.value IS 'NULL when the device answered without it.';
COMMENT ON TABLE noc_case_file IS 'An OTDR trace or a picture a routine brought into a case, as its bytes came (ADR #595).';
COMMENT ON COLUMN noc_case_file.about IS 'JSON: what a list shows of it — the ends, the wavelength, where the fibre ends — read from its bytes.';
