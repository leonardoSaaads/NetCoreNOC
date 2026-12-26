# 532. PostgreSQL 18 and Python 3.14; the database image without `gosu`; a critical finding fails CI

Release: v0.31.0

- **Context**: the owner's scanner rated the database image critical, **10/10**. Scanned with Trivy
  (December 2026): `postgres:17.5-alpine` — 6 critical, 105 high; one critical is CVE-2025-68121
  (CVSS 10.0) in the Go standard library `gosu` was built with, three more in the same binary, two
  in OpenSSL (CVE-2026-31789). `python:3.12.8-slim` (Debian 12.9), the appliance's base — 9
  critical, 129 high (OpenSSL, GnuTLS, Perl, zlib, SQLite). The official 18.7 and 19.0 images still
  ship `gosu` with the same finding: a newer tag alone does not clear it. The dependency floors in
  `pyproject.toml` were two years old (`fastapi>=0.115`, `cryptography>=43`), the CI ran Python 3.12
  only, and Dependabot watched no base image.
- **Decision**:
  1. **PostgreSQL 18.7** (Alpine 3.24), built from `deploy/postgres/Dockerfile`: the official
     image, `apk upgrade`d, **`gosu` removed**, `USER postgres`. Its entrypoint calls `gosu` only
     when it starts as root, so it never needs it, and the container drops the five capabilities it
     needed (`CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID`, `SETUID`) — none is added back. 18, not
     19.0: a first major release is not what an appliance's database starts on; 18 is supported to
     November 2030. The volume is mounted at `/var/lib/postgresql` (18's layout, room for
     `pg_upgrade --link` later) under its old name, so an unmigrated cluster stops the start with the
     image's own message instead of an empty database being created beside it;
  2. **Python 3.14.10** on Debian 13 (`python:3.14.10-slim-trixie`) for the appliance, the lab's
     devices and the proxy's image; `apt-get upgrade` at build; and **no `pip` in the running image**
     — nothing runs it, and its vendored urllib3, msgpack and `pkg_resources` were findings. 3.14,
     not 3.15.2: wheels for every dependency, and a year of fixes behind it. `requires-python` stays
     `>=3.12` (Ubuntu 24.04 LTS); CI's suite runs on **3.12 and 3.14**;
  3. each dependency's floor is the release this version is tested with (December 2026);
  4. the `compose` CI job scans both built images (Trivy 0.77, pinned) and **fails on a critical
     finding that has a fix**: one with no fix fails nothing, since no rebuild clears it;
     Dependabot now watches the Dockerfiles and compose files.
- **Consequences**: measured, with the same scanner — database image **0 critical** (14 high, every
  one an Alpine package `apk upgrade` fixes; this sandbox's network blocks the Alpine mirror, so the
  measurement is without it), appliance image **0 critical** (54 high, 47 without a fix in Debian
  yet). The suite passes on Python 3.12/PostgreSQL 16; on 3.14/18 it passes but for the tests that
  need `git` or `pg_dump` and the three answers that say "in a container", none of which the
  container it ran in could give. `make eval` prints the same digest on both (`c80b818b…`). A 17-to-18 dump and restore of the QA lab kept every row and the audit chain
  (`audit verify` OK, the chain's digest unchanged), and an agent ran on Gemini afterwards. With
  Compose the upgrade is a dump and a restore (MIGRATION.md); elsewhere nothing changes. The Nix
  flake still pins nixpkgs 24.11 and Python 3.12: updating its lock needs a network this change
  was not made on.
