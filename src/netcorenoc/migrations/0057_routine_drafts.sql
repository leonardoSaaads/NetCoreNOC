-- ADR #539: a routine's draft is kept on the server while it is checked. Forward-only.
--
-- An agent wrote a routine by sending the whole tree to `noc_check_playbook`, reading the first
-- thing wrong, and sending the whole tree again — once per fix, and once more to store it. Each
-- send is output the model writes and input every later turn reads again: the largest cost of a
-- routine written by an agent. The check now keeps what it checked as a draft and answers its id;
-- the next check sends only what changes (a JSON merge patch, RFC 7396) and the write names the
-- draft instead of carrying the tree.
--
-- A draft is its author's alone (`owner_ref`, `user:<id>` or `token:<id>`): another caller's draft
-- answers as one that does not exist. It is scratch, not a record: the write that stores it drops
-- it, an author keeps at most 20, and one untouched for a day is gone. `playbook_id` and
-- `base_version` name the routine and version a draft was taken from, so an update from a draft
-- refuses a routine that changed under it instead of overwriting the change.

CREATE TABLE noc_playbook_draft (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_ref    text COLLATE "C" NOT NULL CHECK (owner_ref ~ '^(user|token):[0-9]+$'),
    playbook_id  bigint REFERENCES noc_playbook (id),
    base_version integer CHECK (base_version >= 1),
    document     text COLLATE "C" NOT NULL CHECK (length(document) <= 65536),
    updated_at   timestamptz NOT NULL,
    CHECK ((playbook_id IS NULL) = (base_version IS NULL))
);

-- An author's drafts, newest first: the read by id checks the owner, the prune keeps the newest.
CREATE INDEX noc_playbook_draft_owner_idx ON noc_playbook_draft (owner_ref, updated_at DESC);

COMMENT ON TABLE noc_playbook_draft IS 'A routine being checked, its author''s alone; dropped when stored, after a day, or past 20 (ADR #539).';
