-- 0073: each broker's own access to its devices, and what is read with it (ADRs #612, #613, #614).
-- Forward-only, additive.
--
-- 1. `broker_access` — what a broker signs in to its own devices with, to read them: SNMP and gNMI,
--    nothing that can change a device. It is not the NOC's vault (`noc_secret`): neither opens the
--    other, and no route gives one of these back once it is written.
--
-- 2. `broker_share` — whether the NOC of the broker's customer may read through it. Two people say
--    so, one on each side; either of them alone ends it. It names the customer it was agreed with,
--    so a broker that is given to another one is shared with nobody.
--
-- 3. `broker_collector` — the token of the gNMI collector beside a broker: its hash alone.
--
-- 4. `watched_port` — the ports a customer's circuits pass, and how each is now; `port_sample` what
--    passed there, for a week.

CREATE TABLE broker_access (
    id               integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ref              text COLLATE "C" NOT NULL UNIQUE,
    broker_id        integer NOT NULL REFERENCES broker (id) ON DELETE CASCADE,
    name             text COLLATE "C" NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    kind             text COLLATE "C" NOT NULL
                     CHECK (kind IN ('snmp_community', 'snmp_v3', 'gnmi')),
    host             text COLLATE "C" NOT NULL CHECK (length(host) BETWEEN 1 AND 64),
    port             integer NOT NULL CHECK (port BETWEEN 1 AND 65535),
    protocol_version text COLLATE "C" NOT NULL DEFAULT '',
    about            text COLLATE "C" NOT NULL DEFAULT '' CHECK (length(about) <= 200),
    sealed           text COLLATE "C" NOT NULL CHECK (sealed LIKE 'ncs1:%'),
    enabled          boolean NOT NULL DEFAULT true,
    version          integer NOT NULL DEFAULT 1,
    created_at       timestamptz NOT NULL,
    created_by       text COLLATE "C" NOT NULL,
    updated_at       timestamptz NOT NULL,
    updated_by       text COLLATE "C" NOT NULL,
    used_at          timestamptz
);
CREATE INDEX idx_broker_access_broker ON broker_access (broker_id);

CREATE TABLE broker_share (
    broker_id       integer PRIMARY KEY REFERENCES broker (id) ON DELETE CASCADE,
    organization_id integer NOT NULL REFERENCES organization (id) ON DELETE CASCADE,
    offered_at      timestamptz,
    offered_by      text COLLATE "C" NOT NULL DEFAULT '',
    taken_at        timestamptz,
    taken_by        text COLLATE "C" NOT NULL DEFAULT ''
);
CREATE INDEX idx_broker_share_customer ON broker_share (organization_id);

CREATE TABLE broker_collector (
    broker_id  integer PRIMARY KEY REFERENCES broker (id) ON DELETE CASCADE,
    token_hash text COLLATE "C" NOT NULL CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL,
    created_by text COLLATE "C" NOT NULL,
    seen_at    timestamptz,
    seen_from  text COLLATE "C" NOT NULL DEFAULT '',
    targets    integer NOT NULL DEFAULT 0
);

CREATE TABLE watched_port (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ne_id        integer NOT NULL REFERENCES ne (id) ON DELETE CASCADE,
    port         text    NOT NULL CHECK (length(port) BETWEEN 1 AND 120),
    if_index     bigint,
    name         text    NOT NULL DEFAULT '' CHECK (length(name) <= 120),
    alias        text    NOT NULL DEFAULT '' CHECK (length(alias) <= 120),
    objects      jsonb   NOT NULL DEFAULT '{}',
    found_at     timestamptz,
    state        text COLLATE "C" NOT NULL DEFAULT ''
                 CHECK (state IN ('', 'up', 'down', 'off')),
    since        timestamptz,
    downs        smallint NOT NULL DEFAULT 0,
    read_at      timestamptz,
    said         text    NOT NULL DEFAULT '' CHECK (length(said) <= 200),
    speed_bps    double precision,
    in_bps       double precision,
    out_bps      double precision,
    errors_s     double precision,
    rx_dbm       double precision,
    tx_dbm       double precision,
    UNIQUE (ne_id, port)
) WITH (fillfactor = 70);

