# `migrations/` — the PostgreSQL schema, one step at a time

Applied in order at the first start after an upgrade, or by the schema's owner with
`python -m netcorenoc db migrate`. Each file runs in its own transaction, under an advisory lock, and
is recorded with its SHA-256 in `schema_migrations` (`store/core/lifecycle.py`).

## The rules

1. **A file that is on `main` never changes** — not its name, not a comment. Every installed database
   holds its SHA-256, and a different one is reported as a schema that may not be what the release
   expects. `tests/store/test_migrations.py` compares
   each with `tests/fixtures/migrations.sha256`.
2. **Forward only.** There is no down script: going back is restoring the backup taken before the
   upgrade ([`docs/operate.md`](../../../docs/operate.md)).
3. **The folder stays flat and the numbers have no gap.** The number is the schema's version; the
   runner reads this folder and nothing below it, and it would skip the second of two files with one
   number.
4. **Names are unqualified**: the runner sets the schema the appliance is configured for.
5. **Code that reads the new shape ships in the same commit**, and a statement that could rewrite or
   lock a large table says so in its header.

## Adding one

1. Copy the last number, plus one: `NNNN_<noun>.sql`. Its first line is
   `-- NNNN: what it is for (ADR #N). Forward-only.`, and the header says why, not what.
2. Index every foreign key whose parent row the code deletes; name the reason for any other index.
3. Add its row to the table below, then its checksum: `make pins`.
4. If the runtime role needs a grant beyond a table's rows, state it (`store/core/privileges.py`).

## The steps

Numbers start at 0031: 0001–0030 were SQLite's, and 0031 is the schema they had reached.

| Step | What it adds | ADR |
|---|---|---|
| `0031_postgresql.sql` | The baseline: every table, type, constraint and append-only trigger | #452 |
| `0032_hardening.sql` | `TRUNCATE` refused on append-only tables; the audit log pruned by a function; sealed recovery addresses | #453 |
| `0033_noc_vault.sql` | The NOC's credential vault, its grants and leases | #454–#458 |
| `0034_noc_cases.sql` | Cases, their feed, their queue and their clocks | #459–#461 |
| `0035_noc_automation.sql` | Device host keys, playbooks and their checks | #462, #463 |
| `0036_noc_case_clocks.sql` | Priority from the alarms; the take and restore clocks | #464 |
| `0037_noc_agents.sql` | Agents, their organization, their runs, routed cases | #465–#467 |
| `0038_noc_leads_providers.sql` | NOC leads; agents on any OpenAI-compatible provider | #470, #472 |
| `0039_noc_customers.sql` | Customers: instructions, workbook, documents, circuits | #473 |
| `0040_noc_case_hearing.sql` | A case hears its alarms, and may wait | #474 |
| `0041_customer_end.sql` | The NOC stops serving a customer | #477 |
| `0042_noc_case_pause.sql` | A pending case's clock waits; access wakes its case | #478 |
| `0043_case_on_request.sql` | A case is opened on request | #480 |
| `0044_customer_access_mail.sql` | Each customer's equipment access and mailbox | #481 |
| `0045_two_factor.sql` | Two-factor sign-in: authenticators, recovery codes, challenges | #482 |
| `0046_routines.sql` | Routines: a playbook with a customer and a tier | #492 |
| `0047_brokers.sql` | Brokers: one appliance, many networks | #494–#499 |
| `0048_case_email.sql` | A case's email, written and answered from its feed | #500 |
| `0049_routine_versions.sql` | Every version a routine had, and why | #501 |
| `0050_default_customer_owner.sql` | The Default customer; a super admin nobody can lock out | #507 |
| `0051_brokers_removed_proxy_health.sql` | Removed brokers, proxy health, autonomy per broker, mentions, resumed runs | #511–#520 |
| `0052_closed_case_frozen.sql` | A closed case is frozen | #524 |
| `0053_routine_tools.sql` | A routine is also a tool | #533 |
| `0054_brief_summary.sql` | A person's brief summary | — |
| `0055_catalog_comments.sql` | The catalogue describes itself (`COMMENT ON`) | #535 |
| `0056_run_cached_tokens.sql` | What a provider's prompt cache served a run | #537 |
| `0057_routine_drafts.sql` | A routine's draft, kept while it is checked | #539 |
| `0058_availability.sql` | Backups, rehearsals, and a broker gone quiet | #540 |
| `0059_standby.sql` | A leader and its standby on one schema | #542 |
| `0060_early_clear.sql` | A clear that arrived before its raise | #542 |
| `0061_mail_cursor.sql` | A customer's mailbox read by UID | #549 |
| `0062_backup_request.sql` | A backup or a rehearsal asked for from the console | #556 |
| `0063_single_sign_on.sql` | Single sign-on, provisioned groups, and sign-ins in flight | #570 |
| `0064_plugins.sql` | Each customer's plugins, what they are owed, what they heard and what they were asked | #579 |
| `0065_plugin_tickets.sql` | A case's ticket in its customer's own desk, as it was when last read | #584 |
| `0066_service_level.sql` | A customer's service level and its circuits' outages; whose a closed case was | #586, #587 |
| `0067_case_evidence.sql` | What a routine puts in a case: the numbers it read and the files it brought | #594, #595 |
| `0068_case_confirmation.sql` | When the NOC was asked to confirm that a case's fault is over | #601 |
| `0069_case_files.sql` | Any file in a case, the device it came from, and one taken out | #602 |
| `0070_watch.sql` | Who answers, a broker's syslog, and the cables between elements | #605, #606, #608 |
| `0071_customer_rows.sql` | The database shows each reader its customers' rows alone | #610 |
| `0072_customer_records.sql` | How long a customer's closed cases are kept, and whose an audit row is | #611 |
| `0073_broker_access.sql` | A broker's own access to its devices, lent to the NOC or not, and the ports it reads | #612, #613, #614 |
