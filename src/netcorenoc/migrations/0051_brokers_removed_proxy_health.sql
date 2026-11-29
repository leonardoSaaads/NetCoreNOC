-- ADRs #511-#520: removed brokers, proxy health, autonomy per broker, agents read what is released,
-- mentions, agents that advise, runs resumed after a busy provider. Forward-only.
--
-- A broker that never received anything may be removed. Its row could not be deleted: as soon as
-- the broker exists its lane appends its decider's mode and its league's decisions, and those
-- tables are append-only (`0031`, `0032`) — the history of what the appliance decided is never
-- rewritten. The delete failed on the foreign key, and the console said "internal error".
--
-- So a removed broker keeps its row, switched off, with who removed it and when. Nothing routes to
-- it, nothing lists it, its proxy's token opens nothing, and its name, slug and port are free for a
-- new broker: they are unique among the brokers that exist, not among every broker that ever did.

ALTER TABLE broker ADD COLUMN removed_at timestamptz;
ALTER TABLE broker ADD COLUMN removed_by text COLLATE "C"
    CHECK (removed_by IS NULL OR length(removed_by) <= 200);
ALTER TABLE broker ADD CONSTRAINT broker_removed_is_off
    CHECK (removed_at IS NULL OR (NOT enabled AND NOT is_default AND removed_by IS NOT NULL));

ALTER TABLE broker DROP CONSTRAINT broker_name_key;
ALTER TABLE broker DROP CONSTRAINT broker_slug_key;
ALTER TABLE broker DROP CONSTRAINT broker_udp_port_key;
CREATE UNIQUE INDEX ux_broker_name ON broker (name) WHERE removed_at IS NULL;
CREATE UNIQUE INDEX ux_broker_slug ON broker (slug) WHERE removed_at IS NULL;
CREATE UNIQUE INDEX ux_broker_udp_port ON broker (udp_port) WHERE removed_at IS NULL;

-- ADR #512: what a proxy reports about itself, as Zabbix's proxy reports its queue. Its heartbeat
-- carries how many traps wait on its disk and how many it dropped (a full buffer), and its host
-- name; `netcorenoc-proxy test` sends a probe whose identifier the broker's page shows, so the
-- person at the console sees the same test arrive.
ALTER TABLE broker ADD COLUMN proxy_host text COLLATE "C"
    CHECK (proxy_host IS NULL OR length(proxy_host) <= 64);
ALTER TABLE broker ADD COLUMN proxy_backlog bigint CHECK (proxy_backlog IS NULL OR proxy_backlog >= 0);
ALTER TABLE broker ADD COLUMN proxy_dropped bigint CHECK (proxy_dropped IS NULL OR proxy_dropped >= 0);
ALTER TABLE broker ADD COLUMN proxy_probe text COLLATE "C"
    CHECK (proxy_probe IS NULL OR proxy_probe ~ '^[A-Za-z0-9_-]{1,40}$');
ALTER TABLE broker ADD COLUMN proxy_probe_at timestamptz;

-- ADR #515: an AI agent reads only what a person released to it, and serves only the customers it
-- was hired for. A customer's contacts, documents and circuits are each off for agents until
-- someone working cases switches them on — as a credential is for leases (ADR #457). What
-- existed before this migration starts off too: privacy is the default, and the console says so.
ALTER TABLE noc_contact ADD COLUMN agent_visible boolean NOT NULL DEFAULT false;
ALTER TABLE noc_customer_doc ADD COLUMN agent_visible boolean NOT NULL DEFAULT false;
ALTER TABLE noc_circuit ADD COLUMN agent_visible boolean NOT NULL DEFAULT false;
-- The customers an agent serves; NULL: every customer the NOC serves.
ALTER TABLE noc_agent ADD COLUMN customers integer[]
    CHECK (customers IS NULL OR cardinality(customers) BETWEEN 1 AND 500);

-- ADR #514: autonomy is each broker's own, as its decider and its judge already are (ADR #495).
-- Every broker starts from the one setting every broker had; the Default broker keeps the rows.
ALTER TABLE autonomy_setting ADD COLUMN broker_id integer NOT NULL DEFAULT 1 REFERENCES broker (id);
CREATE INDEX idx_autonomy_setting_broker ON autonomy_setting (broker_id, id);
INSERT INTO autonomy_setting (grouping, naming, closing, severity, agreement_floor, "window",
                              min_judged, confidence_floor, set_by, set_at, reason, broker_id)
SELECT s.grouping, s.naming, s.closing, s.severity, s.agreement_floor, s."window", s.min_judged,
       s.confidence_floor, 'migration', now(),
       'autonomy became each broker''s own: this broker starts from the setting all had', b.id
  FROM (SELECT * FROM autonomy_setting ORDER BY id DESC LIMIT 1) s
 CROSS JOIN broker b
 WHERE NOT b.is_default AND b.removed_at IS NULL;

-- ADR #518: mentions in a case's feed. A mentioned agent is woken about the case (a run of its
-- own trigger); a mentioned person finds it under the bell until they read it.
ALTER TABLE noc_agent_run DROP CONSTRAINT noc_agent_run_trigger_check;
ALTER TABLE noc_agent_run ADD CONSTRAINT noc_agent_run_trigger_check
    CHECK (trigger IN ('timer', 'assignment', 'on_demand', 'escalation', 'external', 'mention',
                       'resume'));
CREATE TABLE noc_notification (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      integer NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    kind         text COLLATE "C" NOT NULL CHECK (kind IN ('mention')),
    situation_id bigint REFERENCES noc_case (situation_id),
    post_id      bigint,
    actor        text COLLATE "C" NOT NULL CHECK (length(actor) <= 200),
    text         text COLLATE "C" NOT NULL CHECK (length(text) <= 400),
    created_at   timestamptz NOT NULL,
    read_at      timestamptz
);
CREATE INDEX idx_noc_notification_user ON noc_notification (user_id, read_at, id DESC);

-- ADR #519: an agent that advises — it reads, posts and mentions, and never takes or works a case,
-- so it is never an entry agent either.
ALTER TABLE noc_agent ADD COLUMN advises boolean NOT NULL DEFAULT false;
ALTER TABLE noc_agent ADD CONSTRAINT noc_agent_advisor_takes_nothing CHECK (NOT (advises AND entry));

-- ADR #520: a run a busy provider cut short is queued again (trigger `resume`), not before the pause
-- the provider asked for.
ALTER TABLE noc_agent_run ADD COLUMN not_before timestamptz;
