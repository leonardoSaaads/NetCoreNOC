# The database's image (ADR #532): the official PostgreSQL image, patched, and without `gosu`.
#
# Why not the official image as it is. Its entrypoint starts as root, takes its data directory, then
# drops to `postgres` with `gosu` — a Go binary built with a Go whose standard library a scanner
# rates critical (CVE-2025-68121, CVSS 10.0, in 18.7 and 19.0 alike). `gosu` uses no TLS, so the
# finding is not reachable from here; but an image that reports a critical finding is one nobody can
# tell apart from an image that has one. So the database **starts as `postgres`** — the entrypoint
# then never calls `gosu` — and the binary is removed. Starting as its own user also means the
# container needs **no capability at all**: the five the root entrypoint needed are gone from
# docker-compose.yml.
#
# `apk upgrade`: the Alpine packages fixed since the tag was cut (OpenSSL, libxml2, BusyBox at the
# time of writing), so a build is as current as its day. Pin the base by digest in production:
#   docker pull postgres:18.7-alpine3.24 && docker inspect --format='{{index .RepoDigests 0}}' postgres:18.7-alpine3.24
ARG POSTGRES_IMAGE=postgres:18.7-alpine3.24
FROM ${POSTGRES_IMAGE}
LABEL org.opencontainers.image.title="NetCoreNOC's PostgreSQL" \
      org.opencontainers.image.description="The official PostgreSQL 18 image, patched and without gosu" \
      org.opencontainers.image.source="https://github.com/leonardoSaaads/NetCoreNOC" \
      org.opencontainers.image.licenses="PostgreSQL"
RUN apk upgrade --no-cache \
    && rm -f /usr/local/bin/gosu \
    && ! command -v gosu
USER postgres
