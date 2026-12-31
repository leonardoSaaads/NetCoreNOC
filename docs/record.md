# Where the old documentation went

v0.15.0 deleted about 57 000 lines of `docs/` — the phase-gate evidence, the per-release scope
documents, the build reports, the security reviews, and the drafts for releases that have shipped.
**Every deleted file is at commit `3ecf237` on `main` and will be there forever.**

```sh
git show 3ecf237:docs/gates/v0.14.0-phase-7.md          # read one
git ls-tree -r --name-only 3ecf237 docs/                 # list them all
git log --diff-filter=D --name-only v0.14.0..HEAD -- docs/   # what this release removed
```

There is no ledger, no manifest and no index of removed files, deliberately: git already is one, and
a second copy would be the thing that goes stale. The reason is [decision #197](adr/0197-a-release-writes-no-gate-document-no-scope-document-no-build.md).

## Reading a `docs/gates/…` citation in a docstring

**A `docs/gates/`, `docs/scope/`, `docs/releases/` or `docs/security/SECURITY-REVIEW-…` path named
anywhere in this tree is a path at `3ecf237`.** That is the one reading rule, stated here once
rather than by editing every citation.

`src/netcorenoc/` alone carries **44, across 32 files**, **deliberately not updated**: v0.15.0's
strongest check is that every file under `src/` is byte-identical to v0.14.0 except the version
string, and rewriting a docstring would forfeit it to fix a reference `git show` already resolves.
The same applies in `tests/`, `tools/` and `eval/`, where a citation is provenance for a measurement
rather than a dependency on a file.

## Reading a `netcorenoc.<module>` path in a docstring

**A `netcorenoc.<module>` path named in prose that does not resolve is a pre-v0.15.1 path, and
`git log --follow` resolves it.** That is the second reading rule, stated here once for the same
reason as the first and with the same defence: no guard can see these, and a guard that read module
paths out of docstrings would have to be kept green through every future move — a standing cost paid
to repair references that are already resolvable, and a second reason to edit a docstring during a
refactor (decision #229).

v0.15.1 moved 56 modules and rewrote every import that names one. It did not rewrite the paths
written in *sentences*, because the release's own reviewability rested on a content census showing
that a move changed a file's imports and nothing else. **Measured on this tree: 50** — 44 in `src/`,
5 in `tests/`, 1 in `eval/`, 0 in `tools/`. None is an import; `mypy --strict` passes over the whole
tree and the suite is green, so every one of them is a sentence rather than a dependency (F65, and
F70 for why the figure moved from the 67 that finding first recorded).

Where a deleted document was a **runtime** dependency — a test that *opened* it and asserted on its
contents, rather than citing it — the test changed with the file. There are four such places, and
each moved to the live document that now holds what the deleted one held:

| Test | Read | Now reads |
|---|---|---|
| `test_preregistration.py` | the four hashes' second home in the phase gates | this page |
| `test_documentation.py` | the release table in `ROADMAP-0.8-TO-0.13.md` | `plans/releases.md`, itself removed in December 2026 (below) |
| `test_documentation.py` | a build report, for a claim's provenance | the release table, plus a red demonstration and its control |
| `test_governance.py` | *"not tenant isolation"* in three deleted documents | [`security.md`](security.md), `README.md`, `MIGRATION.md` |

The last one is the one that nearly slipped: it read `docs/scope/SCOPE-0.7.md`,
`docs/architecture/DESIGN.md` and `docs/security/threat-model.md`, and the deletion left it red.
That is the guard doing its job — the claim it protects is that an operator is told visibility
scoping is not tenant isolation, and two of the three replacements had to be *written* rather than
repointed.

**The only irreversible act in this repository is a force-push or a history rewrite of `main`.**
That is the whole preservation rule, and it is in [`CONTRIBUTING.md`](../CONTRIBUTING.md).

**Four links inside `analysis/` point into the deleted directories and will never be repaired.**
`PREREGISTRATION-0.9.0.md` names `../gates/v0.9.0-phase-1.md`, and the v0.10.0 and v0.11.0 plans name
three specification drafts — and every one of those files is hash-pinned below, so editing a link
would change the plan's SHA-256 and turn `tests/repo/test_preregistration.py` red. A link inside an
immutable document is a reference to the tree as it was; the reading rule above resolves it, and
`tests/repo/test_structure.py` forgives exactly those four and no others.

## v0.28.0: the release briefs in `docs/plans/`

Seven specifications for releases long built or long abandoned — `v0.15.1-package-tree.md`,
`v0.15.2-console.md`, `v0.15.3-console-design.md`, `v0.16.0-situation-lifecycle.md`,
`v0.16.1-visualisation.md`, `cartridge.md` and `archetypes.md` — were removed. Each is at `168ac7c`:

```sh
git show 168ac7c:docs/plans/v0.16.0-situation-lifecycle.md
```

A `docs/plans/<one of those>` path in a docstring or the `CHANGELOG` is a path at that commit.

## v0.28.1: the repository reorganised

| Before | Now |
|---|---|
| `tests/test_<name>.py` (116 modules, flat) | `tests/<area>/test_<name>.py`, same basename; the areas are in [`tests/README.md`](../tests/README.md) |
| `tests/util.py`, `authutil.py`, `domdriver.py`, `behaviour_identity.py`, … and `tests/domharness/` | `tests/support/` |
| `testbed/` | `tests/lab/` (`test_testbed.py` is `test_lab.py`; `NETCORENOC_TESTBED_STATE` is `NETCORENOC_LAB_STATE`; the compose volume is `netcorenoc-lab-data`) |
| `eval/scenario_dsl.py` | `eval/simulation/scenario_dsl.py` |
| `eval/corpus_gen.py`, `eval/background_gen.py` | `eval/generators/` |
| `tools/evidence/` | removed: one-off measurement scripts from v0.13.0 to v0.16.1, whose results are recorded in `CHANGELOG.md` and `findings.md` |
| `r2/after/` | removed: a screenshot of the v0.23.0 console |

**A `tests/test_<name>.py` path in the `CHANGELOG`, `DECISIONS.md`, `findings.md`, `MIGRATION.md`
or a pre-registration is the same file under its area folder**; find it with
`git ls-files 'tests/*/test_<name>.py'`. Those records were not rewritten, because they describe the
tree as it was. Removed files are at `ebd9954`:

```sh
git show ebd9954:testbed/README.md
git ls-tree -r --name-only ebd9954 tools/evidence r2
```

## December 2026: the pruning before Kubernetes

Everything below was built, shipped or superseded, and is at **`e55975d`** on `main`:

| Removed | What it was | Now |
|---|---|---|
| `docs/plans/brokers.md`, `noc-phase2.md`, `postgresql.md`, `pipeline-and-storage-assessment.md`, `correlation-kpi-audit.md`, `high-availability.md` | plans and audits, all built (ADRs #450-#452, #454-#498, #534, #540) | the ADRs; what is open is in [`plans/`](plans/README.md) |
| `docs/plans/releases.md` | the release table and its guard (#94, #203) | every release in it shipped; the guard is gone with it |
| `docs/ROADMAP.md` | open items as of v0.16.x | [`plans/`](plans/README.md) holds what is open |
| `HANDOFF.md` | the v0.30.0 handoff | `CHANGELOG.md` |
| `docker-compose.ha.yml`, `deploy/ha/` | Patroni, etcd and HAProxy for Compose | high availability is the Kubernetes path (CloudNativePG) |
| `docker-compose.supabase.yml`, `docker-compose.test.yml`, `tests/lab/docker-compose.yml`, `tests/lab/Dockerfile.ne` | overrides and a second stack | one `docker-compose.yml`, its options commented in place |
| `flake.nix` | a Nix package pinned to Python 3.12 | pip, Compose, systemd |
| `store/importer.py`, `db import-sqlite` | the one-time SQLite import of v0.30.0 | run it from `e55975d` if a v0.30.0 database still needs moving |

```sh
git show e55975d:docs/plans/high-availability.md
git show e55975d:src/netcorenoc/store/importer.py
```

A path from that table named in a docstring, the `CHANGELOG`, `DECISIONS.md` or `findings.md` is a
path at `e55975d`.

## December 2026: what the Kubernetes round left behind

At **`0006424`** on `main` ([decision #565](adr/0565-the-readme-shows-the-product-working-for-five-minutes.md)):

| Removed | What it was | Now |
|---|---|---|
| `docs/plans/kubernetes.md` | the plan for 99.9 %, built (ADRs #542-#558) | [`install.md`](install.md), [`runbook.md`](runbook.md), the chart; what is open in [`plans/`](plans/README.md) |
| the closed entries of `docs/findings.md` | defects fixed between v0.15.1 and today | [`findings.md`](findings.md) keeps the open ones and says how to read a closed one |
| `docs/media/netcorenoc-promo.mp4`, `.gif` | the one-minute video, which a README on GitHub cannot play | the film in the [`README.md`](../README.md) |

## v0.31.0: the decision log and the changelog, split

At **`53400aa`** on `main` ([decision #566](adr/0566-one-file-per-decision-and-one-changelog-file-per-release.md)):

| Before | Now |
|---|---|
| `docs/adr/DECISIONS.md` | one file per decision in [`adr/`](adr/README.md), the numbers unchanged |
| every section of `CHANGELOG.md` | the newest release's summary there, each version in full in [`changelog/`](changelog/) |

## Reading a `HANDOFF.md §N` citation

`HANDOFF.md` is rewritten by every release, so a `HANDOFF.md §N` citation means the handoff of the
release that wrote it. The v0.21.x citations (SNMP polling, the severity measurement, the per-trap
cost) are in the v0.21.0 handoff:

```sh
git show f8efb09:HANDOFF.md
```

## The pre-registration hashes

Seven analysis plans in [`analysis/`](analysis/) are pinned by SHA-256 in
`tests/repo/test_preregistration.py`. Each hash lives in **two** files on purpose: one alone could be
edited quietly in the same commit as the plan it guards; two make that an obviously deliberate diff.
The second home used to be the release's phase-gate document. Those are deleted, so it is this
section — [decision #204](adr/0204-the-pre-registration-hashes-second-home-moves-to-docs-record.md).

The first four hashes were **copied, not recomputed**, from the gate documents at `3ecf237`. There
is no gate document for the fifth or the sixth: v0.15.0 deleted the directory, so `v0.16.0`'s and
`v0.16.1`'s hashes were recorded here, and this section is the only second home either has had.

| Plan | SHA-256 | Ratified in | Recorded at `3ecf237` in |
|---|---|---|---|
| `PREREGISTRATION-0.9.0.md` | `bb5bff851588837aa07f21c54b5301f7ada5fec3f8017a5ca4e9d7f7da2cbaef` | `553b827` | `docs/gates/v0.9.0-phase-1.md` |
| `PREREGISTRATION-0.10.0.md` | `c03aef0181554c0c71482e57d03677f25964c3a5ac20a7bf1b1d74bff1ba1e01` | `6b1c73a` | `docs/gates/v0.10.0-phase-0.md` §4 |
| `PREREGISTRATION-0.11.0.md` | `e011ee6ad2367d44f2ede14cad7b072df598298f91ecc1a405744358b589d449` | `78faace` | `docs/gates/v0.11.0-phase-0.md` §1 |
| `PREREGISTRATION-0.14.0.md` | `5607328a573d9a3c78374e47ba11e6dcff76f07c023b3f2e8174b6feed4d219f` | `4aed642`, tag `v0.14.0-gate0` | `docs/gates/v0.14.0-phase-0.md` §6 |
| `PREREGISTRATION-0.16.0.md` | `81aadc3b7a0695c0a6221a8302fb4e4e591f800a1cceeb89e6a52cca8ecca448` | `b00d231`, tag `v0.16.0-gate0` | — (the gates are deleted; see above) |
| `PREREGISTRATION-0.16.1.md` | `acaf5f8afdef58950333856d6118532a1548572c6179070457f569f126a618c1` | `2302dfd`, tag `v0.16.1-gate0` | — (the gates are deleted; see above) |
| `PREREGISTRATION-0.16.2.md` | `a7fcbfac95eb72ee6fe4f12b6a82d8f94fb6627c7314d8b7c54ab8dccbf6c465` | `c730f71`, tag `v0.16.2-gate0` | — (the gates are deleted; see above) |

The temporal claim — that each plan was written before the results it governs — never rested on the
gate document. It rests on the ratifying commit, which changed nothing else and is permanent.
The tags `v0.14.0-gate0` and `v0.16.0-gate0`, named above, were made on a maintainer's machine and never
pushed: no tag is on the remote before `v0.31.0` (F74), and nothing rests on them.

## The simulated network's seed

`PREREGISTRATION-0.14.0.md` §5.1 registers *"a fixed seed recorded in the gate"* without writing the
number, so the gate document was the only place it existed outside the code. Same discipline, same
move: the seed is **`20140000`**, copied from `docs/gates/v0.14.0-phase-6.md` §1 at `3ecf237`. The
network, its operator and the ten-increment loop left the tree in v0.34.1: the loop had returned its
verdict, and nothing ran it. They are at `29823cd`, under `eval/simulation/`.

## The frozen `eval` output

`python eval/harness.py | sha256sum` depends on the exact contents of `eval/corpus/`, which is why
that directory is never edited to tidy it. The current value and its history are in
[`eval/README.md`](../eval/README.md) and `eval/baselines/REBASELINE-LOG.md`.
