# 560. One set of versions, tested and shipped: `uv.lock`, and the trap decoder declared

Release: v0.31.0

- **Context**: the image installed `.[noc,agents]` and CI installed `.[dev]`, each resolving the
  newest release of everything on the day it ran. What a customer ran was not necessarily what the
  suite had passed on, no file named it, and Dependabot could only move floors. Reading the 2026
  advisories against the tree found one that mattered more than its place in the list: `pyasn1`
  decodes every trap — bytes any host can send to UDP 162 — is called directly by
  `ingest/wire/receiver.py` and `usm.py`, and was not declared. Seven denials of service were
  published against it in 2026 (CVE-2026-30922, -59884 to -59886, -119194 to -119197), the last
  fixed in 0.6.5.
- **Decision**:
  - `pyasn1>=0.6.5` is a dependency; `setuptools>=84.1` (GHSA-xmj3-9gf7-h52w); every other floor is
    the release this version is tested with.
  - `uv.lock` holds the exact version and hashes of all 94 packages. The image exports it and
    installs with `--require-hashes`; CI and contributors run `make install`; `make lock` re-resolves.
    uv is a build tool here: nothing of it is in the running image, and `pip install .` still works.
  - Actions at their current majors, by commit: checkout 7.0.1, setup-python 7.1.0,
    action-gh-release 3.1.1. The base image is Python 3.14.11.
  - Dependabot follows the lock (`uv`), groups minor and patch releases and waits seven days before
    a version update; a security update waits for nothing. It applies its own labels: two that the
    file named did not exist in the repository.
- **Consequences**: two builds of one commit carry the same packages. A dependency reaches users only
  through a commit that changed the lock, and the suite runs on exactly that. PostgreSQL stays on
  its Alpine 3.24 build: 3.25 changes ICU, and with it the collation version of every existing
  database — a migration, not a bump. The platform's own pins (Envoy, cert-manager, the operator)
  move together after the lab passes, as `deploy/helm/lab/README.md` says.