CREATE TABLE port_sample (
    port_id  bigint NOT NULL REFERENCES watched_port (id) ON DELETE CASCADE,
    at       timestamptz NOT NULL,
    in_bps   double precision,
    out_bps  double precision,
    errors_s double precision,
    rx_dbm   double precision,
    tx_dbm   double precision,
    PRIMARY KEY (port_id, at)
);
CREATE INDEX idx_port_sample_old ON port_sample (at);

COMMENT ON TABLE broker_access IS 'What a broker reads its own devices with; never the NOC''s vault (ADR #612).';
COMMENT ON COLUMN broker_access.host IS 'A device''s address, or the network it reads.';
COMMENT ON COLUMN broker_access.about IS 'What may be shown of it: the user and the protocols, never a secret.';
COMMENT ON COLUMN broker_access.sealed IS 'The secret, sealed to this row''s binding (ADR #453).';
COMMENT ON COLUMN broker_access.used_at IS 'When a device last answered to it.';
COMMENT ON TABLE broker_share IS 'Whether the NOC of a broker''s customer reads through it: said on both sides (ADR #613).';
COMMENT ON COLUMN broker_share.organization_id IS 'The customer it was agreed with; void when the broker has another.';
COMMENT ON COLUMN broker_share.offered_at IS 'An admin of the broker allows it; NULL: does not.';
COMMENT ON COLUMN broker_share.taken_at IS 'A custodian of the NOC uses it; NULL: does not.';
COMMENT ON TABLE broker_collector IS 'The gNMI collector beside a broker, which asks for its devices (ADR #612).';
COMMENT ON COLUMN broker_collector.targets IS 'How many devices it was last given.';
COMMENT ON TABLE watched_port IS 'A port that circuits pass, and how it was last read (ADR #614).';
COMMENT ON COLUMN watched_port.port IS 'As the circuit''s path writes it.';
COMMENT ON COLUMN watched_port.if_index IS 'The interface it is, when the device has one by that name.';
COMMENT ON COLUMN watched_port.objects IS 'Where its optical power is read: object identifiers by reading.';
COMMENT ON COLUMN watched_port.found_at IS 'When the device was last asked which interface it is.';
COMMENT ON COLUMN watched_port.state IS 'up, down, off (switched off on the device), or empty: not read yet.';
COMMENT ON COLUMN watched_port.downs IS 'Readings in a row that found it down.';
COMMENT ON COLUMN watched_port.said IS 'Why it is not read, when it is not.';
COMMENT ON TABLE port_sample IS 'What passed a watched port, every five minutes, for a week (ADR #614).';

DO $$
DECLARE
    told constant text := 'ANY ((SELECT customers_told())::integer[])';
    rule text[];
BEGIN
    FOREACH rule SLICE 1 IN ARRAY ARRAY[
        ['broker_access', 'EXISTS (SELECT 1 FROM broker b WHERE b.id = broker_id '
            'AND b.organization_id = ' || told || ')'],
        ['broker_share', 'organization_id = ' || told],
        ['broker_collector', 'EXISTS (SELECT 1 FROM broker b WHERE b.id = broker_id '
            'AND b.organization_id = ' || told || ')'],
        ['watched_port', 'EXISTS (SELECT 1 FROM ne n JOIN broker b ON b.id = n.broker_id '
            'WHERE n.id = ne_id AND COALESCE(n.organization_id, b.organization_id) = '
            || told || ')'],
        ['port_sample', 'EXISTS (SELECT 1 FROM watched_port w WHERE w.id = port_id)']
    ] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', rule[1]);
        EXECUTE format('CREATE POLICY customer_rows ON %1$I USING ((SELECT every_customer()) OR '
                       || rule[2] || ')', rule[1]);
        EXECUTE format('COMMENT ON POLICY customer_rows ON %I IS %L', rule[1],
                       'Seen and written only for the customers the statement was told (ADR #610).');
    END LOOP;
END
$$;
