# CIS-style hardened image (§A.6). Multi-stage: no build tools in the final image; non-root;
# the only writable path is the data directory (the trap spool), so the container runs fine
# read-only (see below). The database is PostgreSQL, a separate service (docker-compose.yml).
#
# Pin the base image by digest in production for a reproducible, tamper-evident build:
#   docker pull python:3.14.10-slim-trixie && docker inspect --format='{{index .RepoDigests 0}}' python:3.14.10-slim-trixie
# then replace the tag below with  python@sha256:<digest>.  A specific patch tag **and** distribution
# are pinned here (not floating 3.14-slim), so the shipped default is reproducible per patch release
# and a new Debian never arrives unannounced. ADR #532: Python 3.14 on Debian 13 (trixie) — 3.12 on
# Debian 12 carried nine critical findings in its base alone.
ARG PYTHON_IMAGE=python:3.14.10-slim-trixie
FROM ${PYTHON_IMAGE} AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
# `.[snmpv3]` (v0.30.0, DECISIONS #444): the image decrypts SNMPv3 traps out of the box, so a
# plug-and-play install never meets `v3-privacy-unavailable`. A pip install without the extra keeps
# the five-dependency core. `noc` (ADR #462): the executor's SSH client, so the image can act on
# equipment out of the box; a pip install without it answers "unavailable" for SSH. `agents` (ADR
# #467): the Anthropic SDK, so a `claude` agent runs out of the box once a key is in the vault.
RUN pip install --no-cache-dir --prefix=/install ".[snmpv3,noc,agents]"

FROM ${PYTHON_IMAGE}
# The IANA time-zone database (v0.21.0, D2). **An operating-system package, not a Python runtime
# dependency** — `pyproject.toml` is unchanged and `zoneinfo` is in the standard library; what it
# lacks on a slim image is the *data*, which every Linux distribution ships as `tzdata`. Prime
# directive 8 says no new Python runtime dependency, and this is not one.
#
# Without it `ZoneInfo("America/Sao_Paulo")` raises and a maintenance window cannot be scheduled in
# any zone at all. The appliance does not fail silently either way: `timezone_selfcheck()` runs at
# startup against the database *this image actually has* and raises an operator warning naming what
# it could not resolve — because a zone list validated on the build machine is the trap
# `docs/findings.md` F131 records one layer up, where `docker compose config` never read
# `.dockerignore` and the lab shipped unbuildable.
#
# `tzdata-legacy` is deliberately NOT installed. It carries the backward links — `PRC`, `ROC`,
# `ROK`, `UCT` — which are deprecated aliases; every entry in the curated list is a canonical zone,
# so the appliance never needs one.
#
# `upgrade` (ADR #532): the Debian security fixes published since the tag was cut, so an image is as
# current as the day it is built.
RUN apt-get update \
    && apt-get upgrade --yes \
    && apt-get install --no-install-recommends --yes tzdata \
    && rm -rf /var/lib/apt/lists/*
# ADR #455: the secrets key, the second key a device credential is sealed under, lives in a
# directory of its own — mounted from a volume of its own by docker-compose.yml — so a copy of the
# data volume (the spool and `secret.key`) does not carry it too.
# ADR #532: no package installer in the running image. Nothing runs `pip` here, and the copy the
# base image ships vendors its own urllib3, msgpack and pkg_resources, which scanners report.
RUN python -m pip uninstall --yes --root-user-action=ignore pip
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin netcorenoc \
    && install -d -o netcorenoc -g netcorenoc -m 0700 /var/lib/netcorenoc-vault
COPY --from=build /install /usr/local
USER netcorenoc
WORKDIR /home/netcorenoc
ENV NETCORENOC_DATA_DIR=/home/netcorenoc \
    NETCORENOC_SECRETS_KEY_FILE=/var/lib/netcorenoc-vault/secrets.key \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# SNMP trap listener (UDP) and web UI/API.
EXPOSE 162/udp 8080
# Recommended hardened run (documented in SECURITY.md): drop all capabilities, forbid privilege
# escalation, read-only root filesystem with the spool on a writable volume, and the database's
# password from a mounted file rather than the environment:
#   docker run --read-only --cap-drop ALL --security-opt no-new-privileges \
#     --tmpfs /tmp -v netcorenoc-data:/home/netcorenoc -p 162:162/udp -p 8080:8080 \
#     -e NETCORENOC_DATABASE_URL=postgresql://netcorenoc@db.example:5432/netcorenoc \
#     -e NETCORENOC_DATABASE_PASSWORD_FILE=/run/secrets/db_password \
#     -v ./db_password:/run/secrets/db_password:ro netcorenoc
CMD ["python", "-m", "netcorenoc.main"]
