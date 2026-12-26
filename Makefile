# NetCoreNOC build targets. Override PYTHON to use another interpreter, e.g. in CI:
#   make qa PYTHON=python
PYTHON ?= .venv/bin/python
# The suite's workers (pytest-xdist, ADR #534): `auto` is one per CPU, `PYTEST_WORKERS=0` one
# process. `loadgroup` keeps a module that shares an expensive replay (`tests/evaluation/`) on one
# worker, so the replay is made once.
PYTEST_WORKERS ?= auto
PYTEST_PARALLEL = -n $(PYTEST_WORKERS) --dist loadgroup

.PHONY: install lock adr-index pins identity qa lint typecheck test coverage security scan deadcode checksums linkcheck run replay replay-list storm \
	fmt migrate pg-test-up pg-test-down db-bench audit-verify dist dist-image release-check eval eval-baseline corpus sim train train-validate train-verify \
	lab lab-demo lab-cut lab-repair lab-status \
	bias-report dataset-stats agreement-report shadow-report census

qa: lint typecheck deadcode scan test eval

# `security` is `scan` plus a PyPI query, and CI runs it as its own step. `scan` exists so that the
# offline half is also in `qa` (v0.13.0).
#
# **Why the split.** In v0.13.0 `make qa` was green, every gate document was written, the release
# was tagged — and CI failed on `make security`, because bandit is the one static analyser this
# project runs that `qa` never invoked. A local gate that does not run what CI runs is a gate with a hole in it, and the hole is
# exactly the size of the check nobody local performs.
#
# `pip_audit` stays out of `qa` deliberately: it queries PyPI, so putting it there would make the
# routine local gate fail on an offline machine for a reason that has nothing to do with the code.
# Bandit reads files and nothing else, which is the same contract as ruff, mypy and vulture above.
scan:
	$(PYTHON) -m bandit -q -c pyproject.toml -r src/netcorenoc tools

# `--skip-editable` (v0.26.0): this project is installed editable and is not on PyPI, so asking PyPI
# about it audits nothing — and when PyPI answers that question with a 503 instead of a 404 (twice
# on this release's CI) the audit of every real dependency fails with it.
security: scan
	$(PYTHON) -m pip_audit --skip-editable

# Dead-code gate (§7): vulture over the runtime package with a committed allowlist.
deadcode:
	$(PYTHON) -m vulture src/netcorenoc vulture_allowlist.py

# Vendored third-party asset integrity (§A.6): fail if d3's bytes drift from the pinned SHA-256.
checksums:
	$(PYTHON) -m pytest -q tests/security/test_supply_chain.py

# The list of decisions by release, from the files of docs/adr/ (ADR #566).
adr-index:
	$(PYTHON) tools/adr_index.py

# Structure guard + documentation link check (v0.5.0): src/ layout, import resolution, and no
# broken relative Markdown links. Also runs as part of `make test`.
linkcheck:
	$(PYTHON) -m pytest -q tests/repo/test_structure.py

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

typecheck:
	$(PYTHON) -m mypy

test:
	$(PYTHON) -m pytest $(PYTEST_PARALLEL) --cov=netcorenoc --cov-report=term-missing

# The development environment, from `uv.lock`: the exact versions CI and the image run, each file
# checked against its hash (ADR #560). `make lock` re-resolves after a change to pyproject.toml, and
# `make lock UPGRADE=1` moves everything to the newest release.
UV := 0.14.0
install:
	$(PYTHON) -m pip install --quiet "uv==$(UV)"
	UV_PROJECT_ENVIRONMENT="$$($(PYTHON) -c 'import sys; print(sys.prefix)')" \
	  $(PYTHON) -m uv sync --quiet --locked --inexact --extra dev

lock:
	$(PYTHON) -m uv lock $(if $(UPGRADE),--upgrade)

