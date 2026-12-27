-- 0065: a case's ticket in its customer's own desk (ADR #584). Forward-only, additive.
--
-- A plugin could open an issue and comment on it; what happened to it afterwards stayed there. A
-- case and its ticket are now one row, read again while the case is not closed:
--
-- 1. `plugin_ticket` — which ticket of which plugin is a case's, and how it was when last read. One
--    for each plugin and case; two cases may share a ticket. The customer of the case and of the
--    plugin are compared in every statement that reads or writes one (`store/plugins/tickets.py`),
--    so a case that comes to touch a second customer's equipment shows and follows none.
--
-- 2. The queue's reason `customer_ticket`: a case that waited is back because its ticket was closed
--    there, or came back.

CREATE TABLE plugin_ticket (
    plugin_id    integer NOT NULL REFERENCES plugin (id) ON DELETE CASCADE,
    situation_id bigint  NOT NULL REFERENCES noc_case (situation_id) ON DELETE CASCADE,
    ticket       text COLLATE "C" NOT NULL CHECK (length(ticket) BETWEEN 1 AND 400),
    name         text COLLATE "C" NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
    url          text COLLATE "C" NOT NULL DEFAULT ''
                 CHECK (length(url) <= 1000 AND (url = '' OR url ~ '^https?://')),
    status       text COLLATE "C" NOT NULL DEFAULT '' CHECK (length(status) <= 120),
    state        text COLLATE "C" CHECK (state IN ('open', 'over', 'missing')),
    mark         text COLLATE "C" NOT NULL DEFAULT '' CHECK (length(mark) <= 200),
    linked_at    timestamptz NOT NULL,
    seen_at      timestamptz,
    PRIMARY KEY (plugin_id, situation_id),
    CHECK (state IS NULL OR seen_at IS NOT NULL)
);
CREATE INDEX idx_plugin_ticket_case ON plugin_ticket (situation_id);

ALTER TABLE noc_case_cycle DROP CONSTRAINT noc_case_cycle_reason_check;
ALTER TABLE noc_case_cycle ADD CONSTRAINT noc_case_cycle_reason_check
    CHECK (reason IN ('opened', 'automation', 'customer_post', 'next_update', 'released',
                      'escalated', 'alarm', 'access', 'customer_email', 'customer_ticket'));

COMMENT ON TABLE plugin_ticket IS 'A case''s ticket in its customer''s own desk, as it was when last read (ADR #584).';
COMMENT ON COLUMN plugin_ticket.ticket IS 'What names it in the other side''s requests; never changes there.';
COMMENT ON COLUMN plugin_ticket.name IS 'What people call it, as in NOC-12.';
COMMENT ON COLUMN plugin_ticket.state IS 'Open, over or not there; NULL until it is read for the first time.';
COMMENT ON COLUMN plugin_ticket.mark IS 'What the other side said when it last changed: its notes are asked for only when this differs.';
COMMENT ON COLUMN plugin_ticket.linked_at IS 'What was written on it before then is not the case''s.';
