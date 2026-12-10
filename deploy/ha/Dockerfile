# A PostgreSQL member of the highly available pair (docker-compose.ha.yml, ADR #540): the official
# PostgreSQL 18.7 image with Patroni, which runs the server, holds the leader key in etcd, and
# promotes the synchronous standby when the primary is gone.
#
# Two stages, and no package manager in either. Patroni is Python: it is installed into a virtual
# environment on the official Python image the appliance itself is built on, every package pinned
# by hash (requirements.txt, `--require-hashes`, so a changed upload fails the build), and the
# interpreter and that environment are copied into the Debian PostgreSQL image, whose libraries are
# the ones that interpreter was built against (both are Debian 13). Nothing is fetched from a
# distribution mirror, so a build is the same on any day: rebuild on a new PostgreSQL or Python
# patch release, the way the appliance's image is.
#
# As deploy/postgres/Dockerfile does, the server **starts as `postgres`** and `gosu` is removed. The
# user is renumbered to 70, the Alpine image's, so the password files db-secret writes for the
# database (owner 70, mode 0400) are this image's too.
#
# Pin both bases by digest in production:
#   docker pull postgres:18.7-trixie && docker inspect --format='{{index .RepoDigests 0}}' postgres:18.7-trixie
ARG PYTHON_IMAGE=python:3.14.10-slim-trixie
ARG POSTGRES_IMAGE=postgres:18.7-trixie

FROM ${PYTHON_IMAGE} AS patroni
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/patroni \
    && /opt/patroni/bin/pip install --no-cache-dir --no-deps --require-hashes -r /tmp/requirements.txt \
    && /opt/patroni/bin/pip uninstall --yes pip

FROM ${POSTGRES_IMAGE}
ARG PYTHON_MINOR=3.14
COPY --from=patroni /usr/local/bin/python${PYTHON_MINOR} /usr/local/bin/
COPY --from=patroni /usr/local/lib/libpython${PYTHON_MINOR}.so.1.0 /usr/local/lib/
COPY --from=patroni /usr/local/lib/python${PYTHON_MINOR} /usr/local/lib/python${PYTHON_MINOR}
COPY --from=patroni /opt/patroni /opt/patroni
RUN set -eux; \
    rm -rf /usr/local/lib/python${PYTHON_MINOR}/site-packages/pip*; \
    ln -s python${PYTHON_MINOR} /usr/local/bin/python3; \
    ln -s /opt/patroni/bin/patroni /opt/patroni/bin/patronictl /usr/local/bin/; \
    ldconfig; \
    patroni --version; \
    rm -f /usr/local/bin/gosu; \
    ! command -v gosu; \
    groupmod -g 70 postgres; \
    usermod -u 70 -g 70 postgres; \
    chown -R postgres:postgres /var/lib/postgresql /var/run/postgresql; \
    install -d -m 0755 /etc/patroni
COPY --chmod=0755 entrypoint.sh /usr/local/bin/netcorenoc-patroni
COPY --chmod=0755 post-bootstrap.sh /usr/local/bin/netcorenoc-post-bootstrap
COPY --chmod=0644 patroni.yml /etc/patroni/patroni.yml
USER postgres
ENTRYPOINT ["/usr/local/bin/netcorenoc-patroni"]