# The byte pins under tests/fixtures/, after a deliberate change to src/ (ADR #559): the src/ tree,
# the console's files, a new migration's checksum. `make identity` rewrites the HTTP surface's.
pins:
	$(PYTHON) tests/support/pins.py --write

identity:
	$(PYTHON) tests/support/behaviour_identity.py --write

# The DOM harness (v0.12.0), reported on its own. `make qa` already runs these — they are ordinary
# pytest tests — and this target exists for ONE reason: so a gate can quote the number of DOM tests
# **executed** rather than collected.
#
# On a machine with Node this prints "N passed". On a machine without it prints "N skipped", and
# that difference is the whole point: a harness that skipped everywhere and was reported as green
# is the most likely way this release fails (SCOPE-0.12.0 §7). Never quote a collected count.
dom:
	$(PYTHON) -m pytest -q -m dom -p no:cacheprovider

# THE ONE TRUE COVERAGE COMMAND (v0.10.1, A3). `make test` above and this target report the same
# percentage — `term` and `term-missing` differ only in the trailing "Missing" column — and this one
# exists so that the figure a gate document quotes has a single, named provenance.
#
# **Quote the `Total coverage:` line and nothing else.** That line is coverage.py's own
# `percent_covered`. The TOTAL row above it prints four columns, and computing the percentage from
# them BY HAND is how v0.10.0 came to record 96.20 % for a tree coverage.py measures at 95.95 %:
# the `BrPart` column counts partially-covered STATEMENTS (123 here), and the percentage divides by
# missing branch ARCS (143 here) — a statement with two unexercised exits is 1 and 2 respectively.
# Recomputing a number the tool already printed is how the two come to disagree with nobody noticing.
coverage:
	$(PYTHON) -m pytest -q $(PYTEST_PARALLEL) --cov=netcorenoc --cov-report=term

fmt:
	$(PYTHON) -m ruff format .
	$(PYTHON) -m ruff check --fix .

run:
	$(PYTHON) -m netcorenoc.main

# Replay a labelled corpus scenario against a locally running NetCoreNOC (port 1162 by default
# so it works without privileges; export NETCORENOC_TRAP_PORT=1162 for the server too).
#
# **v0.16.4 (DECISIONS #295): `SCENARIO`, and a target that lists them.** This was pinned to
# `fiber_cut`, so an operator who wanted any of the other twelve had to know that `eval/corpus/`
# exists, that its files are JSON, and that `tools/trap_replay.py` takes a path. Knowing the tree
# is exactly the gap the maintainer named, and a variable plus a listing closes it. The full guide,
# Linux and Windows: docs/simulate.md.
replay:
	$(PYTHON) tools/trap_replay.py eval/corpus/$${SCENARIO:-fiber_cut}.json \
		--port $${NETCORENOC_TRAP_PORT:-1162}

