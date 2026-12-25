# NetCoreNOC proxy — container image (ADRs #512, #527, #562).
#
# The broker's page gives one command that downloads this, builds it, keeps the token and starts it:
# `install_proxy.sh --docker`. By hand, with Compose or in a cluster:
#
#   docker build --build-arg PROXY_SHA256=<the proxy's SHA-256 on the broker's page> -t netcorenoc-proxy .
#   docker run -d --name netcorenoc-proxy --restart unless-stopped \
#     --network host --read-only --cap-drop ALL --security-opt no-new-privileges \
#     -e NETCORENOC_PROXY_SERVER=https://noc.example.com \
#     -v netcorenoc-proxy:/var/lib/netcorenoc-proxy netcorenoc-proxy
#   docker exec -it netcorenoc-proxy netcorenoc-proxy token      # paste the broker's token
#   docker exec netcorenoc-proxy netcorenoc-proxy test
#
# The token: `netcorenoc-proxy token` keeps it in the volume; a secret mounted at
# /run/secrets/proxy.token (readable by uid 10162) or NETCORENOC_PROXY_TOKEN work too. Without one
# the proxy runs, keeps the traps it receives and says what is missing.
#
# --network host keeps each device's own address: a published port (-p 162:1162/udp) can rewrite
# every sender to the bridge's gateway (rootless Docker, Docker Desktop, some NAT setups), and the
# appliance would see one device; `test` warns when it sees that.
#
# The port: 1162, as an unprivileged user without a single capability. For 162 — where devices send
# by default — add `--user 0 -e NETCORENOC_PROXY_LISTEN=0.0.0.0:162 -e NETCORENOC_PROXY_RUN_AS=10162
# --cap-add NET_BIND_SERVICE --cap-add SETUID --cap-add SETGID`: it binds the port and becomes uid
# 10162, with no capability, before it reads anything.
#
# Supply chain: pin the base image by digest for a build that cannot change under you, e.g.
#   docker build --build-arg PYTHON_IMAGE=python:3.14-slim-trixie@sha256:<digest> ...
# and give PROXY_SHA256 so a different netcorenoc-proxy.pyz fails the build instead of running.
#
# The buffer lives in the volume, so traps waiting for the server survive a new container.
ARG PYTHON_IMAGE=python:3.14-slim-trixie
FROM ${PYTHON_IMAGE}

ARG PROXY_SHA256=""
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

RUN useradd --system --uid 10162 --home-dir /var/lib/netcorenoc-proxy --shell /usr/sbin/nologin netcorenoc-proxy \
 && install -d -m 0700 -o netcorenoc-proxy -g netcorenoc-proxy /var/lib/netcorenoc-proxy \
 && install -d -m 0755 /opt/netcorenoc-proxy

COPY --chmod=0755 <<'EOF' /usr/local/bin/netcorenoc-proxy
#!/bin/sh
token=/var/lib/netcorenoc-proxy/proxy.token
[ -e /run/secrets/proxy.token ] && token=/run/secrets/proxy.token
exec python3 -I /opt/netcorenoc-proxy/netcorenoc-proxy.pyz \
  --token-file "${NETCORENOC_PROXY_TOKEN_FILE:-$token}" \
  --listen "${NETCORENOC_PROXY_LISTEN:-0.0.0.0:1162}" \
  --ca-file "${NETCORENOC_PROXY_CA_FILE:-}" "$@"
EOF

# The directory exists first: COPY --chmod would give a directory it creates the file's 0644,
# which no one but root can enter.
COPY --chmod=0644 netcorenoc-proxy.pyz /opt/netcorenoc-proxy/netcorenoc-proxy.pyz
RUN if [ -n "$PROXY_SHA256" ]; then \
      echo "$PROXY_SHA256  /opt/netcorenoc-proxy/netcorenoc-proxy.pyz" | sha256sum -c - \
      || { echo "netcorenoc-proxy.pyz is not the one the broker's page shows: refusing to build" >&2; exit 1; }; \
    fi

USER 10162
VOLUME /var/lib/netcorenoc-proxy
EXPOSE 1162/udp
HEALTHCHECK --interval=60s --timeout=10s CMD ["netcorenoc-proxy", "status"]
ENTRYPOINT ["netcorenoc-proxy"]
CMD ["run"]
