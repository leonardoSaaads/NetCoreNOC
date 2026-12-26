# 541. The pruning before Kubernetes: Python 3.14, PostgreSQL 17+, one Compose file, no legacy

Release: v0.31.0

- **Context**: the owner's request: Kubernetes becomes the production path (Helm, CloudNativePG,
  a 99.9 % target — `docs/plans/kubernetes.md` at `0006424`) without taking Docker
  away, and before that, a release that **prunes**: obsolete versions, a Compose file per
  situation, legacy paths for installs that no longer exist, and documents describing plans
  already implemented. And an admin who sees the whole configuration from Settings.
- **Decision**:
  1. **Python 3.14 only**: `requires-python >=3.14`, ruff `py314`, mypy 3.14, one CI test job.
     The proxy, and the four appliance modules `proxy/package.py` zips with it, stay **3.10+** on a
     customer's host: ruff's `per-file-target-version` keeps them so, and
     `tests/ingest/test_proxy_package.py` parses every zipped file as 3.10 — the formatter had
     rewritten two `except (A, B):` into PEP 758's bare form, a `SyntaxError` there.
  2. **PostgreSQL 17 or newer** (`MINIMUM_SERVER`, was 15): incremental backup needs 17's WAL
     summaries; 18.7 is what the images ship and CI installs from PGDG.
  3. **One `docker-compose.yml`**. Each situation is lines to uncomment, each ending in its tag:
     `# [managed-db]` (Supabase, RDS, Cloud SQL), `# [tls]`, `# [brokers]`, and the
     `# [high-port]` capability line. The test database is the `test` profile. Gone:
     `docker-compose.supabase.yml`, `docker-compose.test.yml`, `docker-compose.ha.yml` with
     `deploy/ha/` (Patroni, etcd, HAProxy), the lab's compose file and `Dockerfile.ne`. A
     database that fails over is now CloudNativePG or a managed service; the follower of a
     multi-host URL (#540) stays.
  4. **Legacy removed**: the SQLite importer (`db import-sqlite`, `store/importer.py`, the
     `db-import` service) — v0.30.0 users import from commit `e55975d` —, the start-up guards for
     `NETCORENOC_DB`, `OPTICORR_*` and `NETCORENOC_API_TOKEN`, the `snmpv3` extra
     (`cryptography` is a base dependency, so SNMPv3 privacy is always there and
     `v3-privacy-unavailable` is gone), `flake.nix`, and a vulture allowlist entry for SQLite.
  5. **Documents**: the implemented plans, `docs/ROADMAP.md` and `HANDOFF.md` deleted;
     `docs/architecture.md` rewritten as the current state; install, configure, runbook,
     troubleshoot, CONTRIBUTING and README brought to it. [`docs/record.md`](../record.md) lists
     each at `e55975d`.
  6. **Settings → System shows everything**: `/api/config` adds `effective` — every variable the
     process reads, its value and its origin (`default`, `env`, `admin`); secrets only as set or
     not, database URLs without the password — and `limits`, the container's CPU, memory and
     process limits and use from cgroup v2 (`resources.read_limits`). Changing a limit from the
     console waits for Kubernetes (stage 2): a narrow Role on the API, not a writable cgroup.
- **Tests removed with what they guarded**: `tests/store/test_import.py` (the importer),
  `tests/ops/test_ha_deploy.py` (the HA overlay), the lab-compose section of
  `tests/lab/test_lab.py`, the release-table checks of `tests/repo/test_documentation.py`
  (`docs/plans/releases.md`), and the `privacy_available` assertions. No test of a feature that
  remains was removed.
- **Measured**: a live run of the lab (two fibre cuts and repairs, `tests/lab/run_local.py --demo`)
  under coverage executes 43 % of the appliance; `engine/report/` (990 statements, offline reports
  for the CLI) and model fitting (`engine/model/*_fit.py`, about 800, run by site training) run in
  none of it. Both are candidates for a Kubernetes Job with its own CPU, apart from the receiver.
- **Consequences**: `pyproject.toml`, `Dockerfile`, `docker-compose.yml`, `Makefile`,
  `.github/workflows/ci.yml`; `crosscutting/settings.py`, `engine/operate/resources.py`,
  `api/access/admin.py`, `store/lifecycle.py`, `ingest/usm.py`; the console's `facts.js`;
  `docs/plans/kubernetes.md` (new). Tests: `tests/ops/test_deploy.py` (each tagged situation,
  uncommented, is a valid file), `tests/api/network/test_resources.py`, `tests/ops/test_main.py`,
  `tests/api/situations/test_api.py`, `tests/ingest/test_proxy_package.py`. The src, console and
  behaviour pins move.
