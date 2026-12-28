-- 0069: any file in a case, not only a trace or a picture (ADR #602). Forward-only, additive.
--
-- 1. `noc_case_file.kind` says how the case shows it: a trace, a picture, text, JSON, or bytes to
--    download. What it is called is in `about`, from a table (`engine/noc/filetypes.py`), so a new
--    kind of file changes no schema. A file may be 12 MiB, as a customer's document may.
--
-- 2. `host` — the device it came from; empty for one a person attached or a plugin gave. With the
--    name it finds the one before, to show what changed in a configuration.
--
-- 3. A file somebody attached by mistake can be taken out: its bytes go, and the row stays with who
--    did it and when. That is the only change a row takes, and it is made once.

ALTER TABLE noc_case_file DROP CONSTRAINT noc_case_file_kind_check;
ALTER TABLE noc_case_file ADD CONSTRAINT noc_case_file_kind_check
    CHECK (kind IN ('otdr', 'image', 'text', 'json', 'data'));
ALTER TABLE noc_case_file DROP CONSTRAINT noc_case_file_size_check;
ALTER TABLE noc_case_file ADD CONSTRAINT noc_case_file_size_check
    CHECK (size BETWEEN 1 AND 12582912);
ALTER TABLE noc_case_file ADD COLUMN host text COLLATE "C" NOT NULL DEFAULT ''
    CHECK (length(host) <= 253);
ALTER TABLE noc_case_file ADD COLUMN removed_at timestamptz;
ALTER TABLE noc_case_file ADD COLUMN removed_by text COLLATE "C";
ALTER TABLE noc_case_file ALTER COLUMN content DROP NOT NULL;
ALTER TABLE noc_case_file ADD CONSTRAINT noc_case_file_removed_check
    CHECK ((content IS NULL) = (removed_at IS NOT NULL)
       AND (removed_at IS NULL) = (removed_by IS NULL));
CREATE INDEX idx_noc_case_file_before ON noc_case_file (host, name, id DESC);

CREATE FUNCTION noc_case_file_kept() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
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
DROP TRIGGER noc_case_file_append_only ON noc_case_file;
CREATE TRIGGER noc_case_file_kept BEFORE UPDATE OR DELETE ON noc_case_file
    FOR EACH ROW EXECUTE FUNCTION noc_case_file_kept();

COMMENT ON FUNCTION noc_case_file_kept() IS 'A file is evidence: a row changes once, when somebody takes its bytes out.';
COMMENT ON TABLE noc_case_file IS 'A file in a case (ADR #602); in a text, secrets are hidden before it is stored (ADR #603).';
COMMENT ON COLUMN noc_case_file.kind IS 'How the case shows it: otdr, image, text, json or data (bytes to download).';
COMMENT ON COLUMN noc_case_file.about IS 'JSON: what a list shows of it — what it is called, its lines, how many secrets were hidden; of a trace, where the fibre ends.';
COMMENT ON COLUMN noc_case_file.host IS 'The device it came from; empty for one a person or a plugin gave.';
COMMENT ON COLUMN noc_case_file.removed_at IS 'When somebody took it out: its bytes are gone and the row says so.';
COMMENT ON COLUMN noc_case_file.removed_by IS 'Who took it out.';
