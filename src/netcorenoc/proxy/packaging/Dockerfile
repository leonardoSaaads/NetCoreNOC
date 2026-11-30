# NetCoreNOC proxy — container image (ADR #512).
#
#   curl -fsSLO https://noc.example.com/proxy/netcorenoc-proxy.pyz
#   curl -fsSLO https://noc.example.com/proxy/Dockerfile
#   docker build -t netcorenoc-proxy .
#   printf '%s\n' 'ncp_...' > proxy.token && chmod 600 proxy.token
#   docker run -d --name netcorenoc-proxy --restart unless-stopped \
#     -p 162:1162/udp \
#     -e NETCORENOC_PROXY_SERVER=https://noc.example.com \
#     -v "$PWD/proxy.token:/run/secrets/proxy.token:ro" \
#     -v netcorenoc-proxy:/var/lib/netcorenoc-proxy \
#     netcorenoc-proxy
#   docker exec netcorenoc-proxy netcorenoc-proxy test
#
# The buffer lives in the volume, so traps waiting for the server survive a new container.
FROM python:3.12-slim

RUN useradd --system --uid 10162 --home-dir /var/lib/netcorenoc-proxy netcorenoc-proxy \
 && install -d -m 0700 -o netcorenoc-proxy -g netcorenoc-proxy /var/lib/netcorenoc-proxy \
 && printf '#!/bin/sh\nexec python3 /opt/netcorenoc-proxy/netcorenoc-proxy.pyz \\\n  --token-file "${NETCORENOC_PROXY_TOKEN_FILE:-/run/secrets/proxy.token}" --listen 0.0.0.0:1162 "$@"\n' \
      > /usr/local/bin/netcorenoc-proxy \
 && chmod 0755 /usr/local/bin/netcorenoc-proxy

COPY --chmod=0644 netcorenoc-proxy.pyz /opt/netcorenoc-proxy/netcorenoc-proxy.pyz

USER netcorenoc-proxy
VOLUME /var/lib/netcorenoc-proxy
EXPOSE 1162/udp
HEALTHCHECK --interval=60s --timeout=10s CMD ["netcorenoc-proxy", "status"]
ENTRYPOINT ["netcorenoc-proxy"]
CMD ["run"]
