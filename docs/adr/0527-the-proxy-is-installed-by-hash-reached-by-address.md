# 527. The proxy is installed by hash, reached by address and explained in one line

Release: v0.31.0

- **Context**: a customer's proxy is the one piece of NetCoreNOC that runs on a network the NOC
  does not run. The review against a Zabbix-proxy-like deployment found five gaps: the installer
  trusted whatever it downloaded; `--server` took a name only (an appliance known by its IPv4 or
  IPv6 address was refused or misread); `urllib` silently followed `HTTPS_PROXY` from the
  environment, so `test` checked one path and the batches took another; a failure was a list of
  checks with no conclusion; and the container recipe did not run as written (BuildKit's
  `COPY --chmod` made `/opt/netcorenoc-proxy` 0644; a root-owned 0600 token could not be read by
  uid 10162; `-p 162:1162/udp` can rewrite every device to the bridge's gateway).
- **Decision**:
  - **Supply chain.** The broker's page shows each file's SHA-256 (`/proxy/SHA256SUMS`) and every
    command checks it before running anything: `sha256sum -c` for `install.sh`, `--sha256` for the
    zipapp, `Get-FileHash` on Windows, `--build-arg PROXY_SHA256` (and an optional base image
    digest) for the image. Downloads are https-only (`--proto '=https' --tlsv1.2`); plain http is
    accepted for loopback alone, matched exactly. Python runs isolated (`-I`) everywhere it starts
    the zipapp. `--ca-file` installs a private CA once and an upgrade reuses it.
  - **Addresses.** `server` may be a name, an IPv4 address or an IPv6 address, bare or as a URL;
    a bare address becomes `https://…` (IPv6 bracketed) and an unbracketed IPv6 URL, credentials,
    a query or port 0 are refused by name. `listen = [::]:1162` is dual-stack; an IPv4 device heard
    there is its IPv4 address (`plain_source`), so `allowed_sources` and the appliance see one device.
  - **Outbound proxy.** `http_proxy = http://host:port` is the only proxy the batches use: the
    opener never reads the environment, and `test` checks DNS and TCP against that proxy.
  - **Troubleshooting.** `test` ends with one `RESULT:` line (reached / warnings on / blocked at
    *step* — *fix*); a TLS name or address mismatch names the SAN entry needed (`IP:` or `DNS:`);
    in a container, `test` warns when every trap comes from the gateway (NAT). `report` prints one
    page for the NOC — version, settings, test, status, latest senders, log tail — with the token
    and anything token-shaped hidden.
  - **Container.** `--network host --read-only --cap-drop ALL --security-opt no-new-privileges`;
    the directory exists before `COPY --chmod`; the token is `chown 10162`.
  - **Installing from GitHub.** Not recommended: `refs/heads/main` moves under the customer (an
    install is not reproducible), the proxy can be newer than the appliance it talks to, and many
    customer networks reach the NOC but not GitHub. The appliance serves the build that matches it;
    the guide (§10) shows how to rebuild it from a tag and compare the hash.
- **Consequences**: one new module in the zipapp (`proxy/report.py`), one key (`http_proxy`), no
  third-party dependency. Tested on a lab network: install by IP literal with a private CA, five
  devices, WAN outage buffered and drained, refused vs dropped firewall, CONNECT proxy with the
  environment's ignored, Docker pinned build and NAT detection. IPv6 is covered by unit tests only
  (the lab kernel had no AF_INET6).
