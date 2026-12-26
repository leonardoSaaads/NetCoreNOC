# 534. A review round: CI's time, a Gemini agent that could not write a routine, the database and the routes

Release: v0.31.0

- **Context**: the owner asked for a round without new features: bugs and slow code, the folders
  against the code, the CI's two hours, the database's comments and practice, leaks in the API's
  routes, obsolete documents — and the whole signal flow again in a real browser, the Gemini agent
  included, with the same AI Studio key. Then, without implementing it, what a 99 % yearly SLA
  (at most 87.6 hours down) would take with an active-passive pair and automatic failover.
- **Decision**:
  1. **CI** (F174): the suite runs once per job, on every CPU — `pytest-xdist` is a dev dependency,
     `make test` and `make coverage` run `-n auto --dist loadgroup` (`PYTEST_WORKERS=0` for one
     process); the evaluation tests share one replay of the corpus per mode, on one worker; the
     harness runs once and is hashed; `pipefail` where a step pipes into `tee`; `push` on `main`,
     pull requests, `workflow_dispatch`, and a pull request's newer commit cancels its older run.
     Nothing is skipped and no test is removed. On `main`'s last run the serial suite took 29
     minutes on 3.12 and 17 on 3.14, each run twice; locally, on four workers sharing the CPU with
     the lab, 3 999 tests ran in 20 minutes with coverage at 90.17 %;
  2. **Free-form objects are asked of an OpenAI-compatible model as JSON text** (F172), in the
     `openai` adapter only; an empty answer says the provider's finish reason;
  3. **Underscore emphasis only outside a word** in an agent's Markdown (F173);
  4. **A test that drives the engine waits for its last batch to commit** (F175): the suite's first
     parallel run read a history without it, because the helper slept 50 ms after the last event
     was counted, and an event is counted before its batch commits;
     and the storm check counts the kernel's drops on its own socket (F176), not the host's, which
     a neighbouring worker's socket had added to;
  5. **Documents**: four closed roadmap items removed (two-factor, shipped in #482; d3, gone in
     #383, twice; DOM tests in CI, since #335); two plans no longer say they live on a branch;
     MIGRATION.md names `tests/ui/test_build_step.py`; the CI step that named d3 names the vendor
     checksums;
  6. **High availability is a plan, not code** (`docs/plans/high-availability.md` at `e55975d`):
     99 % needs no second node — a watched appliance whose restore is rehearsed under four hours
     keeps inside 87.6 hours — and an active-passive pair makes it robust. The appliance already
     elects its one writer through PostgreSQL (the instance lock) and stops when it loses it; what
     a pair needs is a standby that waits for that lock instead of refusing, a watchdog, one
     address, the spool carried across, the same two keys, and a read-only Settings page. The
     owner decides before anything is built.
- **Found, and left as it is**:
  - **The database**: every table has a primary key; time is `timestamptz`; identities, `CHECK`s,
    `COLLATE "C"` where order matters, `forbid_change` on the append-only tables, `REVOKE` from
    `PUBLIC`, the one `SECURITY DEFINER` function with its `search_path` pinned. The migrations are
    well commented; the catalog is not (`COMMENT ON` for none of the 86 tables) — offered as one
    additive migration. Twenty foreign keys have no index of their own; none is on a path that
    deletes its parent (a case is never pruned, #459) or reads by it, so none is added;
  - **The routes**: the 230 operations were driven as each role and as another customer's editor —
    no secret in an answer, no row of another customer's, a 500 that says nothing. Still offered
    (F41): `/openapi.json` is public while `/api/reference` asks for `tokens.manage`, and the
    `server: uvicorn` header; the scope check is written out in fifteen route modules where one
    dependency would do;
  - **The folders**: `api/` holds the agents' runtime (`agent_*.py`), the request models, the views
    and the gates side by side — candidates for `api/agents/`, `api/models/`, `api/views/` and
    `api/security/`, which the two-level guard allows; `store/` is 72 modules flat. A move is a
    pull request of its own, with the src pin and the route baseline, never mixed with a fix;
  - **The console**: 174 ES modules and 32 stylesheets, no build step (a test, not an intention),
    revalidated by ETag and served uncompressed — a gzip layer and `modulepreload` are the cheap
    halves of the first load;
  - **The live flow**: an email from a customer that matches no case is kept for the Email tab and
    notifies nobody (a notification kind is a migration, `0051`'s `CHECK`); the mailbox wizard's
    own test message is read back as two refused emails; an agent's run reads 130–165 k input
    tokens.
- **Consequences**: a test fails without each change — the adapter
  (`test_noc_providers.py::test_a_free_form_object_is_asked_for_as_json_text_and_read_back`), the
  Markdown (`test_noc_ux_dom.py::test_an_agents_name_with_underscores_is_not_read_as_emphasis`),
  the helper (`test_main.py::test_driving_the_engine_returns_once_its_last_batch_has_committed`);
  the storm check (`test_storm_check.py::test_the_kernel_drops_counted_are_the_storms_socket_alone`);
  the CI's are its own jobs. No migration, no route, no new module; `markdown.js`'s pin moves.
