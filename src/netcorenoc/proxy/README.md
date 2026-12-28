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

* **One command, one file.** The proxy is `netcorenoc-proxy.pyz`, about 60 KB, built from the
  appliance's own code. It needs Python 3.10 or newer, or Docker: not the appliance, its database
  or its SNMP libraries.
* **Nothing is lost while the link is down.** Every trap is written to the proxy's disk (its
  *buffer*) before anything else happens. The proxy sends traps in numbered batches and forgets
  one only after the server says it has stored it. The server recognises a batch sent twice.
* **Outbound only.** The proxy opens HTTPS connections to the server; nothing connects to the
  proxy except the devices, on UDP 162. The token travels only to the server you configured, and
  only over HTTPS.
* **It reads the site's devices when asked** (from v0.34.0). The broker's own SNMP access reaches it with
  each reading, over HTTPS, and stays in memory: never on its disk, in its log or in `status`. Allow it
  UDP 161 to the devices.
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
10. [Checking a build yourself](#10-checking-a-build-yourself)

## 1. Before you start

**In NetCoreNOC**, go to **Broker → All brokers → Add a broker** and choose **Remote proxy**. The
page then shows **one command with everything in it**, for Linux, Docker and Windows. Copy it now:
the token inside it is **shown once**, because NetCoreNOC keeps only its hash. If you lose it, open
the broker and choose **Administer → New token**.

**On the proxy's host:**

| Needs | Why |
|---|---|
| Python 3.10 or newer with systemd, **or** Docker | The installer uses what the host has. On Windows, install Python from python.org for all users. |
| Outbound **TCP 443** to the appliance | The proxy sends batches over HTTPS. If your network requires an HTTP proxy, set `http_proxy` in the configuration (`HTTPS_PROXY` in the environment is ignored, so `test` checks the real path). |
| Inbound **UDP 162** from the devices | The devices send their traps here. Any port can be used; 162 is the standard. |
| About 1 GB of free disk | The buffer, used only while the link is down. Change its size with `spool_max_mb`. |

## 2. Install on Linux

Paste the command from the broker's page into a terminal. It looks like this:

```sh
curl -fsSL https://noc.example.com/proxy/install.sh | \
  NETCORENOC_PROXY_TOKEN='ncp_…' sh -s -- \
  --server https://noc.example.com
```

Or install **only the proxy**, without the page and without the rest of NetCoreNOC. The same
script asks for the appliance's address and the broker's token:

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/src/netcorenoc/proxy/install_proxy.sh | sh
```

Either way, the installer:

* checks the token and the address before it downloads anything;
* downloads the proxy **from your appliance** and checks its SHA-256. The two always agree;
* installs a hardened systemd service with its own user. Without systemd or Python 3.10, and on
  NixOS, it runs the [container](#4-run-it-in-docker) instead;
* starts it, runs the test, and prints the line that opens your firewall if one is active.

It uses `sudo` or `doas` only for the steps that need root. The page turns green within a second of
the proxy's first call.

**Options**

| Option | What |
|---|---|
| `--server` | The appliance: `noc.example.com`, `203.0.113.10:8443`, `2001:db8::10` or `https://[2001:db8::10]:8443`. No scheme means `https://`; an IPv6 address with a port is written in brackets. |
| `--docker`, `--systemd` | How it runs. The default is what the host has. |
| `--listen` | Where the devices send their traps. The default is `0.0.0.0:162`. |
| `--token-file` | Read the token from a file, for automation. |
| `--pin` | The key of an appliance that signed its own certificate. The page fills it in. |
| `--ca-file` | The CA that signs the appliance's certificate, when it is a private one. |
| `--sha256` | Refuse any proxy but this one. The page shows the value under **Files, guide and a private certificate**. |

**A self-signed appliance** needs nothing more: the page's command carries the appliance's public
key (`--pinnedpubkey`, `--pin`). A server with any other key is refused before a byte is used, and
the proxy then trusts that certificate alone. When you replace the certificate with a new key,
run the page's command again.

**The token and your shell.** The token is in an environment variable, which other users of the
host cannot read, and never in an argument, which they can. The line may stay in your shell's
history. If that matters, use the bare command and paste the token when it asks.

What it creates:

| Path | What |
|---|---|
| `/opt/netcorenoc-proxy/netcorenoc-proxy.pyz` | The program |
| `/usr/local/bin/netcorenoc-proxy` | The command: `netcorenoc-proxy test`, `status`, `token`, `report`. It runs Python isolated (`-I`): no `PYTHONPATH`, no user packages, nothing from the current directory. |
| `/etc/netcorenoc-proxy/proxy.conf` | The configuration ([reference](#7-configuration-reference)) |
| `/etc/netcorenoc-proxy/proxy.token` | The token, readable by the proxy's user only (`0600`) |
| `/etc/netcorenoc-proxy/ca.pem` | The appliance's certificate or CA, when `--pin` or `--ca-file` was given |
| `/var/lib/netcorenoc-proxy/spool/` | The buffer |
| `/var/log/netcorenoc-proxy/proxy.log` | The log, rotated at 10 MB with five files kept |
| `netcorenoc-proxy.service` | The service. It runs as `netcorenoc-proxy` with one capability (binding UDP 162) and a read-only system. |

**Upgrade.** Run either command again. It keeps the address, the token, the certificate and the
buffer, asks nothing, and installs the version your appliance now serves.

**Uninstall.** Run either command with `--uninstall` after `sh -s --`. Add `--purge` to remove the
configuration, the token and the buffer as well.

**Install by hand.** Download `netcorenoc-proxy.pyz`, `proxy.conf` and `netcorenoc-proxy.service`
from `https://noc.example.com/proxy/`. Check them against `SHA256SUMS`. Then put them where the
table above says, replacing `@PYTHON@` in the unit with the path of `python3`.

## 3. Install on Windows

In PowerShell **as Administrator**, paste the lines from the broker's page (**Windows** tab):

```powershell
$env:NETCORENOC_PROXY_TOKEN = 'ncp_…'
Invoke-WebRequest https://noc.example.com/proxy/install.ps1 -OutFile install-proxy.ps1 -UseBasicParsing
powershell -ExecutionPolicy Bypass -File .\install-proxy.ps1 -Server https://noc.example.com
```

Without the first line, it asks for the token. `-Server` takes a name or an address, as on Linux.
An appliance with its own certificate must be trusted by Windows first: import its CA under
**Trusted Root Certification Authorities**.

The installer:

* installs the program in `C:\Program Files\NetCoreNOC Proxy\`;
* puts the configuration, token, buffer and log in `C:\ProgramData\NetCoreNOC Proxy\`, with the
  token readable only by SYSTEM and Administrators;
* registers the scheduled task **NetCoreNOC Proxy**, which runs at boot as SYSTEM and restarts if
  it stops;
* opens UDP 162 in Windows Firewall for the proxy, then runs the test.

If the Windows **SNMP Trap** service is running, it holds UDP 162. Stop it first:
`Stop-Service SNMPTRAP; Set-Service SNMPTRAP -StartupType Disabled`.

Uninstall with `.\install-proxy.ps1 -Uninstall`. Add `-Purge` to remove the data as well.

## 4. Run it in Docker

Copy the command from the page's **Docker** tab. It is the same installer with `--docker`:

```sh
curl -fsSL https://noc.example.com/proxy/install.sh | \
  NETCORENOC_PROXY_TOKEN='ncp_…' sh -s -- --docker \
  --server https://noc.example.com
```

It builds the image from the files your appliance serves, puts the token in the volume through
standard input, starts the container `netcorenoc-proxy` and runs the test. Afterwards:

| Task | Command |
|---|---|
| Check every step | `docker exec netcorenoc-proxy netcorenoc-proxy test` |
| Counters | `docker exec netcorenoc-proxy netcorenoc-proxy status` |
| A new token, with no restart | `docker exec -it netcorenoc-proxy netcorenoc-proxy token` |
| Log | `docker logs -f netcorenoc-proxy` |

* **Why host networking.** The device's source address *is* the device for NetCoreNOC. A published
  port keeps it on a standard Linux Docker, but rewrites every sender to one address under rootless
  Docker and Docker Desktop. The installer uses `--network host`; on those two it publishes the
  port and says so. Use them for a trial only.
* **Hardened.** Read-only file system, no privilege escalation, every capability dropped. To bind
  UDP 162 the container starts as root with three capabilities (`NET_BIND_SERVICE`, `SETUID`,
  `SETGID`), opens the port, and becomes uid 10162 with none before it reads a packet. With a port
  above 1023 (`--listen 0.0.0.0:1162`) it never is root.
* **The volume** `netcorenoc-proxy` holds the token, the certificate and the buffer: traps waiting
  for the server survive a new container.
* **Compose, Swarm, Kubernetes.** Build the image from `/proxy/Dockerfile` and
  `/proxy/netcorenoc-proxy.pyz` (`--build-arg PROXY_SHA256=…` refuses any other). Set
  `NETCORENOC_PROXY_SERVER`, mount a volume at `/var/lib/netcorenoc-proxy` that uid 10162 can
  write, and give the token as a secret file at `/run/secrets/proxy.token` (readable by uid 10162
  alone, `0400`) or, on Kubernetes, as `NETCORENOC_PROXY_TOKEN` from a Secret. The image listens on
  UDP 1162 without privileges; `NETCORENOC_PROXY_LISTEN` changes it.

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

RESULT: traps from this host reach NetCoreNOC.
```

The test follows a trap's path, one step per line. Every failure ends with a line starting `→`
that says what to do. The test sends no trap and creates nothing in NetCoreNOC.

**2. In NetCoreNOC.** The broker's page draws the path — devices, proxy, NetCoreNOC — and turns
each step green as it works. **Its proxy** shows:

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
password and authenticator code. Then run the command it shows, or only:

```sh
sudo netcorenoc-proxy token
```

It asks for the token and saves it. The proxy uses it at once: there is nothing to restart. The old
token stops immediately, so the proxy keeps its traps on disk until it has the new one. Nothing is
lost.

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
| `token_file` | `/etc/netcorenoc-proxy/proxy.token` | The broker's token, alone in a file only the proxy's user can read. It is read again whenever it changes. The environment's `NETCORENOC_PROXY_TOKEN` replaces it. |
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
| `TLS … certificate is not trusted` | The certificate is self-signed or from a private CA, or was replaced. | Run the page's command again: it carries the appliance's key. With a private CA, add `--ca-file ca.pem`. |
| `TLS … mismatch` | The certificate does not name what `server` says — often an address where the certificate has only a name. | Use the name the certificate carries, or give the appliance a certificate with `IP:<address>` in its subjectAltName. |
| `sources … from <gateway>` | A container's port mapping rewrote every device to one address. | Use Docker as root on a Linux host, which keeps the addresses ([section 4](#4-run-it-in-docker)). |
| `token … HTTP 401` | The token is wrong, or a new one was issued. | Issue a new token on the broker's page, then `sudo netcorenoc-proxy token`. |
| `it holds no token yet`, `this is an example` | The token file is empty, or holds the `ncp_…` of an example. | The proxy keeps running and stores the traps. `sudo netcorenoc-proxy token`, and paste the real one. |
| `token … it may serve https:// now` | The appliance moved from HTTP to HTTPS. | Run the page's command again. |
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
  skips the traps it already has. After a failure it waits 1, 2, 5 and then 10 seconds between
  attempts, for as long as it takes. It sends at most ten batches a second.
* **Heartbeat.** The proxy calls as soon as it starts, and again after each minute with nothing to
  send, to report that it is alive. The report
  carries the traps waiting on its disk, the traps it dropped and its host name. This is how the
  broker's page tells a quiet network from a proxy that is down.
* **Read.** The answer to a call may name objects to read of a device, and the broker's access to read
  them with. The proxy reads them over SNMP (GET, GETNEXT and GETBULK: it has no SET), tells what came
  with its next call, and drops the access. While there are readings, it calls every ten seconds.
* **No parsing.** The proxy forwards the datagrams as received. The appliance decodes them with its
  own SNMP policy and catalogue, so no configuration can differ between the two.
* **The token.** Only its SHA-256 is kept on the appliance, which compares it in constant time. A
  new token replaces it immediately. On the proxy, the token is read from a `0600` file or an
  environment variable, never from an argument, and is read again when the file changes. A missing
  or wrong token never stops the proxy: it keeps receiving and storing traps, and says what to do.

## 10. Checking a build yourself

**Where each part comes from.** The *installer* is one script, the same file in both places: your
appliance serves it at `/proxy/install.sh`, and this repository holds it as
[`install_proxy.sh`](install_proxy.sh). The *program* always comes from your appliance, never from
GitHub, for two reasons:

* **They must agree.** The proxy speaks the appliance's ingest protocol. The appliance builds the
  proxy from its own code, while `main` may be ahead of the version you run.
* **A customer's host** can often reach the appliance and nothing else.

**What you trust.** The page's command trusts your appliance alone, over TLS or its pinned key.
The GitHub command also trusts this repository's `main` branch at that moment. In production, use
the page's command, or read the script before you run it:

```sh
curl -fsSLO https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/src/netcorenoc/proxy/install_proxy.sh
less install_proxy.sh
sh install_proxy.sh
```

**The build is reproducible**: the same code gives the same bytes. Anyone can rebuild the program
from the code the appliance runs and compare:

```sh
git clone https://github.com/leonardoSaaads/NetCoreNOC.git && cd NetCoreNOC
git checkout <the version or commit the appliance runs>
PYTHONPATH=src python3 -I -c 'import sys; sys.path.insert(0, "src"); from netcorenoc.proxy import package; print(package.sha256())'
```

The hash it prints must equal the one on the broker's page and in `/proxy/SHA256SUMS`. If it does
not, the appliance is not serving that code.
