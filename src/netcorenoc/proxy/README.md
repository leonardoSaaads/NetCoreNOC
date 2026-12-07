# NetCoreNOC proxy

The NetCoreNOC proxy receives a network's SNMP traps **inside that network** and forwards them to
the NetCoreNOC appliance over HTTPS. Use it for a broker whose devices the appliance cannot reach
directly — behind a customer's firewall, across a WAN, behind NAT. Zabbix's proxy plays the same
role for Zabbix.

```
 devices ──UDP 162──▶  NetCoreNOC proxy  ══HTTPS 443══▶  NetCoreNOC appliance
                       │ writes each trap to disk first      (the broker's token)
                       └ keeps them while the link is down
```

* **One file, nothing else to install.** The proxy is `netcorenoc-proxy.pyz`, about 40 KB, built
  from the appliance's own code. Download it from the appliance itself. It needs only Python 3.10
  or newer: not the appliance, its database or its SNMP libraries.
* **Nothing is lost while the link is down.** Every trap is written to the proxy's disk (its
  *buffer*) before anything else happens. The proxy sends traps in numbered batches and forgets
  one only after the server says it has stored it. The server recognises a batch sent twice.
* **Outbound only.** The proxy opens HTTPS connections to the server; nothing connects to the
  proxy except the devices, on UDP 162. The token travels only to the server you configured, and
  only over HTTPS.
* **You can see it work.** The proxy writes a log, `netcorenoc-proxy status` shows its counters,
  and `netcorenoc-proxy test` checks every step to the server. The broker's page shows when the
  proxy last connected, from which host, how many traps are waiting on its disk, and the last
  test it sent.

## Contents

