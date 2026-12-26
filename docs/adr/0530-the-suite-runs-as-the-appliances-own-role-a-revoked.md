# 530. The suite runs as the appliance's own role: a revoked privilege can no longer hide

Release: v0.31.0

- **Context**: after #524 every agent run failed with `InsufficientPrivilegeError`, *Assign a case
  to test* answered *Internal error*, and the NOC's loop logged `permission denied for table
  noc_case` on each tick. Migration 0052 froze a closed case with a `forbid_change()` trigger that
  has a condition (`WHEN (OLD.status = 'closed')`). `grant_runtime` takes **every** table with a
  `forbid_change()` trigger to be append-only and revokes `UPDATE` and `DELETE` from the runtime
  role on it (#453) — so `noc_case`, updated all day, became read-and-insert only for the appliance.
  The whole suite missed it: each test database was owned and used by one role, so nothing ever ran
  with what the runtime role is granted. Compose runs the appliance as `netcorenoc_app`, which owns
  nothing. A second finding of the same lab: one misplaced click stored a Google AI Studio key under
  xAI, and the appliance would have sent it to `api.x.ai` — the key's host is checked (#470), its
  shape was not.
- **Decision**:
  1. `append_only_tables` counts a `forbid_change()` trigger only when it guards **every** row
     (`pg_trigger.tgqual IS NULL`); a conditional one guards some rows and makes no table
     append-only. `grant_runtime` runs on every start with an owner DSN and after `db migrate`, so an
     installation heals on its next start;
  2. the test databases are made **as Compose makes them** (`tools/pgtemp.py`): one `NOLOGIN` role
     owns and migrates the schema and grants the other, and every test connects as the other.
     `pgtemp.owner_url` gives a test the owner's connection where it means to — a tamper behind the
     appliance's back, DDL, the import (`db-import` runs as the owner). An append-only table is
     tested against both walls (`tests/support/walls.py`): refused to the runtime role for want of
     the privilege, and to the owner by the trigger. `NETCORENOC_TEST_ROLES=single` restores one
     role for a server where roles cannot be created;
  3. a key whose prefix is plainly another cloud provider's (`sk-ant-`, `sk-proj-`, `xai-`, `AIza`,
     `AQ.`, …, the longest match winning) is refused for this one at 400, naming the provider it
     belongs to and never the key. A local provider (`own_host`) claims no shape.
- **Consequences**: a test runs the NOC's own statements as the runtime role on an open case and is
  refused on a closed one; it fails without the change. The tests that tampered through the
  runtime role now say whose access they use; no test was skipped or relaxed. A grant the
  appliance's role lacks now fails the suite, not production. Nothing in the schema changed.
