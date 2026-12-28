-- Migration 0071: a customer's rows are shown to nobody who was not given that customer (ADR #610).
--
-- The application limits what each person sees, route by route. This is the wall behind it: the
-- runtime role sees and writes a customer's records only when the statement was told that customer.
--
-- 1. **`netcorenoc.customers`** is what a statement was told: `*`, the appliance's own work, or a
--    list of ids. Absent, as in any other tool's session, no customer's row is seen.
-- 2. **What has one owner is covered**: the customer's record, contacts, documents, circuits,
--    credentials, routines, plugins, emails and service level, and what hangs on each.
-- 3. **A case may be of several customers.** What people and devices wrote in it — posts, files,
--    readings, runs, emails, summaries — is shown to those who were given one of them.
-- 4. **Shared records** (a routine or a credential of no customer) are nobody's data: the
--    application goes on deciding who sees them.
-- 5. **The network itself is not here**: elements, alarms and situations. One situation may join
--    two customers' elements; a person is then shown a part of it and told that the rest exists.
--
-- The owner of the schema and a superuser are not subject to a policy: the appliance runs as
-- neither (ADR #453), and says so at its start when it does. `(SELECT …)` makes each question be
-- asked once for a statement, not once for a row.

CREATE FUNCTION every_customer() RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT COALESCE(current_setting('netcorenoc.customers', true), '') = '*'
$$;
CREATE FUNCTION customers_told() RETURNS integer[]
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN current_setting('netcorenoc.customers', true) ~ '^[0-9]+(,[0-9]+)*$'
                THEN string_to_array(current_setting('netcorenoc.customers', true), ',')::integer[]
                ELSE '{}'::integer[] END
$$;
COMMENT ON FUNCTION every_customer() IS 'Whether the statement is the appliance''s own: for every customer (ADR #610).';
COMMENT ON FUNCTION customers_told() IS 'The customers the statement was told of; none when it was told nothing (ADR #610).';

DO $$
DECLARE
    told constant text := 'ANY ((SELECT customers_told())::integer[])';
    of_case constant text := '(EXISTS (SELECT 1 FROM noc_case c '
        'WHERE c.situation_id = %1$I.situation_id AND c.customers && (SELECT customers_told())) '
        'OR EXISTS (SELECT 1 FROM situation_alarm m JOIN alarm a ON a.id = m.alarm_id '
        'JOIN ne n ON n.id = a.ne_id JOIN broker b ON b.id = n.broker_id '
        'WHERE m.situation_id = %1$I.situation_id '
        'AND COALESCE(n.organization_id, b.organization_id) = ' || told || '))';
    rule text[];
BEGIN
    FOREACH rule SLICE 1 IN ARRAY ARRAY[
        ['noc_customer', 'organization_id = ' || told],
        ['noc_contact', 'organization_id = ' || told],
        ['noc_customer_doc', 'organization_id = ' || told],
        ['noc_customer_mail', 'organization_id = ' || told],
        ['noc_circuit', 'organization_id = ' || told],
        ['noc_sla', 'organization_id = ' || told],
        ['noc_case_mail', 'organization_id = ' || told],
        ['noc_case_summary', 'organization_id = ' || told],
        ['plugin', 'organization_id = ' || told],
        ['noc_secret', 'organization_id IS NULL OR organization_id = ' || told],
        ['noc_playbook', 'organization_id IS NULL OR organization_id = ' || told],
        ['noc_playbook_version', 'organization_id IS NULL OR organization_id = ' || told],
        ['noc_outage', 'EXISTS (SELECT 1 FROM noc_circuit k WHERE k.id = circuit_id)'],
        ['noc_secret_check', 'EXISTS (SELECT 1 FROM noc_secret s WHERE s.id = secret_id)'],
        ['noc_lease', 'EXISTS (SELECT 1 FROM noc_secret s WHERE s.id = secret_id)'],
        ['plugin_delivery', 'EXISTS (SELECT 1 FROM plugin p WHERE p.id = plugin_id)'],
        ['plugin_memo', 'EXISTS (SELECT 1 FROM plugin p WHERE p.id = plugin_id)'],
        ['plugin_ticket', 'EXISTS (SELECT 1 FROM plugin p WHERE p.id = plugin_id)'],
        ['noc_case_post', of_case],
        ['noc_case_file', of_case],
        ['noc_case_reading', of_case],
        ['noc_playbook_run', 'EXISTS (SELECT 1 FROM noc_playbook p WHERE p.id = playbook_id) '
            'AND (situation_id IS NULL OR ' || of_case || ')']
    ] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', rule[1]);
        EXECUTE format('CREATE POLICY customer_rows ON %1$I USING ((SELECT every_customer()) OR '
                       || rule[2] || ')', rule[1]);
        EXECUTE format('COMMENT ON POLICY customer_rows ON %I IS %L', rule[1],
                       'Seen and written only for the customers the statement was told (ADR #610).');
    END LOOP;
END
$$;

-- An outage ends with its case, whoever closed it and whichever circuits they may see.
ALTER FUNCTION noc_outage_follows_case() SECURITY DEFINER SET search_path FROM CURRENT;