# Every scenario this repository ships, both kinds, with the command for each. Derived by listing
# the two directories rather than written out here — a menu that has to be edited when a scenario
# is added is a menu that goes stale, and this one cannot.
replay-list:
	@echo "Corpus scenarios (real SNMP PDUs over UDP) —  make replay SCENARIO=<name>"
	@ls eval/corpus/*.json | sed 's|eval/corpus/|  |;s|\.json$$||'
	@echo
	@echo "DSL scenarios (the trap simulator)          —  make sim SCENARIO=<name>"
	@$(PYTHON) tools/trap_sim.py --list 2>/dev/null | sed 's|^|  |'
	@echo
	@echo "Without make, against a running appliance:"
	@echo "  $(PYTHON) tools/trap_replay.py eval/corpus/<name>.json --port 1162"

# The load test (ADRs #447-#451): a storm of distinct alarms over real UDP through the real
# path — receive, raw spool, decoder, engine — reporting every trap's decision latency against the
# KPI and exiting non-zero if any trap was not kept. Needs nothing running.
#   make storm                                   20 000 alarms at 5 000/s
#   make storm TRAPS=50000 RATE=0                50 000 at once
#   make storm STORM_ARGS="--restart-at 0.5"     restart the engine halfway; nothing may be lost
# It replaced `loadtest` and `burst`, which sent traffic at a running appliance and left the
# operator to read the outcome off the console: this one measures it, per trap, and says so.
storm:
	$(PYTHON) tools/storm_check.py --traps $${TRAPS:-20000} --rate $${RATE:-5000} $(STORM_ARGS)

# Replay the labelled corpus offline and print the delta against the frozen baseline.
# Exits non-zero on a gated regression (pairwise_f1, ari, entity_accuracy).
eval:
	$(PYTHON) eval/harness.py

# Re-cut the frozen baseline. **Refuses to run without a stated reason** (v0.17.0, DECISIONS #324):
#
#     make eval-baseline REASON="v0.17.2 adds two PON scenarios; the gate is a baseline of the
#                                corpus, so it is re-cut with it"
#
# **Why a target rather than an edit.** `make eval` hashes its own stdout, and that hash moves only
# when somebody meant it to — which is what makes it useful to a refactor: *"did this change
# correlation behaviour when I did not mean to?"*. It is NOT there to stop the corpus growing, and
# before this target the only way to grow it was to overwrite the baseline by hand, which is an edit
# nobody can audit. So the re-cut is mechanical, it demands a reason, and it appends the digest it
# replaced beside the digest it wrote to `eval/baselines/REBASELINE-LOG.md`. A re-baseline is then a
# reviewable commit that changes nothing else — the discipline snapshot tests use everywhere.
#
# The reason is checked BEFORE the replay, so a caller who forgets it is told in a second.
eval-baseline:
	@test -n "$(REASON)" || { \
		echo 'make eval-baseline requires REASON="why the baseline is being re-cut".'; \
		echo 'A baseline re-cut without a recorded reason is the edit this target prevents.'; \
		exit 2; }
	$(PYTHON) eval/harness.py --write-baseline eval/baselines/current.json --reason "$(REASON)"

# Train the model league (v0.27.0, ADRs #424-#426): generate the streams, record them through the
# real engine, ablate the features once for every member, then per model kind search, fit, tune
# grouping on validation, evaluate once on every test split, held-out family and the hand-labelled
# corpus, and write `engine/model/league/<kind>.json` with its manifest and scorecard. Every member
# is written whatever its scorecard says: the judge ranks them, nothing here withholds one.
# Deterministic from the pinned seed; every stage is checkpointed under `eval/synth/.cache/`.
train:
	PYTHONPATH=eval $(PYTHON) -m synth.league --stage ship

# The same pipeline on the validation streams only; writes nothing, reads no test split.
train-validate:
	PYTHONPATH=eval $(PYTHON) -m synth.league --stage validate

# Reproduce every league member's published numbers from the installed package: equality, not
# tolerance. Re-records the generated dataset when eval/synth/.cache is absent (~15 min).
train-verify:
	PYTHONPATH=eval $(PYTHON) -m synth.verify

# Regenerate the labelled corpus from its deterministic generator.
corpus:
	$(PYTHON) eval/generators/corpus_gen.py

# Run a declarative DSL scenario (trap simulator) against a locally running NetCoreNOC over UDP.
# SCENARIO defaults to login_burst; list options with `python tools/trap_sim.py --list`.
sim:
	$(PYTHON) tools/trap_sim.py $${SCENARIO:-login_burst} --send \
		--port $${NETCORENOC_TRAP_PORT:-1162}

# --- the lab (v0.17.0, DECISIONS #329-#334; `tests/lab/` since v0.28.1) --------------------------
#
# A two-host fibre cut you can trigger while watching it. `tests/lab/README.md` is the whole story;
# these four targets are the commands it prints, so an operator never has to know the tree.
#
# `lab` leaves the appliance and both NE agents running and tells you what to type next. `lab-demo`
# is the unattended version CI runs: three cut/repair cycles, then it reports from the DATABASE —
# two distinct sources, the situation, the clears — rather than from a log line.
lab:
	$(PYTHON) tests/lab/run_local.py

lab-demo:
	$(PYTHON) tests/lab/run_local.py --demo --cycles $${CYCLES:-3} --hold-s $${HOLD:-18}

lab-cut:
	$(PYTHON) tests/lab/control.py cut

lab-repair:
	$(PYTHON) tests/lab/control.py repair

lab-status:
	$(PYTHON) tests/lab/control.py status

# Create the schema and apply pending migrations on NETCORENOC_DATABASE_URL (idempotent; the
# appliance does the same at startup).
migrate:
	$(PYTHON) -m netcorenoc db migrate

# A throwaway PostgreSQL on 127.0.0.1:55432 for the suite, `make eval` and the benchmarks (the
# `postgres-test` service of docker-compose.yml, profile `test`). Without it, `tools/pgtemp.py`
# starts a private cluster from the local PostgreSQL binaries instead.
pg-test-up:
	docker compose --profile test up -d --wait postgres-test

pg-test-down:
	docker compose --profile test rm --stop --force --volumes postgres-test

# The database benchmark (ADR #452): sample writes, trap ingest beside readers, reads at rest.
db-bench:
	$(PYTHON) tools/db_bench.py

# The feedback-dataset bias report (v0.8.0). Beside `make eval` deliberately: both are
# deterministic offline reports over frozen inputs, and both are GATES rather than dashboards —
# `tests/model/test_bias.py` compares this output byte-for-byte against a frozen expectation, so it
# goes red the day capture changes shape. Emits aggregates only; reads NETCORENOC_DATABASE_URL.
bias-report:
	$(PYTHON) -m netcorenoc dataset bias

# v0.9.0's primary deliverable, and it needs no model: how well the built-in scorer ALREADY agrees
# with the operators, conditioned by bag size, storm, mixed-vs-uniform, scope, operator and capture
# provenance. Beside `make bias-report` for the same two reasons — deterministic offline report over
# frozen inputs, and a GATE rather than a dashboard (`tests/model/test_agreement.py` compares it
# byte-for-byte). Emits aggregates only; reads NETCORENOC_DATABASE_URL.
agreement-report:
	$(PYTHON) -m netcorenoc dataset agreement

# The shadow-mode report (v0.9.0): the sufficiency verdict FIRST, then both label-derivation
# policies, partition-level over/under-merge against the human verdicts, bag-level calibration, the
# admission filter run against the champion too, and the training/serving skew rate. Deterministic,
# aggregates only, and it FITS NOTHING — training happens in the engine's slow loop.
shadow-report:
	$(PYTHON) -m netcorenoc dataset shadow

# What capture currently costs, in rows. Zero-config means the default is good, not that the
# operator is blind about what the appliance is storing.
dataset-stats:
	$(PYTHON) -m netcorenoc dataset stats

# The corpus census (v0.11.0): what the promotion gate decides on real data, stated in advance.
# Beside `make eval` and the three dataset reports for their reason — a deterministic offline
# measurement over a frozen input, byte-identical across two runs and two processes. It carries its
# own CONTROL and EXITS NON-ZERO if the control comes back empty, because a census whose zero could
# be a property of the query rather than of the corpus is worse than no census.
census:
	$(PYTHON) tools/corpus_census.py

# Walk the audit hash chain and report the first broken link.
audit-verify:
	$(PYTHON) -m netcorenoc audit verify

# Local release-artifact build (no pipeline needed): sdist + wheel into ./dist.
dist:
	$(PYTHON) -m build
	@echo "built sdist + wheel in ./dist"

# Optional: also build the local Docker image (requires a running Docker daemon).
dist-image:
	docker build -t netcorenoc:local .

# Verify the version agrees across pyproject.toml, the package, and the CHANGELOG before tagging.
release-check:
	$(PYTHON) tools/release_check.py
