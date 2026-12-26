# 512. The proxy: its own folder, one file to install, a test of every step

Release: v0.31.0

- **Context**: installing a broker's proxy meant installing the whole appliance and a command with
  no log, no way to tell what blocks it and nothing to show the integration works. Zabbix's proxy
  is installed alone from a package, keeps a buffer, logs, and shows on the server when it last
  called and what it holds.
- **Decision**: everything the proxy is lives in `src/netcorenoc/proxy/` — its code (the Python
  standard library only), its installers, its systemd unit, a Dockerfile, a sample configuration
  and its guide (`README.md`). The appliance serves it at `/proxy/` as **one file**,
  `netcorenoc-proxy.pyz` (a zip application built from the appliance's own modules, byte-stable),
  with `SHA256SUMS` the installers verify. These are public: code and documents, no secret.
- **Decision (operating it)**: one INI file (`proxy.conf`); a rotated log file; a status file the
  running proxy rewrites every 5 s; `netcorenoc-proxy test` checks, in the order a trap travels,
  the configuration, the token file's permissions, DNS, TCP, TLS, the token (a **probe** the
  broker's page shows by its identifier — never counted as a batch), the local listener (a probe
  datagram never forwarded as a trap) and the buffer, each failure with what to do; `status` prints
  the counters. Its heartbeat reports the traps waiting on its disk, the ones it dropped and its host
  (migration 0051), which the broker's page shows beside its install tabs (Linux, Windows, Docker).
- **Consequence**: the Linux installer runs it as its own user with one capability (UDP 162) under a
  hardened unit; the Windows installer as a scheduled task with a firewall rule. The buffer is the
  same durable spool as the appliance's, portable to Windows.
