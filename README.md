<p align="center">
  <img src="docs/media/logo.svg" width="72" height="72" alt="NetCoreNOC">
</p>

<h1 align="center">NetCoreNOC</h1>

<p align="center">
  <b>Traps in. Situations out. AI agents on call.</b><br>
  An open-source NOC for telecom networks: it correlates SNMP traps into situations with nothing to
  configure, and AI agents work the cases.
</p>

<p align="center">
  <a href="https://github.com/leonardoSaaads/NetCoreNOC/actions/workflows/ci.yml"><img src="https://github.com/leonardoSaaads/NetCoreNOC/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue.svg" alt="License: Apache-2.0"></a>
  <a href="https://github.com/leonardoSaaads/NetCoreNOC/releases"><img src="https://img.shields.io/github/v/release/leonardoSaaads/NetCoreNOC?sort=semver" alt="Latest release"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/film-poster.webp">
    <img src="docs/media/film.webp" width="960" alt="A five-minute film of NetCoreNOC: a fibre is cut and 450 traps become one situation; one command installs it and it loses no trap when its leader is killed; each network's traps reach its own Broker and a person approves what becomes work; AI agents take the case, read both ends of a fibre and find where its light is lost, and a person sends the update to the customer">
  </picture><br>
  <sub>Five minutes, no sound: 0:21 Install · 1:11 Broker · 2:27 NOC.<br>
  The product running on a simulated network with invented names; the waits are cut, and the week
  behind the KPIs was simulated. The agents run an open model (gpt-oss 20B) on the same machine.</sub>
</p>

## What it does

* **Broker**: point your equipment's traps at it. It discovers devices and alarm types, groups related
  alarms into **situations**, names the probable root cause and shows *why* each alarm was grouped.
  No MIBs, no inventory, no topology files. A device that is off sends nothing, so it is asked; syslog
  and gNMI (through gNMIc) come in too, when you want them.
* **NOC**: confirm a situation's grouping, press *Start working this*, and it becomes a **case**,
  with a queue, clocks, a customer update and **whose circuits it reaches**. Each **customer** keeps its book — instructions,
  circuits, documents, its equipment's credentials and its email. **AI agents** (any
  OpenAI-compatible model, a local Ollama or Claude) take the case, read the customer's devices with
  read-only commands (SSH, SNMP, secure Telnet) and email the customer update; the customer's reply
  comes back to the case. Agents lease short-lived tokens and never see a password.
* **Secure by default**: two-factor sign-in for every person, or your company's own accounts
  ([single sign-on and provisioning](docs/sso.md)), credentials
  sealed twice, a hash-chained audit log you can search by period, person and section.
* **Each customer's own tools, as plugins**: Telegram and Slack that talk with the case, a ticket in Jira,
  ServiceNow or a TMF621 system kept up to date both ways, PagerDuty, any API or MCP server. A plugin is a
  YAML document you can change or write; it draws its own screen, does nothing until that customer's admin
  trusts it, and never sees another customer ([plugins](docs/plugins.md)).
* **Kubernetes by default**: a leader and a standby that takes over in seconds, PostgreSQL in three
  zones with continuous backups, two ways in (inside and outside the network it watches). One host
  instead: Docker Compose. No accepted trap is lost to a slow model, a restart or a failover.

> **Early software.** It has not run in production yet. Run it beside your current NMS first: it
> only needs a copy of the traps.

## Install

