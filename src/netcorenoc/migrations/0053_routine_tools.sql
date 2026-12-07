-- ADR #533: a routine is also a tool, run with its inputs alone. Forward-only.
--
-- An agent asks a routine a question that is about no case — "is the Zayo circuit on XCVR 32 of
-- 10.0.0.9 up?", "where does the path to 198.51.100.7 lose packets?" — and reads back its result.
-- Such a run is recorded like every other (who asked, which version, each step's trace), with no
-- case: `situation_id` may be NULL. A run with a case still names it, under the same foreign key.
-- `noc_runs_abandoned` sends back to the queue only the cases of the runs a restart interrupted.

ALTER TABLE noc_playbook_run ALTER COLUMN situation_id DROP NOT NULL;