1. [Before you start](#1-before-you-start)
2. [Install on Linux](#2-install-on-linux)
3. [Install on Windows](#3-install-on-windows)
4. [Run it in Docker](#4-run-it-in-docker)
5. [Check that it works](#5-check-that-it-works)
6. [Operate it](#6-operate-it)
7. [Configuration reference](#7-configuration-reference)
8. [Troubleshooting](#8-troubleshooting)
9. [How it works](#9-how-it-works)
10. [Installing from GitHub, and checking a build yourself](#10-installing-from-github-and-checking-a-build-yourself)

## 1. Before you start

**In NetCoreNOC:**

1. Go to **Broker → All brokers → Add a broker** and choose **Remote proxy**.
2. Copy the token it shows you. It starts with `ncp_`, and it is **shown once**: NetCoreNOC keeps
   only its hash. If you lose it, open the broker and choose **Administer → New token**. Issuing a
   new token asks for your password and authenticator code, and the old token stops working
   immediately.

**On the proxy's host:**

| Needs | Why |
|---|---|
| Python 3.10 or newer | The proxy is a Python zip application. On Linux, `python3 --version`. On Windows, install it from python.org for all users. |
| Outbound **TCP 443** to the appliance | The proxy sends batches over HTTPS. If your network requires an HTTP proxy, set `http_proxy` in the configuration (`HTTPS_PROXY` in the environment is ignored, so `test` checks the real path). |
| Inbound **UDP 162** from the devices | The devices send their traps here. Any port can be used; 162 is the standard. |
| About 1 GB of free disk | The buffer, used only while the link is down. Change its size with `spool_max_mb`. |

## 2. Install on Linux

The installer downloads the proxy from your appliance and verifies its SHA-256. It then:

* creates an unprivileged user and installs a hardened systemd service;
* asks for the token, which is not shown as you paste it;
* starts the service and runs the test.

```sh
curl -fsSLO https://noc.example.com/proxy/install.sh
echo '<install.sh SHA-256>  install.sh' | sha256sum -c - \
  && sudo sh install.sh --server https://noc.example.com --sha256 <netcorenoc-proxy.pyz SHA-256>
```

The broker's page, under **Install the proxy**, gives these lines with both hashes filled in. The
installer runs as root, so it is checked **before** it runs; `--sha256` then makes the installer
refuse any proxy but the one the console shows. The page reached you over the console's own signed-in
session, so a file changed anywhere between the appliance and this host fails the check.

`--server` takes a name or an address:

| You type | It uses |
|---|---|
| `noc.example.com` | `https://noc.example.com` |
| `203.0.113.10` or `203.0.113.10:8443` | `https://203.0.113.10` / `https://203.0.113.10:8443` |
| `2001:db8::10` | `https://[2001:db8::10]` |
| `https://[2001:db8::10]:8443` | as typed — an IPv6 address with a port is always written in brackets |

With an address, the appliance's certificate must name that address (`subjectAltName = IP:…`), or
TLS is refused; `test` says so. If the certificate comes from your own CA, add
`--ca-file /path/to/ca.pem`: the installer downloads through it and writes `ca_file` for the proxy.

What it creates:

| Path | What |
|---|---|
| `/opt/netcorenoc-proxy/netcorenoc-proxy.pyz` | The program |
| `/usr/local/bin/netcorenoc-proxy` | The command: `netcorenoc-proxy test`, `status`, `report`. It runs Python isolated (`-I`): no `PYTHONPATH`, no user packages, nothing from the current directory. |
| `/etc/netcorenoc-proxy/proxy.conf` | The configuration ([reference](#7-configuration-reference)) |
| `/etc/netcorenoc-proxy/proxy.token` | The token, readable by the proxy's user only (`0600`) |
| `/var/lib/netcorenoc-proxy/spool/` | The buffer |
| `/var/log/netcorenoc-proxy/proxy.log` | The log, rotated at 10 MB with five files kept |
| `netcorenoc-proxy.service` | The service. It runs as `netcorenoc-proxy` with one capability (binding UDP 162) and a read-only system. |

**Upgrade.** Run the same command again. It keeps the configuration, the token and the buffer, and
installs the version your appliance now serves.

**Uninstall.** Run `sudo sh install.sh --uninstall`. Add `--purge` to remove the configuration, the
token and the buffer as well.

**Install by hand.** Download `netcorenoc-proxy.pyz`, `proxy.conf` and `netcorenoc-proxy.service`
from `https://noc.example.com/proxy/`. Check them against `SHA256SUMS`. Then put them where the
table above says, replacing `@PYTHON@` in the unit with the path of `python3`.

## 3. Install on Windows

In PowerShell **as Administrator**:

```powershell
Invoke-WebRequest https://noc.example.com/proxy/install.ps1 -OutFile install.ps1 -UseBasicParsing
if ((Get-FileHash install.ps1).Hash -ne '<install.ps1 SHA-256>') { throw 'install.ps1 is not the one the console shows' }
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Server https://noc.example.com -Sha256 <netcorenoc-proxy.pyz SHA-256>
```

The broker's page fills both hashes in. `-Server` takes a name or an address, as on Linux.

The installer:

* installs the program in `C:\Program Files\NetCoreNOC Proxy\`;
* puts the configuration, token, buffer and log in `C:\ProgramData\NetCoreNOC Proxy\`, with the
  token readable only by SYSTEM and Administrators;
* registers the scheduled task **NetCoreNOC Proxy**, which runs at boot as SYSTEM and restarts if
  it stops;
* opens UDP 162 in Windows Firewall for the proxy, then runs the test.

If the Windows **SNMP Trap** service is running, it holds UDP 162. Stop it first:
`Stop-Service SNMPTRAP; Set-Service SNMPTRAP -StartupType Disabled`.

Uninstall with `.\install.ps1 -Uninstall`. Add `-Purge` to remove the data as well.

## 4. Run it in Docker

```sh
curl -fsSLO https://noc.example.com/proxy/netcorenoc-proxy.pyz -O https://noc.example.com/proxy/Dockerfile
printf '%s  %s\n' <pyz SHA-256> netcorenoc-proxy.pyz <Dockerfile SHA-256> Dockerfile | sha256sum -c -
docker build --build-arg PROXY_SHA256=<pyz SHA-256> -t netcorenoc-proxy .
(umask 077; printf '%s\n' 'ncp_…your token…' > proxy.token) && sudo chown 10162 proxy.token
docker run -d --name netcorenoc-proxy --restart unless-stopped \
  --network host --read-only --cap-drop ALL --security-opt no-new-privileges \
  -e NETCORENOC_PROXY_SERVER=https://noc.example.com \
  -v "$PWD/proxy.token:/run/secrets/proxy.token:ro" \
  -v netcorenoc-proxy:/var/lib/netcorenoc-proxy \
  netcorenoc-proxy
docker exec netcorenoc-proxy netcorenoc-proxy test
```

* **Why `--network host`.** The device's source address *is* the device for NetCoreNOC. A port
  mapping (`-p 162:1162/udp`) keeps it on a standard Linux Docker, but rewrites every sender to the
  bridge's gateway under rootless Docker, Docker Desktop and some NAT setups — and the appliance
  would see one device. With host networking the proxy listens on **UDP 1162** of the host (it runs
  without root and with no capability). Point the devices at 1162, or redirect 162 there, which
  keeps the source address:
  `iptables -t nat -A PREROUTING -p udp --dport 162 -j REDIRECT --to-ports 1162`.
  If you keep `-p 162:1162/udp`, `test` warns when every trap seems to come from the gateway.
* **The token file** is readable by its owner alone (`0600`), and the container runs as uid
  10162: hence the `chown`. Without it the proxy stops with *this user cannot read it*.
* **Hardened.** Read-only root file system, every capability dropped, no privilege escalation; it
  writes only to its volume. `NETCORENOC_PROXY_LISTEN` changes the port it listens on.
* **Pinned.** `PROXY_SHA256` makes the build fail on any other `netcorenoc-proxy.pyz`. To pin the
  base image too: `--build-arg PYTHON_IMAGE=python:3.14-slim-trixie@sha256:<digest>`.
* The buffer lives in the `netcorenoc-proxy` volume, so traps waiting for the server survive a new
  container.
* The log goes to `docker logs netcorenoc-proxy`.
* With Docker Compose or Swarm, mount the token as a secret at `/run/secrets/proxy.token`.

## 5. Check that it works

**1. On the proxy's host.**

```
$ netcorenoc-proxy test
[ OK ] configuration /etc/netcorenoc-proxy/proxy.conf
[ OK ] DNS           noc.example.com → 203.0.113.10
[ OK ] TCP           203.0.113.10:443 answers (23 ms)
[ OK ] TLS           TLSv1.3, certificate valid for noc.example.com until Mar  1 12:00:00 2027 GMT
[ OK ] token         accepted — the broker's page shows test 4f2a9c
[ OK ] service       running (pid 812), listening on UDP 0.0.0.0:162, 0 trap(s) received
[ OK ] listener      a test datagram to UDP 162 was received
[ OK ] buffer        empty — everything received was delivered (1024 MB available)

All checks passed.
```

The test follows a trap's path, one step per line. Every failure ends with a line starting `→`
that says what to do. The test sends no trap and creates nothing in NetCoreNOC.

**2. In NetCoreNOC.** Open the broker's page. Its status reads **Receiving**, and **Its proxy**
shows:

* when the proxy last connected, from which host and address, and its version;
* the traps waiting on its disk;
* **Last test 4f2a9c, a few seconds ago**: the same identifier the test printed. That proves the
  test reached this broker, with this token.

**3. A real trap, end to end.** From a device, or from any host with the Net-SNMP tools:

```sh
snmptrap -v 2c -c public PROXY-HOST:162 '' 1.3.6.1.6.3.1.1.5.3 \
  1.3.6.1.2.1.2.2.1.1.7 i 7
```

That trap is `linkDown`, for interface 7. Within seconds it is in the broker's **Situations**, and
the proxy's `status` shows `received 1`, `forwarded 1`.

## 6. Operate it

| Task | Linux | Windows |
|---|---|---|
| Counters: received, forwarded, waiting, dropped, last error | `netcorenoc-proxy status` | `& python "C:\Program Files\NetCoreNOC Proxy\netcorenoc-proxy.pyz" --config "C:\ProgramData\NetCoreNOC Proxy\proxy.conf" status` |
| Every step to the server | `netcorenoc-proxy test` | the same, with `test` |
| Log | `tail -f /var/log/netcorenoc-proxy/proxy.log` | `C:\ProgramData\NetCoreNOC Proxy\logs\proxy.log` |
| Start-up errors | `journalctl -u netcorenoc-proxy` | Task Scheduler → NetCoreNOC Proxy → History |
| Restart after a change | `systemctl restart netcorenoc-proxy` | `Stop-ScheduledTask "NetCoreNOC Proxy"; Start-ScheduledTask "NetCoreNOC Proxy"` |
| More detail in the log | `log_level = debug`, then restart | the same |

**A new token.** On the broker's page, choose **Administer → New token** and confirm with your
password and authenticator code. Paste the new token into `/etc/netcorenoc-proxy/proxy.token`, then
restart the service. The old token stops immediately, so the proxy keeps its traps on disk until it
has the new one. Nothing is lost.

**The buffer.** Traps wait in `spool_dir` while the server cannot be reached. Each is sent, in
order, once the server answers. When the buffer reaches `spool_max_mb`, new traps are **dropped and
counted**. `status`, the log and the broker's page all show the count. One trap is a few hundred
bytes, so 1024 MB holds millions.

**Switch the broker off.** While a broker is switched off in NetCoreNOC, the server refuses its
proxy, and the proxy keeps the traps on its own disk.

## 7. Configuration reference

`/etc/netcorenoc-proxy/proxy.conf` on Linux, `C:\ProgramData\NetCoreNOC Proxy\proxy.conf` on
Windows. Every key has a default except `server`. A flag with the same name (`--listen 0.0.0.0:1162`)
overrides the file.

| Key | Default | What |
|---|---|---|
| `server` | (required) | The appliance: a name or an address, such as `https://noc.example.com`, `https://203.0.113.10` or `https://[2001:db8::10]:8443` (a bare name or address means `https://`). HTTPS only, because the token travels with every batch. Plain `http://` is accepted only for a server on the same host. |
| `token_file` | `/etc/netcorenoc-proxy/proxy.token` | The broker's token, alone in a file only the proxy's user can read. In a container, `NETCORENOC_PROXY_TOKEN` replaces it. |
| `listen` | `0.0.0.0:162` | The UDP address and port the devices send their traps to. `[::]:162` listens on IPv6 **and** IPv4: an IPv4 device is still its IPv4 address (`allowed_sources` written in IPv4 still applies). |
| `allowed_sources` | (every source) | Addresses or CIDRs accepted, comma-separated, such as `10.20.0.0/16, 192.0.2.10`. Others are refused and counted. |
| `spool_dir` | `/var/lib/netcorenoc-proxy/spool` | The buffer. |
| `spool_max_mb` | `1024` | The buffer's maximum size, from 16 to 1048576 MB. |
| `ca_file` | (the system's) | A CA bundle for a server certificate that is not from a public CA. |
| `http_proxy` | (none: direct) | An HTTP proxy your network requires, `http://host:port`. HTTPS goes through it (CONNECT) and the certificate is still verified end to end. The environment's `HTTPS_PROXY` is ignored. |
| `log_file` | (standard error) | The log file. It is rotated at `log_size_mb`, and five old files are kept. |
| `log_size_mb` | `10` | |
| `log_level` | `info` | `debug`, `info`, `warning` or `error`. |
| `status_file` | `/var/lib/netcorenoc-proxy/status.json` | Rewritten by the running proxy every 5 s. `status` and `test` read it. |

## 8. Troubleshooting

Run `netcorenoc-proxy test` first. It checks each step in the order a trap travels and ends with
one line — `RESULT: blocked at TLS — …` or `RESULT: traps from this host reach NetCoreNOC.` — which
is what to tell the NOC on the phone.

To send the NOC everything at once, run:

```sh
sudo netcorenoc-proxy report > proxy-report.txt
```

One page: the version and the host, the configuration (the token file's path, never the token), the
test with its result line, the status, the latest senders and the end of the log. **The token never
appears in it**, even where the log mentions one. On Windows:
`& python -I "C:\Program Files\NetCoreNOC Proxy\netcorenoc-proxy.pyz" --config "C:\ProgramData\NetCoreNOC Proxy\proxy.conf" report > proxy-report.txt`.

The table covers what `test` reports, and what to do.

| What you see | Why | What to do |
|---|---|---|
| `DNS … does not resolve` | The host cannot resolve the appliance's name. | Check the name in `server`, and the host's DNS (`/etc/resolv.conf`). |
| `TCP … unreachable — timed out` | A firewall or ACL drops the traffic. | Allow outbound TCP 443 from this host to the appliance. If your network requires an HTTP proxy, set `http_proxy = http://host:port`. |
| `DNS … cannot use that address family` | `server` is an IPv6 address and this host has no IPv6. | Name the server by its IPv4 address, or by a name. |
| `TCP … unreachable — connection refused` | Nothing listens there. | Check the port in `server`. The appliance is usually behind a reverse proxy on 443. |
| `TLS … certificate is not trusted` | The certificate is self-signed or from a private CA. | Set `ca_file = /path/to/ca.pem`. |
| `TLS … mismatch` | The certificate does not name what `server` says — often an address where the certificate has only a name. | Use the name the certificate carries, or give the appliance a certificate with `IP:<address>` in its subjectAltName. |
| `sources … from <gateway>` | A container's port mapping rewrote every device to one address. | Run the container with `--network host` ([section 4](#4-run-it-in-docker)). |
| `token … HTTP 401` | The token is wrong, or a new one was issued. | Issue a new token on the broker's page. Paste it into `token_file` and restart. |
| `token … HTTP 403` | The broker is switched off. | Switch it on in NetCoreNOC. |
| `service … not running` | The service stopped, or never started. | `journalctl -u netcorenoc-proxy -n 50` says why. The usual causes are the next two rows. |
| `cannot listen on UDP …:162: permission denied` | The process lacks the capability to bind port 162. | The systemd unit grants it. If you run the proxy by hand, use a port above 1024 or `sudo`. |
| `cannot listen … another program holds it` | `snmptrapd`, or the Windows SNMP Trap service, holds port 162. | `systemctl disable --now snmptrapd`. On Windows, stop `SNMPTRAP`. |
| `listener … was not seen` | The proxy listens on another address. | Check `listen`. |
| `buffer … trap(s) dropped` | The buffer filled while the link was down. | Raise `spool_max_mb`, and restore the link sooner. |
| The broker page says **Waiting for its proxy** | The proxy has never connected. | Run `test` on the proxy's host. |
| It says **Proxy silent** | The proxy has not called for over 3 minutes, though it does every minute. | The link or the service is down. Run `test`, then read the log. |
| `status` shows traps received but none forwarded | The link is down. | The traps are safe on disk. The log's warnings name the cause. |
| No trap is received at all | The devices send elsewhere, or a firewall on the way drops UDP 162. | On the proxy, run `tcpdump -ni any udp port 162` while a device sends one. If you see nothing, the traps never reach the host. |

## 9. How it works

* **Receive.** One thread reads the UDP socket. It writes each burst of datagrams to the buffer in
  one durable write: a group commit, `fdatasync`. A datagram from outside `allowed_sources` is
  refused and counted.
* **Buffer.** The buffer is an append-only log in 64 MB segments, each record with its own CRC. It
  uses the same code and the same format as the appliance's trap spool. A crash in the middle of a
  write loses only that unfinished write, never a stored trap. When the proxy restarts, it carries
  on from the last batch the server confirmed.
* **Forward.** Another thread sends up to 500 traps per batch to `POST /api/brokers/ingest`, with
  the token as a bearer credential. The proxy moves its cursor only after the server answers that
  it has stored the batch. If the answer is lost, the proxy sends the batch again, and the server
  skips the traps it already has. After a failure it waits 1, 2, 5, 10, 30 and then 60 seconds
  between attempts, for as long as it takes.
* **Heartbeat.** With nothing to send for a minute, the proxy reports that it is alive. The report
  carries the traps waiting on its disk, the traps it dropped and its host name. This is how the
  broker's page tells a quiet network from a proxy that is down.
* **No parsing.** The proxy forwards the datagrams as received. The appliance decodes them with its
  own SNMP policy and catalogue, so no configuration can differ between the two.
* **The token.** Only its SHA-256 is kept on the appliance, which compares it in constant time. A
  new token replaces it immediately. On the proxy, the token is read from a `0600` file or an
  environment variable, and never from the command line.

## 10. Installing from GitHub, and checking a build yourself

The proxy is stdlib-only Python — ten small modules under `src/netcorenoc/` — so it *could* be
fetched straight from `raw.githubusercontent.com/…/refs/heads/main/src/netcorenoc/proxy/`. **Do not
install it that way:**

* **`main` moves.** Whatever is pushed next is what the next install runs, as root, with nothing
  to compare it against: a branch is not a release, and a compromised account or a bad merge would
  reach every new proxy.
* **Version skew.** The proxy speaks the appliance's ingest protocol. The appliance serves the
  proxy built from its own code, so the two always agree; `main` may be ahead of — or behind —
  the appliance a customer runs.
* **Reachability.** A customer's host usually may reach the appliance and nothing else; GitHub is
  one more host to open in their firewall, and one more party in the supply chain.

What GitHub *is* good for is **checking** what the appliance serves. The build is reproducible —
the same code gives the same bytes — so anyone can rebuild it from the release tag the appliance
runs and compare:

```sh
git clone --depth 1 --branch v<version> https://github.com/leonardoSaaads/NetCoreNOC.git
cd NetCoreNOC
PYTHONPATH=src python3 -I -c 'import sys; sys.path.insert(0, "src"); from netcorenoc.proxy import package; print(package.sha256())'
```

The hash it prints must equal the one on the broker's page and in `/proxy/SHA256SUMS`. If it does
not, the appliance is not serving the code of that release.