One command on a Linux host. It asks how NetCoreNOC should run, shows the plan, and only then changes
anything (ADR #547):

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/install.sh | sh
```

| Choice | For | What it sets up |
|---|---|---|
| **Docker Compose** | one server: a trial, a lab, a small network | the appliance, PostgreSQL 18 and its backups; HTTPS with a certificate made on the spot, your own, or a **Cloudflare Tunnel** (no port open) |
| **k3s** | one server the Kubernetes way: a branch office, a **VPS** | k3s, Envoy Gateway (**Gateway API**), cert-manager with **Let's Encrypt** (or through **Cloudflare** DNS), CloudNativePG, and a broker proxy for the traps |
| **Kubernetes** | production, 99.9 %: three nodes | the operators, the platform objects, the Secrets and the chart [`deploy/helm/netcorenoc`](deploy/helm/netcorenoc/README.md): a leader and a standby, PostgreSQL in three zones |
| **Broker proxy** | a site's traps, to an appliance elsewhere | the proxy alone, as a service or a container; the broker's page gives the command with everything filled in |

**Only the proxy**, on a host of the network whose traps it receives. It asks for your appliance's
address and the broker's token ([its guide](src/netcorenoc/proxy/README.md)):

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/src/netcorenoc/proxy/install_proxy.sh | sh
```

Any of them can use a managed PostgreSQL (**Supabase**, RDS, Cloud SQL, Neon) and back up to
S3-compatible storage (**AWS S3**, Cloudflare R2, Backblaze B2, MinIO). Read the script before
running it (`curl -fsSLO …/install.sh && less install.sh && sh install.sh`); `--dry-run` prints every
command and file without touching the host; every question has a flag, so it also runs unattended
(`… | sh -s -- --mode compose --yes`). It installs the latest release — **signed**, checked against
its `SHA256SUMS`, its images pulled by digest, nothing compiled on your server — or the exact commit a
branch points to: [`deploy/install`](deploy/install/README.md),
[verifying a release](docs/install.md#verifying-a-release).

**By hand** — the same, step by step: [`docs/install.md`](docs/install.md). Kubernetes:

```sh
helm install netcorenoc oci://ghcr.io/leonardosaaads/charts/netcorenoc --version 0.34.0 \
  -n noc -f your-values.yaml --wait --timeout 20m
```

Docker Compose, from a clone: `docker compose up -d --build` (a managed PostgreSQL, TLS, a port above 1023,
brokers on their own ports: a few commented lines in `docker-compose.yml`, each tagged with the
situation it is for). No cluster yet? [`deploy/helm/lab`](deploy/helm/lab/README.md) builds one on
a laptop (kind or k3d, three zones, every dependency) and runs the failover drills.

Then, either way:

1. Open the console (the address the installer printed; Kubernetes: the Gateway's hostname;
   Compose: `https://<host>:8080/`, or `http://` by hand without TLS), sign in as `admin` with the
   one-time password in the log (the installer printed the command), choose a new password and set
   up two-factor sign-in: scan the QR code with an authenticator app, keep the recovery codes, type
   the code.
2. Point the devices' **SNMP trap destination** at the trap address, UDP **162** (Kubernetes:
   `kubectl -n noc get svc netcorenoc-traps`; v1/v2c; SNMPv3 users go in **the broker → Traps**). For
   a remote network, a **broker proxy** resends what a failover would lose.
3. Watch **Situations**.

AI agents (optional): switch the top bar to **NOC**. Its Overview lists what is missing, each item a
link: connect a model under **Config → AI providers** (a local Ollama is found by itself), hire an agent, and in each customer's
**Access** store its devices' credentials and switch agents on; its **Communications** sends the customer
updates and reads the replies. No equipment yet? [`docs/simulate.md`](docs/simulate.md) sends real
traps from simulated devices.

Before a team relies on it: an allowlist, HTTPS, one account per person and backups of the database
and both key files ([`docs/operate.md`](docs/operate.md), section 10). A visibility scope narrows
what someone sees, but it is **not tenant isolation** ([`docs/security.md`](docs/security.md)).

## Documentation

| | |
|---|---|
| [`docs/install.md`](docs/install.md) | Every way to install it — Kubernetes (the default), Compose for one host, Docker, pip and systemd — and upgrades |
| [`docs/first-steps.md`](docs/first-steps.md) | After the installer's Done: signing in, trusting the certificate, how each connection is protected, the everyday commands — for someone new to Docker and Kubernetes |
| [`docs/operate.md`](docs/operate.md) | First sign-in, traps, situations, the NOC and its agents, backups, going to production |
| [`docs/runbook.md`](docs/runbook.md) | Keeping it up: failover, backups to a moment, restore drills, key rotation, Kubernetes |
| [`docs/console.md`](docs/console.md) | What each screen is for |
| [`docs/configure.md`](docs/configure.md) | Every setting and its default; the database |
| [`docs/security.md`](docs/security.md) | Accounts, roles, the credential vault, agents, TLS, the audit log |
| [`docs/troubleshoot.md`](docs/troubleshoot.md) | Symptoms and fixes |
| [`docs/README.md`](docs/README.md) | Everything else, including how it works inside |

## Development

```sh
python3.14 -m venv .venv && make install   # the exact versions CI runs, from uv.lock
make qa         # lint, type check, tests and the evaluation gate (needs PostgreSQL: `make pg-test-up`)
make dom        # the console's tests (Node 22+)
```

[`CONTRIBUTING.md`](CONTRIBUTING.md) has the rules a change must follow.

## Licence

Apache-2.0, see [LICENSE](LICENSE). Report vulnerabilities privately, as described in
[`SECURITY.md`](SECURITY.md).
