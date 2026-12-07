# NetCoreNOC proxy — container image (ADRs #512, #527).
#
#   curl -fsSLO https://noc.example.com/proxy/netcorenoc-proxy.pyz -O https://noc.example.com/proxy/Dockerfile
#   sha256sum netcorenoc-proxy.pyz Dockerfile      # compare with the broker's page
#   docker build --build-arg PROXY_SHA256=<the proxy's SHA-256 there> -t netcorenoc-proxy .
#   (umask 077; printf '%s\n' 'ncp_...' > proxy.token) && sudo chown 10162 proxy.token
#   docker run -d --name netcorenoc-proxy --restart unless-stopped \
#     --network host --read-only --cap-drop ALL --security-opt no-new-privileges \
#     -e NETCORENOC_PROXY_SERVER=https://noc.example.com \
#     -v "$PWD/proxy.token:/run/secrets/proxy.token:ro" \
#     -v netcorenoc-proxy:/var/lib/netcorenoc-proxy \
#     netcorenoc-proxy
#   docker exec netcorenoc-proxy netcorenoc-proxy test
#
# --network host keeps each device's own address: a port mapping (-p 162:1162/udp) can rewrite
# every sender to the bridge's gateway (rootless Docker, Docker Desktop, some NAT setups), and the
# appliance would see one device. With host networking the proxy listens on UDP 1162 of the host:
# point the devices at it, or redirect 162 there (see the guide); `test` warns when it sees the NAT.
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
 && install -d -m 0755 /opt/netcorenoc-proxy \
 && printf '#!/bin/sh\nexec python3 -I /opt/netcorenoc-proxy/netcorenoc-proxy.pyz \\\n  --token-file "${NETCORENOC_PROXY_TOKEN_FILE:-/run/secrets/proxy.token}" --listen "${NETCORENOC_PROXY_LISTEN:-0.0.0.0:1162}" "$@"\n' \
      > /usr/local/bin/netcorenoc-proxy \
 && chmod 0755 /usr/local/bin/netcorenoc-proxy

# The directory exists first: COPY --chmod would give a directory it creates the file's 0644,
# which no one but root can enter.
COPY --chmod=0644 netcorenoc-proxy.pyz /opt/netcorenoc-proxy/netcorenoc-proxy.pyz
RUN if [ -n "$PROXY_SHA256" ]; then \
      echo "$PROXY_SHA256  /opt/netcorenoc-proxy/netcorenoc-proxy.pyz" | sha256sum -c - \
      || { echo "netcorenoc-proxy.pyz is not the one the broker's page shows: refusing to build" >&2; exit 1; }; \
    fi

USER netcorenoc-proxy
VOLUME /var/lib/netcorenoc-proxy
EXPOSE 1162/udp
HEALTHCHECK --interval=60s --timeout=10s CMD ["netcorenoc-proxy", "status"]
ENTRYPOINT ["netcorenoc-proxy"]
CMD ["run"]
