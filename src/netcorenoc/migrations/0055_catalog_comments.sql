-- 0055: the catalog describes itself (ADR #535). Forward-only; it changes no data and no rule.
--
-- One line per table and per function, readable where a DBA looks — `\d+`, `\df+`, a database
-- tool, a `pg_dump` — while the migrations above keep the reasons. Each says what a row is and,
-- where it holds, the rule a reader must not miss (append-only, one row, sealed at rest). No
-- comment names a secret or a key: every role that can connect can read them.
-- `tests/store/test_catalog_comments.py` refuses a table or a function that has none.

-- The trap path: what sent it, what it was, and the alarm it raised.
COMMENT ON TABLE organization IS 'A customer: whose equipment an element is. Attribution, not tenant isolation.';
COMMENT ON TABLE broker IS 'A trap intake: its UDP port, its networks, its organization and the remote proxy that may forward to it.';
COMMENT ON TABLE ne IS 'A network element: a device that sends traps, by address, with its organization and broker.';
COMMENT ON TABLE entity IS 'A component inside a network element, learned from its traps (level 0 is the element itself).';
COMMENT ON TABLE alarm_class IS 'A trap type, by its OID, as first and last seen.';
COMMENT ON TABLE class_rule IS 'A catalogue rule on an OID or a subtree: the name and severity a matching class is shown with.';
COMMENT ON TABLE label IS 'The name an operator gave a device or an alarm class.';
COMMENT ON TABLE alarm IS 'One alarm: an element, a class and an instance, with its state, its count and its last varbinds.';
COMMENT ON TABLE quarantine IS 'A datagram refused at intake, kept with the reason and a sanitized view, for inspection.';
COMMENT ON TABLE ingest_gap IS 'A window in which traps were dropped, and how many: a gap recorded rather than silent.';
COMMENT ON TABLE host_sample IS 'A periodic sample of the appliance host: CPU, memory, disk, queue, latency and the per-trap KPI.';
COMMENT ON TABLE meta IS 'Key/value settings and cursors; spool.cursor is rewritten on every committed batch.';

-- What correlation learns.
COMMENT ON TABLE varbind_profile IS 'Per element and class, the statistics of each varbind from which its role is learned.';
COMMENT ON TABLE state_clear IS 'A learned varbind value that raises or clears an alarm class. Never overwritten.';
COMMENT ON TABLE edge IS 'A learned affinity between two classes or two elements of one broker, with its evidence.';
COMMENT ON TABLE episode_pair IS 'How many separate occasions a set of classes or elements went wrong together, per broker.';

-- Situations: the incidents correlation forms, and what operators and autonomy did to them.
COMMENT ON TABLE situation IS 'An incident: alarms correlation grouped, with its status, its names and how it ended.';
COMMENT ON TABLE situation_alarm IS 'A situation''s current membership. Every change to it is recorded in situation_event.';
COMMENT ON TABLE link IS 'The scored link that joined two alarms in a situation, with the terms of its score.';
COMMENT ON TABLE situation_event IS 'An operator''s gesture or a decision on a situation, as it happened.';
COMMENT ON TABLE situation_event_member IS 'The alarms a situation event captured, in order.';
COMMENT ON TABLE situation_event_moved IS 'The alarms a situation event moved to another situation.';
COMMENT ON TABLE autonomy_decision IS 'What autonomy did to a situation, with its confidence, and an operator''s verdict on it.';
COMMENT ON TABLE proposal_decision IS 'An operator''s answer to a proposal that a pending situation join a confirmed one.';
COMMENT ON TABLE proposal_decision_member IS 'The alarms on each side of a proposal decision.';
COMMENT ON TABLE feedback IS 'An operator''s verdict on a situation: the label correlation learns from.';
COMMENT ON TABLE feedback_member IS 'The alarms a feedback verdict was given on.';
COMMENT ON TABLE feedback_exclusion IS 'The alarms an operator excluded from a feedback verdict.';

-- Maintenance windows.
COMMENT ON TABLE maintenance_window IS 'A planned maintenance window: its period, its organization and who may see it.';
COMMENT ON TABLE maintenance_window_target IS 'An element a maintenance window covers.';
COMMENT ON TABLE maintenance_window_rule IS 'A rule narrowing a window: an element, a severity, an OID or a time slot.';
COMMENT ON TABLE maintenance_ledger IS 'The alarm states seen inside a window, so what outlives it is surfaced when it closes.';

-- The model: the dataset, its runs, the artefacts and the decisions to use them.
COMMENT ON TABLE capture_run IS 'The capture settings in force while dataset rows were written.';
COMMENT ON TABLE dataset_observation IS 'An alarm as correlation saw it, captured for the dataset.';
COMMENT ON TABLE dataset_pair IS 'A candidate pair of alarms with its features and score, captured for training.';
COMMENT ON TABLE challenger_run IS 'A challenger model''s training run: its corpus, its parameters and its outcome.';
COMMENT ON TABLE shadow_opinion IS 'A challenger''s opinion on a pair in shadow mode. Read by reports, never by a decision.';
COMMENT ON TABLE model_version IS 'A model''s parameter document: an artefact, never a promotion. Append-only.';
COMMENT ON TABLE scorer_config IS 'A scorer''s weights and threshold. Append-only.';
COMMENT ON TABLE scorer_active IS 'One row: the scorer configuration and model version correlation runs.';
COMMENT ON TABLE evaluation_fold IS 'The fold an incident was assigned in an evaluation run. Append-only: it is cited.';
COMMENT ON TABLE promotion IS 'A champion/challenger promotion: its verdict, its evidence and who approved it. Append-only.';
COMMENT ON TABLE search_run IS 'A parameter search for a model, with its seed, budget and result.';
COMMENT ON TABLE search_trial IS 'One trial of a parameter search, with its losses and duration.';
COMMENT ON TABLE decider_setting IS 'Which decider decides, and whether it is pinned. Append-only: the newest row is in force.';
COMMENT ON TABLE autonomy_setting IS 'What autonomy may do on its own, and its floors. Append-only: the newest row is in force.';
COMMENT ON TABLE league_decision IS 'The league''s choice of champion, with its evidence. Append-only: the newest row runs.';
COMMENT ON TABLE holdout_seal IS 'One row: the sealed holdout, the incidents set aside for evaluation. Append-only.';
COMMENT ON TABLE holdout_seal_member IS 'An incident in the sealed holdout. Append-only.';
COMMENT ON TABLE holdout_access IS 'Every read of the sealed holdout, hash-chained. Append-only.';

-- People, sign-in and access.
COMMENT ON TABLE app_user IS 'An account: its role and state. The name, email and summary are sealed at rest.';
COMMENT ON TABLE user_avatar IS 'A person''s photo.';
COMMENT ON TABLE user_second_factor IS 'A person''s authenticator, sealed at rest, and the last step it accepted.';
COMMENT ON TABLE user_recovery_code IS 'A one-use recovery code, kept as a digest.';
COMMENT ON TABLE login_challenge IS 'A sign-in''s pending second step: kept as a hash, sealed where it holds a secret, short-lived, attempts counted.';
COMMENT ON TABLE session IS 'A signed-in session, kept as a hash, with its idle and absolute expiry.';
COMMENT ON TABLE password_reset IS 'A one-time password-reset request, kept as a hash, with its expiry and use.';
COMMENT ON TABLE api_token IS 'A service token, kept as a hash: its role, its last use and its revocation.';
COMMENT ON TABLE notice_snooze IS 'A person''s snooze of one of the appliance''s warnings.';
COMMENT ON TABLE governance_policy IS 'A version of a capability or visibility policy. Append-only.';
COMMENT ON TABLE governance_active IS 'Per policy kind, the version in force.';
COMMENT ON TABLE audit_log IS 'The audit log, hash-chained and append-only; ts stays a float because the hash covers it.';
COMMENT ON TABLE schema_migrations IS 'The migrations applied to this schema, with the checksum of each.';

-- The NOC: the vault.
COMMENT ON TABLE noc_secret IS 'A credential for a device or service, sealed at rest, with who and what may use it.';
COMMENT ON TABLE noc_secret_check IS 'A check that a credential still works: when, the result and the latency.';
COMMENT ON TABLE noc_grant IS 'A role in the vault held by a person or an agent.';
COMMENT ON TABLE noc_lease IS 'A short-lived lease of a credential to a person or an agent, kept as a hash, with its uses.';

-- The NOC: cases.
COMMENT ON TABLE noc_case IS 'The NOC''s case on a situation: owner, status, priority and the customer update. Frozen once closed.';
COMMENT ON TABLE noc_case_cycle IS 'One stay of a case in the NOC queue: when it entered, was taken, documented and left.';
COMMENT ON TABLE noc_case_summary IS 'A case''s executive summary as one organization reads it. Frozen once the case is closed.';
COMMENT ON TABLE noc_case_post IS 'A post on a case''s feed, with who may read it. Append-only: a post is evidence.';
COMMENT ON TABLE noc_case_post_reader IS 'A person who has read a post.';
COMMENT ON TABLE noc_case_alarm IS 'What a live case last heard of each of its situation''s alarms.';
COMMENT ON TABLE noc_case_mail IS 'An email sent to or received from a customer, with its outcome and the case and post it belongs to.';
COMMENT ON TABLE noc_notification IS 'A notification for a person: someone mentioned them in a post.';

-- The NOC: routines and agents.
COMMENT ON TABLE noc_playbook IS 'A routine: its document, its current version and whether it is enabled.';
COMMENT ON TABLE noc_playbook_version IS 'Each saved version of a routine, as written.';
COMMENT ON TABLE noc_playbook_run IS 'A run of a routine, on a case or with inputs: its outcome and its trace.';
COMMENT ON TABLE noc_agent IS 'An AI agent: its role, tier, instructions and the model it uses.';
COMMENT ON TABLE noc_agent_run IS 'An agent''s run: why it was woken, its status, its summary and the tokens it used.';
COMMENT ON TABLE noc_agent_run_step IS 'A step of an agent''s run: its wake, a tool call, its text or an error. Append-only.';

-- The NOC: customers.
COMMENT ON TABLE noc_customer IS 'A customer''s instructions to the NOC and the memory its agents keep.';
COMMENT ON TABLE noc_contact IS 'A person to contact for a customer, and their place in its escalation.';
COMMENT ON TABLE noc_customer_doc IS 'A document a customer gave the NOC, and its extracted text.';
COMMENT ON TABLE noc_circuit IS 'A customer''s circuit: its ends, bandwidth, provider and status.';
COMMENT ON TABLE noc_customer_mail IS 'A customer''s mailbox settings: recipients, sender and the vault credentials it uses.';

-- Functions.
COMMENT ON FUNCTION epoch(timestamptz) IS 'An instant as seconds since 1970, as the application reads time.';
COMMENT ON FUNCTION secs(double precision) IS 'A number of seconds as an interval.';
COMMENT ON FUNCTION prune_audit_log(double precision) IS 'The one way to delete audit rows: those older than the cutoff, never one under a day old. Returns how many.';
COMMENT ON FUNCTION forbid_change() IS 'Trigger: refuses an update or a delete on an append-only table, with the reason given.';
COMMENT ON FUNCTION forbid_truncate() IS 'Trigger: refuses TRUNCATE on an append-only table.';
COMMENT ON FUNCTION noc_case_closed_is_frozen() IS 'Trigger: refuses a change to a closed case''s rows.';
COMMENT ON FUNCTION noc_case_pause_clock() IS 'Trigger: counts the time a case spends pending, which its restore clock leaves out.';
COMMENT ON FUNCTION noc_case_restore_clock() IS 'Trigger: sets restored_at when a case first reaches validate or resolved; clears it if taken back.';
