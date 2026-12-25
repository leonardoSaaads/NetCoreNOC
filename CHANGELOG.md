# Changelog

Notable changes per release, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html) — pre-1.0, so a
minor bump may break.

**Every release before v0.15.0 also has a long-form entry at commit `3ecf237`**, where this file was
1 897 lines. What was worth keeping is here; the rest was a build report per release, and
[`docs/record.md`](docs/record.md) has the command to read it. `#N` is a decision in
[`docs/adr/DECISIONS.md`](docs/adr/DECISIONS.md); `FN` is a finding.

What to do to upgrade is in [`MIGRATION.md`](MIGRATION.md).

## [Unreleased] — "no trap lost, every trap timed"

Every trap is kept until it is classified, and each one is timed against a KPI an administrator
sets — a target and a limit from its own arrival — through a storm. The store moves from SQLite to
**PostgreSQL** (#452), so the console's reads no longer queue behind the engine's batch, and a copy
of that database gives away no secret, no password and no way to rewrite history (#453): personal
data and secrets are sealed with a key the database never sees, the appliance's database role owns
nothing, and administrators reset passwords without ever reading one. Phase 2 begins: the console
gains a **NOC** plane beside the Broker, and the NOC a credential vault for people and AI agents
(#454-#458), a case for every situation it works, with a queue, a feed and its clocks
(#459-#461), and the first automated response: read-only acts on a device for an agent's lease,
and playbooks that check a new case before the NOC is called (#462, #463) — then the NOC's own
**AI agents**: an organization of them, an **MCP server** they work through, routing and escalation
through the tiers, and the NOC plane redrawn after Paperclip and Salesforce (#464-#469) — and the
NOC at a glance, AI providers' keys for agents on any OpenAI-compatible API, what agents cost, and
**each customer's book** for the agents to read (#470-#473), and what an operators' review round
on a lab like the owner's found (#474-#476), the owner's adjustments (#477), agents that work a
case with nothing typed (#478), the console's identity after Paperclip (#479), the case opened
on request (#480), each customer's credentials and email (#481), **two-factor sign-in for every
person** (#482), a first-run Overview in pictures (#483), Learning (#484), the Judge in tabs
(#485), the audit log by filters (#486), a local Ollama that works (#487), routines (#492) and
**brokers** — one appliance, many networks, each correlating, mapping and learning on its own, its
traps arriving on its own port, through a remote proxy or by range (#494-#498), a person limited to
customers (#499), email written and answered on the case's feed (#500) and routines that keep
their versions, on each customer's page (#501). The schema is PostgreSQL's baseline, **migration
0031**, which includes SQLite's 0030, **0032** to **0049** (schema 49). See
[`MIGRATION.md`](MIGRATION.md): the SQLite file is **imported once**, before the first start, with
the importer at commit `e55975d` (#541 removed it); the appliance is three processes and a spool on
disk, and a container needs two CPUs. One grouping
decision changes: a forwarder's `snmpTrapAddress.0` is no longer an alarm's instance (#546), so two
raises the device's address merged are two alarms; `make eval` was re-cut for it
([`eval/baselines/REBASELINE-LOG.md`](eval/baselines/REBASELINE-LOG.md)).

⚠ **Breaking:** `NETCORENOC_DB` is removed, and Python 3.14 and PostgreSQL 17 are the floors
(#541). Backups are `pg_dump` archives — and **the secret key file** (`secret.key` in the
data directory), without which sealed values and every password are unreadable (#453) — and **the
secrets key file** (`secrets.key`; the image keeps it on a volume of its own), without which every
stored device credential is unreadable (#455).

### Fixed — a restart loses no trap (#563)

Stopping the appliance under load lost the traps the worker had in hand: 41 of 3,000 at 120 a second
on k3s. They are now classified before it exits, and so is a write already on its way to the database.
With one replica the web is back in 11 s instead of 23, another pod's backlog is drained without a
pause between batches, and a proxy tries again within 10 s, is told 503 at once while the appliance
stops, and never answers itself with HTTP 429.

### Changed — the README shows the product working, for five minutes (#565)

One film in the page itself (`docs/media/film.webp`): a fibre cut that becomes one situation, the
installation and a leader killed with no trap lost, a Broker for each network and the person who
approves its work, an AI agent that finds why a fibre loses light. It replaces a five-second GIF and
a video GitHub does not play. `docs/findings.md` holds only what is open, ten findings, and the
plan for Kubernetes left `docs/plans/`, since it is built.

### Fixed — a routine's note on a case names the command it ran

A routine whose command takes an input (`display transceiver interface {port} verbose`) left that
template on the case's feed. The feed is the evidence of what was asked of a device: it now says the
command as it was sent.

### Changed — a screen asks only what it cannot guess (#564)

Every screen was driven in a real browser, from the trap to the resolved case. Forms show their
defaults as closed lines and ask for the rest: an agent is hired with a name, a broker is added on
one screen. Empty screens are one sentence and the next button. The situations' counts sit on their
tabs, the catalogue opens on the vendors seen, Learning puts what waits for you first, and a run
says how many of its tools were refused. Fixed: a second scroll bar on long screens, a customer's
handle broken at each accent, and `#/people` with no id.

### Security — one set of versions, tested and shipped (#560)

`pyasn1`, which decodes every trap, is declared at 0.6.5: seven denials of service were published
against older releases in 2026. `uv.lock` names every package with its hash; the image, CI and
`make install` use it, so what the suite tested is what ships. GitHub Actions, the Python base image
(3.14.11) and every floor are current, and Dependabot follows the lock: grouped, a week after a
release, security updates at once.

### Changed — a proxy is one command, with its token in it (#562)

A broker's page gives one line to paste — Linux, Docker or Windows — with the appliance's address and
the real token already in it, and draws the path of a trap turning green as each step works. The
Docker recipe it replaces printed `'ncp_…'` for the token, and the container restarted for ever.
**Only the proxy** has a script of its own, `src/netcorenoc/proxy/install_proxy.sh`, which asks for
what is missing and uses systemd or Docker, whichever the host has (NixOS included). A new token
needs no restart (`netcorenoc-proxy token`); a missing or wrong one no longer stops the proxy, which
keeps its traps and says what to do. An appliance that signed its own certificate is pinned by its
public key, with nothing to copy by hand. **To upgrade a proxy**, run the page's command again; the
container now binds UDP 162 itself, so remove any redirect from 162 to 1162.

### Changed — signing in is one card that never scrolls (#561)

The first sign-in is three short stages in one card — scan, recovery codes, code — instead of a
panel taller than a laptop's window. The forced password change no longer asks again for the
username and password just typed. A wrong code says so, with the tries left, instead of "Your session
has ended".

### Changed — every layer in folders by subject, every screen in a folder of its own (#559)

Moves only. `store/` (nine domains), `crosscutting/` (seven) and `ingest/` (three) follow what
#536 did for `api/`; in the console, `ui/app/` is `core`, `shell`, `signin`, `widgets`, `charts` and
one folder per screen under `views/<plane>/`. `migrations/` stays flat, with an index and a guard
against a step that changes, repeats a number or leaves a gap. The console's 4 800-line test is one
module per screen, and `make pins` rewrites every byte pin. Availability names a database on the
same host "postgres" rather than by its loopback address.

### Changed — on Kubernetes the site search runs as a Job, in a pod of its own (#558)

On three k3s servers, under 20 traps a second through a broker proxy, the same search (24 000
labelled rows, 6 minutes of budget) ran twice:

| Where the fit ran | The leader's CPU | Oldest trap waiting | Traps over the KPI target | Trials in the budget |
|---|---|---|---|---|
| the leader's pod (before) | 500m of 500m | 104 s | 5 782 | 24 |
| a Job's pod (now) | ~300m | 3.4 s | 0 | 56 |

- The leader creates one `batch/v1` Job per run from a template the chart renders (a ConfigMap,
  `NETCORENOC_SEARCH_JOB`), named after the run so a new leader finds it, with a deadline of the
  budget plus 15 minutes. The Job runs `python -m netcorenoc search run <id>` — the same runner, to
  the run's end — on a node the leader is not on, then one the database's primary is not on. The
  model is still never activated by the search.
- The leader's calls to the Kubernetes API run in a task of their own, never under the ingest lock.
- **The league's judge recomputes only when its inputs changed** — labels, members, champion, pin,
  the latency budget's verdicts. On 24 000 labels it took 21 s of the leader's CPU every five
  minutes, and traps waited up to 30 s each time, with or without a search; and the shadow fit no
  longer runs on the same tick.
- The pod has its own account (no token, no Role), the appliance's image and runtime role, and a
  NetworkPolicy; the appliance's Role gains `create`, `get` and `delete` on Jobs, and a
  ValidatingAdmissionPolicy refuses any other Job from its account (another image, command, account,
  Secret, a host namespace, privilege — ten such Jobs tried in the lab, ten refused).
- A `SIGTERM` (a drain, a deleted Job) ends the run as *failed*, saying so, and keeps no model fitted
  in a hurry. `search.job.enabled: false`, Compose and an unreadable template keep the child process.

### Added — three k3s servers from one command each (#557)

- `--mode k3s` makes the first server of an etcd cluster; `sudo netcorenoc nodes add` prints the one
  command (and the token, marked secret) for each other server, then spreads the release over three.
  A joining server is asked for the token and nothing else; firewalld (RHEL) and ufw (Ubuntu) are
  opened for the cluster; the image is shared by k3s's embedded mirror from the server that built it
  (`netcorenoc.invalid/…`, a name that never resolves).
- Lab: Debian 13, Ubuntu 24.04 and RHEL 10 on one internal network. Joins took 28–30 s; the leader's
  server lost for 3 minutes under traps: 3 600 of 3 600 stored, the standby leading in 5 s; the
  first server (leader, primary and the cluster's DNS) lost for 4 minutes with a second server's
  k3s restarted meanwhile: 4 200 of 4 200 stored, the console back in about 110 s.
- Fixed on the way: the cluster's DNS runs on up to three servers (one went down with its server);
  a broker proxy's backlog after an outage is sent in batches the server takes (one oversize batch
  was set aside whole); every server gets the image before the release asks for it; a server whose
  k3s started while the others were down kept a dead registry mirror — `netcorenoc-mirror-check`, a
  timer on every server, restarts k3s when the mirror's port stays closed (pods keep running).

### Changed — Settings → Availability draws where it runs, and each check carries its fix (#556)

- A picture first: on Kubernetes the cluster, its nodes, the release's pods and their containers;
  on Compose the containers and what streams between them; what feeds it on the left. A click shows
  a box's details (what were the *Database failover*, *Outside monitors* and *Brokers* cards).
- One button per check that is not OK: *Back up now*, *Rehearse a restore*, the screen where it is
  set, or the server command to copy (`sudo netcorenoc restore-drill`, `restart backup`,
  `reconfigure --backup s3`).

### Fixed — two Kubernetes nodes install at the first try and ride out the worker's loss in about 80 s (#555)

A kubeadm cluster of two servers (Ubuntu Server 24.04 and Debian 13), a server powered off under
10 traps a second:

- **The installer shapes the release to the cluster** it finds: one appliance pod and one database
  instance per node that takes workloads, up to the chart's two and three; with two, the database
  keeps writing while its replica is away (`dataDurability: preferred`). Pods are sized by what the
  smallest node can still allocate. Before, two nodes left a database instance and an appliance
  pod Pending, and the install failed after 20 minutes.
- **CloudNativePG's operator and Envoy Gateway's controller run on two nodes**: with one pod each,
  lost with its node, the database's failover waited 300 s for Kubernetes to evict it — 431 s
  without traps. Now 84 s (813 of 4 800 traps lost, none when the node came back).
- **A standby takes over at once from a leader gone with its node** (its pod no longer Ready),
  instead of leaving the lock to it for 30 s after the database's failover.
- **A node excluded from load balancers is named**: kubeadm's control plane carries
  `node.kubernetes.io/exclude-from-external-load-balancers`, and with the leader there no trap
  arrived. The installer gives the command and offers to run it.
- Two more probable causes (Debian's containerd and the CNI plugins' directory; an operator's
  webhook the API server cannot reach), operators waited for until Available (`rollout status`
  gave up at once on a rerun), and their pods' warnings printed when they are not.
- The control plane's node is the one two nodes cannot lose: [install, two nodes](docs/install.md#two-nodes).

### Added — an installer that shows its steps, names a failure's probable cause, teaches what comes next and sizes the host (#554)

- **Two ways to watch it**: one line a step with a spinner and its time, as `docker compose up`
  shows its work, every command's output in `/var/log/netcorenoc/install-*.log`; or `--debug`
  (`NETCORENOC_DEBUG=1`), everything as it happens. A failure prints its **probable cause** and what
  to do, the step's last lines and the log; with no known cause, it says to run again with `--debug`.
- **After Done**: the first steps (console, sign-in, the certificate to trust, traps, the key files)
  and one command for every day — `sudo netcorenoc status | logs | password | ca | keys | doctor |
  restart` — that prints the `docker` or `kubectl` command it runs.
  [`docs/first-steps.md`](docs/first-steps.md) explains each line for someone new to containers,
  and how every connection is protected.
- **Sized for two years**: `--devices N` picks a step of [the sizing table](docs/install.md#sizing);
  the host's CPUs, memory, disk, the disk's speed and its clock are checked against it, and a
  shortfall is a warning. Compose's limits and the database volumes on Kubernetes follow the step.
  The trap socket's kernel buffer is raised to 32 MiB; containers' logs rotate.
- **Settings at install time**: `--env NAME=VALUE` (or the advanced step) for fourteen settings of
  [`configure.md`](docs/configure.md), checked first, never a secret, kept for the next run.
- The chart's notes say one replica has no standby, describe traps through broker proxies when
  their Service is ClusterIP, and give `--tail=-1` for the first-run password.

### Fixed — what tests on Ubuntu 24.04 and Debian 13 servers found in the installer (#554)

- Docker Hub's "429 Too Many Requests" is named (sign in, wait, or a registry mirror).
- A failure was reported twice; a build that failed was called "the containers did not come up".
- Debian 13 was told to install `docker-compose-v2`, Ubuntu's name: Debian's is `docker-compose`
  (Debian 12: Docker's own packages).
- A certificate that could not be used was kept, and the appliance stopped at its next start after
  an install that said Done: the installer checks it (PEM, its key, 30 days left), makes a new one
  on the LAN and recreates the appliance's container; your own files are refused before anything.

### Fixed — a k3s install on one small node comes up at the first try, and a rerun picks up a failed one (#553)

- CloudNativePG refused the database of a one-node install (one instance cannot wait for a
  synchronous replica): the chart writes none with one instance and refuses a `number` not less
  than `instances`.
- On k3s the installer reads what the node allocates and, under 4 CPUs or 7.5 GiB, sizes the
  appliance (500m, 768 MiB) and the database (500m, 1 GiB); one Envoy proxy, sized
  (`gateway.envoy.proxyResources`). k3s asks for 2 CPUs and 4 GB.
- The key files the installer made for Kubernetes and k3s were no base64 the appliance takes
  ("key 1 is not a base64 secret key"): they are now, and a rerun replaces such a Secret.
- A rerun after a failed first install no longer stops at `pre-upgrade hooks failed … migrate`: a
  release that never ran and has no database is removed first; one left mid-operation is rolled
  back to its last good revision. The installer waits for the node to register before it waits for
  it to be Ready.
- When it stops, the installer names the file and line of the step, the command and its exit
  status — not "stopped at line 13 (exit 0)" — and a chart that does not come up shows its pods,
  its database, this attempt's warnings and the migrations' last lines.
- The host check says when Docker has no buildx plugin (Ubuntu's `docker.io`: `apt install
  docker-buildx`); the image's build no longer warns about debconf's front ends.

### Fixed — a customer's reply reaches its case, read or not, through either mailbox (#549)

- A reply someone opened in the mailbox before the next pass was never read: mailboxes are now read
  by UID after the last message examined (UIDVALIDITY kept with it, migration `0061`), INBOX
  opened read-only, no flag set.
- **Settings → Email reads replies too**: name the same account's IMAP server (the wizard's
  Replies box; Gmail's is filled in) and a reply to an update the appliance's server sent lands on
  its case. Only messages that name a case are read whole, only from an address a customer of
  that case registered; the rest of the mailbox is never fetched or recorded. The card says when
  the inbox was last read and what went wrong; a customer without a mailbox says where its replies
  go. Outlook's quoted block (the rule of underscores) is cut from the reply.

### Fixed — a local Ollama: why it does not answer, and a bridge a firewall can name (#550)

- **Connect Ollama** says why nothing answered — the host *dropped* the connection (a firewall that
  lets only `docker0` through, as for an app on the default bridge) or *refused* it (Ollama on
  127.0.0.1) — with the line to change on NixOS, ufw, firewalld or systemd.
- The Compose network's bridge is named **`netcorenoc0`**; the chart's **`ollama.address`** makes a
  Service `ollama` that leads pods to an Ollama outside the cluster (and lets them out to it).

### Added — the admin's own recovery email at the first sign-in (#551)

- The forced first password change asks for your own recovery email when the account has none —
  required of an admin, optional for others. It is never the appliance's sender (Settings → Email).
  An admin without one sees it in the bell.

### Changed — the installer checks the host first and becomes root once (#552)

- Right after the mode is chosen, Compose, k3s and the proxy start again as root through **sudo,
  doas or run0** — before another question; `sudo curl … | sh` is explained (the form is
  `curl … | sudo sh`). The host is checked for what the mode needs, each lack said with the command
  for this distribution — Debian, Ubuntu, Fedora, RHEL and its rebuilds, openSUSE, Alpine, Arch —
  or, on NixOS, the configuration to add. Ports, cgroup v2, the service manager (k3s takes OpenRC),
  firewalld and ufw, SELinux labels and a local Ollama are checked; **`--check`** runs the checks
  alone. The proxy's address is validated (`http://` only for this host) and tried before
  installing, asking for the CA when its certificate is private.
- A shellcheck wheel committed in `deploy/install` by mistake is removed.

### Changed — deleting a person takes a step-up (#548)

- *Delete this account* asks for your username, password and authenticator code, as removing a
  broker does. The API route is now `POST /api/users/{uid}/delete` with the step-up in its body;
  `DELETE /api/users/{uid}` is gone, and a service token can no longer delete an account.

### Added — one command to install; port 80 a redirect; k3s (#547)

- **`install.sh`**: `curl -fsSL …/install.sh | sh` asks how NetCoreNOC should run — Docker Compose,
  **k3s** on one server or a VPS, a Kubernetes cluster, or a broker proxy — with a managed
  PostgreSQL (Supabase and others) or its own, backups to S3-compatible storage, and HTTPS by a
  certificate made on the spot, Let's Encrypt, Cloudflare DNS or a Cloudflare Tunnel. It prints the
  plan before changing anything; `--dry-run` changes nothing; every question has a flag for
  unattended runs; secrets come from the terminal or files, never flags. A release is checked
  against its `SHA256SUMS`, which releases now publish. Modules: [`deploy/install`](deploy/install/README.md).
- **Port 80 answers a redirect to HTTPS** on the chart's Gateway (`gateway.<way>.httpRedirect`, on
  for the internal way in), which Let's Encrypt's HTTP-01 also needs. NetCoreNOC uses no nginx: the
  `connect() failed … upstream` lines seen on k3d were k3d's own load balancer.
- **The k3d lab** (`deploy/helm/lab/k3d.yaml`): three k3s servers; all three killed for 61 s, 4 500
  traps through the broker proxy, 4 500 counted.

### Fixed — where a trap came from (#546)

- **Trap forwarders**: a relay you run, listed on the Default broker's SNMP screen, has its traps
  read as the device in `snmpTrapAddress.0`; from any other source that varbind is ignored. It is
  no longer taken as the alarm's instance, so a relay's alarms stay apart.
- **Settings → Availability → Trap sources** warns when traps arrive from the platform's own
  addresses (k3s's ServiceLB, a container's gateway), naming the fix.
- **A state named in words clears at once**: `ACTIVE` then `RESOLVED` (and *raised/cleared*,
  *problem/ok*, …) on the same varbind clears on the first cycle; the owner's DWDM test left 17
  alarms active before.
- **Broker QA**: conflicts name the broker that holds the name, port or range; the new-broker
  wizard says what is missing; validation messages lose `Value error,`; the API reference marks
  lead-only routes; the Compose healthcheck follows TLS (a TLS install was never healthy); a client
  leaving the live-events stream no longer returns a database connection mid-transaction.

### Changed — Kubernetes the default; the signal flow kept whole through failures (#543)

- **Kubernetes is the default installation** ([`docs/install.md`](docs/install.md)); Compose
  stays the single-host path. Production on three nodes is documented: etcd with mutual TLS,
  Secrets encrypted through KMS v2, a hardware watchdog, and the `out-of-service` taint for a node
  gone for good ([runbook](docs/runbook.md#a-node-that-is-gone-for-good)).
- **An agent's run survives its appliance**: a run cut by the leader stopping is resumed on its
  case by the next leader, a run the database's failover cut is recorded and resumed, and a
  stopping appliance stops its runs before closing the store.
- **The database away answers 503** with `Retry-After`, not a 500 and a traceback.
- **A BGP session is its peer, an OSPF adjacency its neighbour**: three sessions down are three
  alarms (they were one, cleared by the first recovery), and `bgpEstablished` clears
  `bgpBackwardTransition`.
- **The chart**: `extraVolumes` and `extraVolumeMounts` (an egress proxy's CA); the release
  workflow packages it; installing from a registry by digest is documented; a CI job installs it
  into kind with Calico and deletes the leader's pod.

### Added — key rotation for `secret.key` and `secrets.key` (#544)

- A key file holds the key in use and up to three previous ones, one a line; `python -m netcorenoc
  admin rekey` re-seals what a previous key sealed and checkpoints the audit log; `--status`
  counts what still needs it ([runbook §7](docs/runbook.md)). Passwords name their key
  (`scrypt-p2`) and move to the new one at their owner's next sign-in.

### Changed — the retention sweep in batches (#545)

- At most 1 000 rows a statement, each batch its own transaction under a 5 s statement timeout, 5 s
  of sweep a minute: a backlog no longer holds the store's lock, and the ingest path never waits
  behind it.

### Added — Kubernetes: a leader and a standby, a Helm chart, 99.9 % (#542)

- **A standby that waits for the lock** (`NETCORENOC_STANDBY=1`, migrations `0059` and `0060`):
  it answers `/healthz` and hands its own spool over through the database; the leader beats a
  heartbeat and steps down when it lost the lock or could not reach the database for
  `NETCORENOC_WATCHDOG_S`, and the database ends the session of a leader silent that long, so a
  frozen node gives the lock up. A label (`netcorenoc-role`) says who leads; the Services follow it,
  and the old leader keeps receiving until they do.
- **Traps in the order they happened**: a raise older than the alarm's last trap only counts, a
  clear older than its last raise closes nothing, and a clear that arrives before its raise closes
  it when the raise comes.
- **Settings → System → Availability** shows the instances and the database cluster (replicas,
  quorum, the plugin's backups), hands over on purpose and resizes the pods in place, each behind a
  step-up.
- **The chart** (`deploy/helm/netcorenoc`, Helm 4, Kubernetes 1.35+): a StatefulSet of two pods,
  CloudNativePG with three instances and a synchronous replica, backups through the Barman Cloud
  plugin to S3, GCS, Azure or an S3-compatible store of your own (`database.cnpg.restore` builds a
  new cluster from them), secrets from External Secrets or Secrets you make — never generated —,
  a UDP load balancer that keeps the device's address, two Gateway API ways in (internal and
  external, cert-manager, Envoy Gateway's policies), NetworkPolicies, a PodDisruptionBudget and the
  Prometheus Operator's objects. Its lab (`deploy/helm/lab`): kind in three zones, where the
  failovers were measured ([runbook](docs/runbook.md#8-kubernetes)).
- **Fixed**, found by those drills: the varbind profiler stalled a new leader's event loop 2.2 s
  in every 7.9 after a takeover (an index per element, a capped reload); a standby's hand-over was
  refused; a frozen node kept the instance lock until it came back.

### Changed — pruned before Kubernetes: Python 3.14, PostgreSQL 17+, one Compose file (#541)

- **Python 3.14 only**; the proxy stays 3.10+ on a customer's host, now guarded (a formatter had
  broken it). **PostgreSQL 17 or newer**, 18 tested.
- **One `docker-compose.yml`**: Supabase or another managed database, TLS, brokers' ports and a
  low trap port are lines to uncomment, each tagged. The Supabase, test and HA overlays, Patroni's
  `deploy/ha/` and the lab's compose file are gone; failover is Kubernetes with CloudNativePG
  ([`docs/install.md`](docs/install.md)) or a managed service.
- **Removed**: the SQLite importer and `db import-sqlite` (use commit `e55975d`), the guards for
  `NETCORENOC_DB`, `OPTICORR_*` and `NETCORENOC_API_TOKEN`, the `snmpv3` extra, `flake.nix`, and
  documents of plans already built.
- **Settings → System** lists every variable with its origin (default, environment, saved here)
  and the container's real CPU, memory and process limits.

### Added — availability: watched from outside, backed up to a moment, a database pair the appliance follows (#540)

- **Settings → System → Availability** (#540): disk, spool, the newest good backup, the last restore
  drill, point-in-time recovery, the database's failover set-up, an outside monitor's last call and
  each broker's silence, each `ok`, `warn` (also a banner line), `off` or `unknown`, refreshed once a
  minute. The thresholds are an admin's, bounded and audited; `0` turns a check off. Each broker's
  **Availability** shows its own, with a silence alert of its own (off by default).
- **Watched from outside**: the appliance records each call to `/healthz`, `/readyz` and
  `/api/metrics` from another address and warns when they stop. `/api/metrics` is Prometheus text
  for a viewer token; `deploy/monitoring/` is a Prometheus with Blackbox on `/readyz` and multi-window
  burn-rate alerts on a 99 % SLO, backups, drills, the spool, the standby and the Patroni cluster.
  `/readyz` answers 503 while the appliance is connected to a standby.
- **Backups to a moment** (migration `0058`): a `backup` service in Compose streams WAL through a slot
  (`pg_receivewal --synchronous`), takes a full base backup weekly and an incremental one nightly
  (PostgreSQL 17+), each verified, and a `pg_dump` nightly; `netcorenoc-restore` recovers to a
  moment. Every run is recorded (`backup_run`, append-only) — also pgBackRest's, WAL-G's or Barman's
  through `availability record` — and `availability check-key` proves a key file kept apart is this
  database's without reading its value. [`docs/runbook.md`](docs/runbook.md) is new: watch, back up,
  restore, drill, fail over, rotate.
- **The appliance follows the primary** (`store/failover.py`): a URL of several hosts with
  `target_session_attrs=read-write`, a timeout per host (`NETCORENOC_DB_CONNECT_TIMEOUT_S`), and
  `TCP_USER_TIMEOUT` with keepalives (`NETCORENOC_DB_TCP_USER_TIMEOUT_S`), so a silent server is
  given up in 30 s. After a switch the spool replays what the old primary acknowledged but never
  shipped; a writer frozen on a primary that answers nothing is cut once another host answers
  read-write. A lost database is a transient error to the supervisor: one log line, a wait capped
  at 4 s, nothing set aside.
- **The pair** (`docker-compose.ha.yml`, `deploy/ha/`, optional): Patroni 4.1.5 over three etcd
  members, a synchronous standby, `pg_rewind`, HAProxy on Patroni's `/primary`; non-root, read-only
  containers, hash-pinned packages, generated passwords. In the lab a leader killed or frozen under
  1 200 traps lost none, and classification resumed in 28 s to 36 s.
- **Fixed** — the console's values read as text again (`Primary· PostgreSQL`, and four older ones
  such as `policy.What`); a template guard catches a value glued to the word after it.

### Changed — a routine is checked from a draft the server keeps, not sent whole each time (#539)

- **`noc_check_playbook` keeps what it checked as your draft** (#539) and answers its
  `draft_id`; the next check sends only what changes — a JSON merge patch (RFC 7396) — and
  `noc_create_playbook` / `noc_update_playbook` take `draft_id` instead of the tree. A change to a
  routine starts from it (`playbook_id` and a `patch`); an update from a draft refuses (409) a
  routine that changed since. A draft is its author's alone, kept a day, at most 20 an author.
  The check is no longer marked read-only: it writes the caller's own scratch.

### Changed — the console's JavaScript and CSS travel gzipped and its modules are preloaded (#538)

- **gzip for the console's modules and stylesheets, and nothing else** (#538): a browser that
  accepts it gets each JavaScript and CSS file gzipped — compressed once per process and kept in
  memory, one `ETag` per representation, `Vary: Accept-Encoding` — and a cold load carries 870 KiB
  instead of 2 040. `index.html`, images, the font and **every API answer** go as they are: no
  compression middleware, so a JSON answer never gives BREACH a size to read.
- **`modulepreload` for the whole module graph** (#538): `index.html` names the 175 modules
  `app.js` imports, so a browser asks for them all at once instead of seven levels in turn — a
  cold load behind an HTTP/2 proxy went from ~805 ms to ~575 ms over a 40 ms link. A test holds
  the list to the graph, in order.

### Changed — an agent's run spends its tokens on the case, not on its prompt (#537)

- **Each turn sends a third less** (#537): measured by Gemini itself, what an appliance-run agent
  is sent before the conversation went from 10 593 tokens to 7 033 — leaner tool schemas (no
  derived titles or null defaults), each tool described by its docstring's first paragraph, and
  the tools most runs never use (writing routines, the organization, the NOC at large, maintenance
  windows) loaded by the agent with `noc_load_tools` when it needs them.
- **Fewer turns**: who the agent is now opens its prompt, so it no longer spends a turn on
  `noc_me`, and the NOC's rules ask for the case, its alarms and its feed in one turn.
- **Old tool answers are cleared** (observation masking): the newest five stay whole; older ones
  are replaced together by a line naming the tool once they reach 12 000 characters, so the
  provider's cache misses once rather than every turn.
- **A budget per run** (`max_run_tokens`, default 300 000): told to finish at 80 %, stopped at the
  limit and not resumed — after Paperclip's hard stops.
- **What a provider's prompt cache served is recorded per run** (`cached_tokens`, migration
  `0056`) for Anthropic, OpenAI, Gemini and xAI, shown on the run, and priced at the cached rate
  an OpenAI-compatible agent's admin may now set — never under the input rate when none is set.
- The prompt is the same from run to run until the agent changes, so a provider's implicit cache
  can serve it: in the lab, 50 % to 68 % of each run's input came from Gemini's cache, a short
  request took 55 530 tokens and 5 tools against 64 018 and 7, and a routine written, checked,
  stored and run took 119 055 against 170 320 on the last try — earlier tries took more, since
  how often the model checks its routine varies from run to run.
- **Fixed: a resumed run is told the mention it was woken for** (#537), while its agent has not
  answered it: a mention's run cut short by a busy provider was resumed without the post, and did
  the case's routine work instead.

### Changed — `api/` in its domains (#536)

- **`src/netcorenoc/api/` is split into eleven domain packages** (#536) — `access`, `agents`,
  `brokers`, `cases`, `customers`, `learning`, `network`, `noc`, `settings`, `situations`, `web` —
  beside `core/` (perimeter, context, the route declaration) and `models/` (the request bodies),
  which import no domain; `api/routes/` is gone. `tests/api/` mirrors the domains. No route, path,
  schema or behaviour changes: the routes register in the same order, and a module's dotted name
  is `netcorenoc.api.<domain>.<module>`.

### Changed — the API's schema asks for an identity; the catalog describes itself (#535)

- **The OpenAPI schema is at `/api/openapi.json`, for any signed-in person or token** (#535): it
  is no longer served to an unknown caller. `/openapi.json` redirects there (308), so a script that
  sends its token keeps its URL; the API reference's link opens it with the session; and
  `python -m netcorenoc openapi [--output FILE]` writes it with no appliance and no token.
- **No `server` header** on any answer (#535).
- **Every table and function carries a one-line `COMMENT ON`** (#535, migration `0055`), shown by
  `\d+` and database tools; a test refuses a new one without it.

### Fixed — a review round: CI's time, a Gemini agent's routine, an agent's Markdown (#534)

- **CI runs the suite once, on every CPU** (#534, F174): `make test` runs pytest-xdist and is the
  coverage report too — the second full run that printed the number is gone, and so is the second
  eval replay. A failing DOM test can no longer pass the console job (`pipefail`), and a pull
  request's commits run once, its newer commit cancelling the older run.
- **A Gemini agent writes routines** (#534, F172): an OpenAI-compatible model is asked for a
  routine's document as JSON text, which it writes whole, and the appliance reads it back; an empty
  answer says the provider's finish reason.
- **A name with underscores stays a name** in an agent's post (#534, F173).
- **A test that drives the engine waits for its last batch to commit** (#534, F175) instead of
  50 ms, which a loaded machine — the suite's first parallel run — did not give it.
- **The storm check counts its own socket's kernel drops** (#534, F176), from `/proc/net/udp`,
  not the host's `RcvbufErrors`, which another worker's socket had added to.

### Added — routines as tools, in a tree; agents woken at their tier; a person's profile (#533)

- **A routine is also a tool** (#533): it declares the **inputs** it takes (`host`, `text`,
  `number`) and runs with them alone, with no case — from its page (*Run now*) or by an agent
  (`noc_run_playbook` with `inputs`). Its **contract** — what it takes and every result it may
  answer, each with its summary — is on its page and in the API, as an MCP tool's schema is.
  Without a `match` it never runs on its own.
- **Ping and an mtr-style trace need no credential** (#533): the appliance probes itself, through
  the kernel's unprivileged ICMP socket (no capability, no binary), and reports loss and latency
  per hop and where the path degrades. A trace into a firewall that drops ICMP gives up after five
  silent hops.
- **Two devices in one routine, and routines that call routines** (#533): each step may name its
  `host`, so both ends of a circuit are read and compared; a step may `save` a value it read and
  test it (`is`, `is_one_of`, `number_above`, …); a `routine` step calls another routine — at most
  three deep, never one already on the way — and a `report` end answers a result code and a summary.
- **Agents write routines from a guide and check them first** (#533): `noc_routine_guide` gives the
  rules and four worked examples (among them a Zayo circuit on a Ciena XCVR), and
  `noc_check_playbook` validates a draft as a write would, storing nothing, and **warns** of what
  is valid but almost surely not meant — a test on an SSH step's `detail`, its status line, for
  what the device answered — and a write's answer carries the same warnings. The console's form
  has *Check* and *Edit as JSON*.
- **Replacing a routine keeps its customer and tier unless they are given** (#533, F170): a write
  of the tree alone made one customer's routine every customer's, and would have lowered a Tier 2
  routine to Tier 1. `"customer_id": null`, said, still makes it every customer's.
- **Ciena Waveserver's object-first commands are read-only commands** (#533): `xcvrs show xcvr 32`
  is accepted, for a fixed list of objects; a write word anywhere is still refused.
- **A critical case is worked by Tier 1 when nobody works above it** (#533): it stayed in the
  queue, or went to the people at once if it turned critical. Tier 2 still leads it when there is
  one for the case's customer. **A provider that cannot be reached** (refused, reset, timed out)
  no longer ends an agent's run for good: the run resumes, as after a busy provider. **An agent
  that answers nothing** is asked once to go on; a second empty answer fails the run — it was
  recorded as a success with nothing done. **An agent named in a post is told what the post
  asks**, quoted as its task: one told only to read the feed worked the case instead (F171).
- **A person's profile, and a Brief Summary** (#533): a photo or name in a case's feed, its holder,
  the NOC overview or a situation's history opens that person's profile, read-only (`#/people/<id>`);
  *Your account* → Profile takes a Brief Summary of up to 600 characters. Your photo now shows on
  your posts in a case's feed. Migrations **0053** and **0054**.

### Changed — PostgreSQL 18, Python 3.14, no critical finding in either image (#532)

⚠ **With Compose, PostgreSQL moves from 17 to 18: dump before you pull, restore after**
([`MIGRATION.md`](MIGRATION.md#unreleased--postgresql-18-and-python-314-532)). Skipped, the
database refuses to start and says why; it never starts empty over your data.

- **The database image had a critical finding rated 10.0** (#532): `gosu`, in every official
  PostgreSQL image. The database is now built from the official 18.7 image, patched and without it,
  and starts as its own user with no added capability. 0 critical findings, from 6.
- **The appliance runs Python 3.14 on Debian 13** (#532): 0 critical findings, from 9; the image
  carries no `pip`. Python 3.12 or newer is still enough outside Docker.
- **Dependabot proposes patches only for the PostgreSQL and Python images** (#533): it read the lab
  and the test database, never the product's own images (their base is an ARG), so its jumps to
  PostgreSQL 19.0 and Python 3.15.2 would have split them from what ships. A new major or minor is
  taken for the whole appliance at once. `action-gh-release` is 3.0.5.
- **Dependencies' minimums are the versions this release is tested with** (#532), and CI fails a
  build whose images hold a critical finding that has a fix.

### Fixed — found by a QA pass in the shipped shape (#531)

- **A refused form says why** (#531): a validation failure showed an empty red line on 36 screens;
  it is worded now (*password: String should have at least 1 character*).
- **Waking an agent on a case checks whose case it is** (#531): someone limited to some customers
  could wake an agent on another customer's case. It is answered as a case that does not exist, and
  an agent is never woken on a customer it does not serve.
- **Learning opens for someone limited to one broker** (#531), and *Assign a case* lists every open
  case, pending ones included.
- **An agent's webhook is never a link-local address** (#531) — `169.254.169.254` is a cloud's
  metadata service.
- **A broker says when Docker rewrote its senders** (#531): traps sent to a published port from
  the machine Docker runs on all arrive from the bridge's gateway, one element; the broker's page
  says so and how to avoid it.

### Fixed — agents and the NOC work again as the appliance's own role (#530)

- **`permission denied for table noc_case`** (#530): every agent run failed with
  `InsufficientPrivilegeError` and *Assign a case to test* answered *Internal error* since a closed
  case was frozen (#524) — the runtime role had lost `UPDATE` on cases. It is granted again on the
  next start or `db migrate`; nothing to do by hand.
- **The tests run as Compose runs the appliance** (#530): a schema owner and a runtime role, so a
  missing grant fails the suite instead of production.
- **Another provider's API key is refused** (#530): a Google AI Studio key saved under xAI, say, is
  answered *400* naming the provider it belongs to, instead of being sent to the wrong host.

### Changed — brokers kept apart; each network's settings its own; System redrawn; the proxy reviewed (#522-#529)

- **A person limited to some customers sees their networks alone** (#522): the Broker Overview, its
  screens and the maps (`#/graph`, `#/brokers/{id}/graph`) show nothing of another broker, and the
  appliance's own health is shown only to whoever sees every broker.
- **Models, the Judge, Site training, Autonomy and SNMP are each broker's** (#525): Brokers → a
  broker → Learning and → SNMP. A broker may hold its own SNMP policy, applied to its traps alone;
  Settings keeps System and Email.
- **The NOC's tiers are filters** (#523): the lowest tier takes a case first, a critical one starts
  at Tier 2, and a case never climbs past its priority's ceiling (minor Tier 2, major Tier 3).
- **A concluded case owes no next update, and a closed case is frozen** (#524): nothing more is
  posted, sent or changed on it.
- **Settings → System** reads as Paperclip's settings (#526): cards of rows, what each class lets you
  do, where each value comes from, and one save bar while something differs; leaving a section with
  unsaved changes asks first (#528).
- **The proxy** (#527): `--server` takes an IPv4 or IPv6 address; it listens on both stacks; an HTTP
  proxy is set in its configuration, never taken from the environment; `test` ends with one
  `RESULT:` line and `report` prints a page for the NOC without the token; every install command
  checks the SHA-256 the broker's page shows; the container recipe runs as written.
- **Each caller has its own rate limit** (#528): operators behind one NAT or reverse proxy no
  longer answer each other with *429*.
- **A training recording is no longer at the mercy of a pause** (#529): the recorder's probe keeps
  deciding through a stall of its own process, and a recording whose probe failed is refused, not
  written without its feature vectors.

### Added — the proxy as its own package; brokers removed after a step-up (#511, #512)

- **The proxy** lives in `src/netcorenoc/proxy/` and installs alone: the appliance serves
  `netcorenoc-proxy.pyz` (one file, Python 3.10+, nothing else), its Linux installer (a hardened
  systemd service), its Windows installer (a scheduled task) and a Dockerfile at `/proxy/`, with
  `SHA256SUMS`. It logs to a rotated file; `netcorenoc-proxy test` checks DNS, firewall, TLS, the
  token, the listener and the buffer and says what to do; `status` shows its counters. The broker's
  page shows its last contact, host, version, the traps waiting on its disk, drops and the last test.
- **Removing a broker, and a proxy's new token**, ask first, then for the password and the
  authenticator code. A removed broker is kept as removed (its name and port are free); removing
  one no longer fails with "internal error". Migration **0051**.

### Added — mentions in a case's feed; agents that advise; runs resumed after a busy provider (#518-#520)

- Type **`@`** in a case's feed to mention an agent or a person. A mentioned agent is woken about
  the case; a mentioned person finds it under the bell until they read it. Viewers mention the
  NOC's agents only.
- An agent may be hired to **advise only** — a supervisor that reads its reports' cases and answers
  on their feed, and never takes, updates, resolves or emails a case, leases a credential or runs a
  command. An escalation climbs past it and asks it to advise.
- An agent's provider that is **rate-limited** (a free tier's requests per minute) is waited out —
  the wait it asks for, up to a minute and a half — and a run it still cut short is **resumed** on
  the same case after the pause (at most three times an hour); a quota spent for the day is said
  at once. Customer instructions are shown as the Markdown they are written in. The proxy's
  `test` tells a closed port (wrong port, appliance down) from a firewall that drops the traffic.
- The **customer update** email goes to the customer's people, never to the carrier the last
  message went to; a carrier's or vendor's email is named as theirs on the feed (#521).
- A case whose alarms cleared while an agent held it **wakes the agent** to confirm on the
  devices; a mention about one case is no longer lost in a run about another (#521).

### Changed — agents by customer; autonomy by broker; the people list, Quarantine, System, a credential (#513-#517)

- **AI agents** are hired for every customer or only some: they are routed only those customers'
  cases and reach nothing of another's. A customer's contacts, documents and circuits are each
  closed to agents until a person releases them (**AI on/off** on each item). The hire form has
  the agent's summary beside it.
- **Autonomy** is each broker's own: Brokers → a broker → Learning → Autonomy.
- **People & access** lists people as a table with aligned columns.
- **Quarantine** groups refused traps by source and reason, with what to do about each.
- **Settings → System** is four sections: General, Data retention, Guarantees, Restart.
- **Cases** show their customer; a **credential** opens as a record page.

### Added — the Default customer; brokers and NOC customers given separately; a super admin (#507, #508)

- **The Default customer.** The default organization is a NOC customer named *Default* (renamed in
  place, never ended), and the Default broker points to it. A fresh appliance writes an example of
  each part of its book: instructions, a work contact, a document, a circuit. Migration **0050**.
- **A customer's page**: the brokers that point to it; **Access**, **Email** and **Routines** as
  three cards above the other tabs; the workbook is the **Work Contact**; Access holds the hosts'
  logins only, under a banner that says what it is; a circuit can be **cloned**.
- **A broker's edit form** in three groups — the broker, its NOC customer, how its traps arrive.
- **People & access → Brokers & customers**: each person — viewer, editor or admin — gets every,
  some or no brokers, and every, some or no NOC customers, separately. Every `/api/noc/` route is
  decided by the NOC side alone; the console shows only the planes a person has. A limited admin
  administers its own brokers and customers and none of the appliance's settings, people or audit.
- **The super admin** reaches everything, always: it cannot be limited, demoted, disabled or
  deleted, by anyone, itself included (a database constraint holds the last two).

### Added — email set up in steps; Outlook.com signs in with Microsoft (#510)

- **Settings → Email and a customer's Email** are three steps — provider, account, test and save —
  each validated; Save is offered once a test went through. The test sends the draft, storing
  nothing.
- **Outlook.com / Hotmail** refuse a password for SMTP (`5.7.139 basic authentication is
  disabled`): they **sign in with Microsoft** (device code, your Entra application ID), and the
  appliance sends as XOAUTH2, renewing the token itself. A refused password now says what it means.
- **A customer's mailbox keeps its own login**, sealed in the vault from its Email tab (no detour
  through Access); its inbox can be signed in to and checked in the same test.

### Changed — an agent's Markdown, drawn; the agent's month, forecast (#509)

- An agent's last run, its runs and its feed posts render Markdown — headings, lists, code — built
  as elements, never as markup.
- The agent's page forecasts the month at today's pace against its budget, instead of repeating
  what was spent so far.

### Fixed — a resolved situation is history; cards follow the operator's act (#506)

- **A resolved situation cannot clear another situation's alarms.** An alarm raised again after its
  situation resolved joins a new one; the resolved card offered *Clear all active* and pressing it
  cleared the new situation's alarms. The bulk clear answers 409 for a resolved situation, clears
  only the members a live situation holds, and a resolved card offers no operation: each re-raised
  member says *active in #N*, linked.
- *Confirm grouping* re-reads the card, so it shows *Start working this* at once and under Open; a
  tab change re-reads every open card.
- A merge into an Open situation opens it under **Open**, with its members as they are now.
- *How sure are you?* steps in whole percent and reaches 100% in every browser.

### Changed — the console's files by plane (#504)

- `ui/style.css` (5 100 lines) is now `ui/styles/{core,broker,noc,admin}/*.css`, 32 sheets cut at
  its own section marks and linked by `index.html` in the same order — the cascade is unchanged.
- `ui/app/views/` is now `views/broker/`, `views/noc/` and `views/admin/`, each with its `parts/`;
  no module was renamed and every import was re-resolved (#504).

### Fixed — what a Gemini agent found in the lab (#505)

- A busy AI provider (429, 5xx — Gemini's free tier answered 503 "high demand" mid-case) is asked
  again after 2, 6 and 15 s, its own `Retry-After` first; a wrong request is not. A refusal sent as
  a list reads as its sentence (#505).
- Google AI Studio keys beginning `AQ.` are no longer called wrong; hiring an agent chooses the
  provider's only key itself (#505).
- Situations: the New tab no longer says the network is quiet while the header counts new ones —
  the live list carries every live state, however much was resolved since; a link to an older
  situation shows its card (#505).
- The email editor sends a bulleted or numbered list as a list (Chromium nests it in the line's
  `<div>`) (#505).
- A reply's `References` names each earlier message once, its parent last (#505).

### Added — Maintenance opens on a board of every broker's planned work (#503)

- **Broker → Maintenance**: *Running now* (and the hosts under maintenance), *Next 24 hours*, *To
  confirm* (and when the first lapses), *Last 7 days*; a row per broker with its own **Schedule**,
  which opens the form for that broker; and the next seven days as bars. Inside a broker, the same
  board for that network. No new route: the board reads the list route the rows read (#503).

### Added — routines on each customer's page, and every version a routine had (#501, #502)

- **Customers → Routines**, beside Instructions, Workbook, Additional docs, Circuits, Access and
  Email: the customer's routines and the shared ones that also run on its cases, opened as their
  tree and runs, and **New routine for …** with the customer already chosen (#501).
- **A routine keeps every version** (migration **0049**): who wrote it, when, a one-line note on
  what changed and why, and how that version's runs ended — *How it improved* on the routine. An
  earlier version opens as its tree, and *Start an edit from* it restores it as a new version.
- **MCP**: `noc_update_playbook` takes a `note`, `noc_get_playbook` returns the versions and how
  each fared, `noc_get_playbook_version` reads an earlier tree; the agents' guide says to improve a
  routine that missed on their case, naming the case. An earlier version is read under its own
  tier and customer (#501).
- **The NOC's Overview** is its three set-up panels until the first case reaches the NOC — set up
  or not — and the overview alone from then on, as the Broker's is before its first trap (#502).

### Added — email written and answered from the case's feed (#500)

- **Cases → Feed → Send email**, beside *Feed post*: a small editor with To, Cc and Bcc (the
  addresses this case's emails went to are suggested), a subject that keeps the case's tag
  `[NetCoreNOC #…]`, and a body with paragraphs, lists, quotes, bold, italic, underline, links and
  a size from small to huge. The body is a document, never HTML: the server renders it, so nothing
  typed can reach the customer's mail client as markup. *Customer update* fills the editor with the saved
  update and whom the case's last message went to.
- **Every message is on the feed** — the NOC's and the customer's — with its From, To, Cc, subject
  and body; Bcc is shown to who works cases only. Each one has **Reply** and **Reply all**: the
  recipients and the `Re:` subject are worked out, the original is quoted, and the reply is
  threaded (`In-Reply-To`, `References`) so the customer's mail client keeps one conversation.
- **A customer's reply** lands on the case (an `email` post by the customer) and puts a pending case
  back in the queue with its clocks running, for whichever agent is free.
- **MCP**: `noc_send_case_email` (to, cc, bcc, subject, `text` or a document, `reply_to`,
  `reply_all`) and `noc_case_email_draft` (a reply's recipients and quote, or the customer update
  to send); the agents' guide says when to email and to answer the customer's last message with
  Reply all (#500).

### Changed

- **Customers → Email** is the mail server alone: which SMTP and IMAP credentials, and the sender.
  Recipients and copies are chosen on each email; *Send customer update* posts the update on the
  feed and emails no one (#500).
- Migration **0048** (schema 48): `noc_case_mail` keeps each message whole — sender's name, Cc,
  Bcc, the message it answers, its chain, its text and the editor's document — and a feed post may
  be of kind `email` (#500).

### Added — a person limited to customers (#499)

- **People & access → Customers**: *every customer*, or *only these*. "Claro - viewer" sees Claro's
  brokers (every element Claro owns, in every broker) and Claro's side of the NOC — its book,
  cases, routines and, for a custodian, its credentials — and nothing of any other customer. The
  limit is written in the commit that makes the account. The visibility policy's new selector is
  `org:<id>`; `POST /api/scope/subject` sets one person's customers (#499).
- A shared credential (an AI provider's key) and a shared routine's runs on other customers' cases
  are no longer shown to a person limited to customers; an agent's page shows its work on the
  caller's cases only (#499).

### Fixed

- A broker's Network graph opens an element's panel on a click again, and a broker's Timeline
  filters again: both screens' `base()` method was replaced by the DOM node Preact keeps in
  `this.base` (#496).

### Added — brokers: one appliance, many networks (#494-#498)

- **A broker is one monitored network, owned by one customer** — a customer may have several
  (Claro's North-East and its South). An element is **(broker, address)**, so two customers'
  private ranges may both hold 10.0.0.1. Everything from before is the **Default broker**'s, which
  also takes every trap no other broker claims (#494).
- **Three ways a trap reaches its broker**, chosen when it is added: its **own UDP port** on this
  server (the default; repeated addresses allowed), a **remote proxy** in its network —
  `python -m netcorenoc proxy`, which keeps traps on its own disk while its link is down and
  forwards numbered, deduplicated batches over HTTPS with a token shown once — or its **ranges** on
  the standard port, the longest prefix winning (#494).
- **Each broker learns alone**: its own correlation window and grouping (no situation spans two
  brokers), its learned affinities, its judge ranking the league on its own labels, its decider —
  model A in one network, model B in another — and its site training. The trap catalogue stays
  shared (#495).
- **Screens per network**: under *Brokers*, each broker's Network graph, Timeline, Entities,
  Maintenance and Learning show that network alone; the Overview chooses *All brokers* or one;
  Situations filters by broker; Maintenance stays general with a broker filter and windows for one
  broker. A visibility policy may name brokers (`broker:<id>`) (#496, #497).
- Found by a soak of five networks and a 3 000-router core with storms: a broker's page lacked its
  counts, and an *All brokers* answer arriving late overwrote the chosen broker's chart (#498).
- **A stop under load no longer hangs** (F158): after an hour of storms a `SIGTERM` cancelled the
  varbind profiles' flush mid-`executemany`, the database connection waited forever, and the process
  kept the schema's lock. A cancelled batch now finishes first. A stop also has 60 s, then every
  thread's stack is logged and the process exits; a second signal ends it at once. The compose file
  gives the container 75 s to stop (#498).

### Added — phase 2 begins: the NOC plane and its credential vault (#454-#458)

- **Broker | NOC** in the top bar. The Broker is everything phase 1 does — traps, situations,
  models, inventory; the NOC is phase 2, working the situations that reach the operations centre.
  The sidebar shows one plane at a time; the plane follows the screen; nothing is allowed or refused
  by it (#454).
- **NOC → Secrets**, a vault for the credentials people and AI agents use to reach equipment: SSH
  (password or key), SFTP, SNMP v1/v2c and v3, API tokens, SMTP, other; each with the access it
  grants (view only, diagnostic, operator, root), its host, port and protocol version. Sealed twice
  — ChaCha20-Poly1305 under a data key wrapped by a **second key file** (`NETCORENOC_SECRETS_KEY_FILE`),
  then AES-256-GCM under the secret key — and bound to where it works, so a rewritten host does not
  open (#455). Migration **0033** (schema 33).
- **Custodians and step-up**: only admins and the editors an admin names may open the vault, as
  people, never tokens; revealing, changing, deleting and letting agents use a credential each ask
  for the username and password again. The authenticator-code field is a stated placeholder until
  two-factor sign-in exists (#456). Ten audit actions (`noc.*`) record who stored, read, changed and
  deleted a credential and which agent leased and used it.
- **Status lights**: green, yellow (intermittent or slow), red, grey, from checks of each endpoint
  every `NETCORENOC_NOC_CHECK_S` (300 s) that never open the seal — and say so (#457).
- **Leases for agents**: agent access is off per credential until a custodian switches it on; a
  service token an admin named an agent then gets a signed, 15-minute lease bound to itself and the
  credential, carrying no secret, revocable, introspectable (#458).
- `docs/plans/noc-phase2.md`: the API reviewed for AI agents (MCP), and the executor and MCP server
  to come.

### Added — NOC cases: the queue, the customer update, the feed and the NOC's clocks (#459-#461)

- **A situation the Broker opens is a case in the NOC queue**, created in the same transaction by
  a trigger, so every path to `open` is covered (#459). Migration **0034** (schema 34).
- **NOC → Cases**: the queue (Queue, Working, Pending, Resolved), and a case with the handbook's
  lifecycle — take, the customer update (title, description, executive summary — and one per
  company — current analysis, NOC and customer next steps, next update), ten pending statuses,
  validate, resolve with a cause and a solution, closed a day later. Resolving closes the
  situation; its alarms are cleared only when verified clear on the device (#459).
- **NOC → KPIs**: the take clock (critical 25 min, major 1 h, minor 2 h) and the customer-update
  clock (30 min) per entry into the queue, with the overrun of every late take (#460).
- **The case feed**: Internal, Specified or All per post; a person's post on a pending case returns
  it to the queue; the case's history in the same stream; addresses and names withheld below editor
  (#461). Six audit actions (`noc.case.*`).
- Built for agents: explicit operation ids, the catalogue on the list, `actions` per case, ISO 8601
  times, a `version` against lost updates.

### Added — the executor and playbooks: the first automated response (#462, #463)

- **`POST /api/noc/exec`** turns an agent's lease into one act on its device: a read-only SSH
  command, an SNMP GET of up to twenty OIDs, or a reachability check. The appliance opens the seal;
  the answer is the device's text, bounded to 64 KiB and marked `untrusted`, never the credential.
  Read only twice over: a command must start with a read verb (`show`, `display`, `get`; `ping` and
  `traceroute` at the diagnostic level) and carry no separator, redirection or writing word (#462).
- **SSH host keys are pinned on first use**; a different key later is refused. Moving a credential
  to another host or port forgets its key; *Forget…* on the credential, with a step-up, after a
  device is replaced. SSH is the optional `noc` extra (`asyncssh`); the image installs it.
  Migration **0035** (schema 35).
- **NOC → Playbooks**: troubleshooting trees, as JSON, that agents write after resolving a case —
  reach it, is it Ciena, is it SAOS 10, is the alarm still active on the device, the port's power…
  A new case a playbook matches (vendor, trap OID, severity) goes to `auto` first; every step and
  the device's answer go to the case feed; the leaf resolves it (clearing the alarms only when the
  tree verified them clear), sets it pending with the customer update, or queues it. A run past its
  time budget, a failed one or one a restart interrupted goes to the NOC queue. Active as soon as
  stored, read only; an admin's to read and write (#463).
- Four audit actions: `noc.exec` for every act on a device — by an agent or by a playbook —
  `noc.playbook.create`, `noc.playbook.update` and `noc.playbook.run`.

### Added — the NOC's AI agents and the MCP server (#465-#469)

- **NOC → Agents and Organization** (Paperclip's company is the NOC): agents with a role (NOC head,
  supervisor, project manager, NOC engineer, specialist, analyst), a tier (1-4), a manager — or the
  NOC team, the people, at the top — instructions, a mark, and how they run: **Claude** (the
  appliance runs the agent through the Anthropic API — the optional `agents` extra — with
  `claude-opus-5-5`, adaptive thinking, the API key from the vault and a monthly budget),
  **Webhook** (an agent elsewhere, woken by an HMAC-signed POST that carries no credential) or
  **External** (connects over MCP on its own). Each agent's identity is a key shown once — or kept
  sealed for Claude agents; a paused agent's key opens nothing (#465). Migration **0037**.
- **The MCP server**, `POST /api/mcp` (Streamable HTTP, JSON-RPC answered in JSON): 33 tools, each a
  route called with the agent's own key — authorized, scoped and audited as the route is — with
  input schemas from the API's own, tools listed by capability, a prompt (`noc_agent`) with the
  agent's instructions and the NOC's rules, and every call a step of the agent's run. Tested with
  the official MCP SDK (#466).
- **Routing and the climb**: a queued case goes to the least-loaded entry agent at Tier 1, and
  climbs to its manager at the next tier when not concluded in time (the handbook's escalation
  reminders: every 30 minutes for critical), past the top to the NOC team; assign and escalate by
  hand (`/api/noc/cases/{sid}/assign`, `/escalate`); heartbeats, invoked runs, run limits (#467).
- **The NOC plane redrawn** (#468): a sidebar of **Work**, **Agents** (each by name, with its state)
  and **NOC**; the agents' list, one agent's page (latest run, charts of its runs and cases,
  instructions, each run's steps, configuration), the organization chart; a case as a **record**
  — highlights, the handbook's status path with what each step asks, **milestones** (take,
  customer update, restore service, next update, the next climb) and who holds it — and the queue as
  a list view with who holds each case and the take clock drawn.
- **Two lab devices to log in to** (#469): `tests/lab/noc_devices.py` — a MikroTik CRS326 and a
  Ciena 3930 with SSH, SNMP GET and the traps of a fibre cut and its repair.

### Added — the NOC at a glance, AI providers, what agents cost, and customers (#470-#473)

- **NOC → Overview** (#470): the live cases as Queue, Working and Pending, each by tier, priority
  and holder, with the takes running late; each tile opens its cases. The case list filters by
  severity and tier and shows the holder's photo; **the customer update is anyone's who works
  cases**; *Set pending* fills the next update from the priority's cadence; **Send customer
  update** is in place and sends nothing yet. **Leads**: the KPIs and the playbooks are an admin's,
  a named editor's (`lead` grant) or an agent's; `GET /api/noc/access`. Migration **0038**.
- **AI providers in the vault** (#471): Anthropic, OpenAI, Google AI Studio, xAI, Meta and a local
  Ollama, each with its mark and a short form; a cloud key goes only to its own API; the models a key
  may use are listed for a custodian. Agents gain the **`openai` adapter** (any OpenAI-compatible
  API); both keys of a run are opened in process, and each opening of the provider's key is an
  audit row under the agent's token.
- **What agents cost** (#472): Claude's published prices (cache writes and reads priced apart),
  the owner's prices for other providers, a local model free, an unpriced one said so; monthly
  budgets that pause the agent; the month's spend on the agents page.
- **NOC → Customers** (#473): a sidebar group with each customer and, under the one open, its
  **Instructions** (beside the NOC's **memory** of its network, which agents keep), **Workbook**
  (contacts by company, in escalation order), **Additional docs** (PDF, Office, Visio, CSV, text and
  images up to 12 MiB, their text read for the agents) and **Circuits** (search by port, ODF, site
  or reference; each circuit's path drawn site by site; the customer's own multi-row sheet imported
  from a paste or an uploaded workbook, previewed first). Scoped by the customer's elements; eight
  new MCP tools (42 in all). Migration **0039**.

### Added — two-factor sign-in, required for every person (#482)

- A right password opens **no session**: `POST /api/login` answers with a challenge and
  `POST /api/login/code` — the authenticator's six-digit code (TOTP, RFC 6238) or a single-use
  recovery code — opens it. The first sign-in enrols the authenticator: a **QR code drawn by the
  appliance** (inline SVG, no dependency), the key as text, ten recovery codes, and the first code.
  Codes and key are hidden by default (Copy and Save need nothing on screen); "Show codes" draws
  dots and a warning, and only "I'm ready — show them" reveals them.
  A code is accepted once; wrong codes have their own throttle; secrets are sealed, recovery codes
  stored as keyed digests. Migration **0045** (schema 45) ends every session open at the time.
- The vault's step-up checks the code for real (#456's placeholder is gone).
- *Your account* is redrawn: a header with the photo (camera badge), tabs Profile, Security (new
  recovery codes, move to a new phone) and Permissions. People & access shows who has two-factor and
  lets an admin reset someone else's; `python -m netcorenoc admin reset-two-factor <user>` for the
  only admin. Audit actions `twofactor.enroll`, `twofactor.recovery_codes`, `twofactor.reset`.

### Changed — the console, for someone who has never seen it (#483-#486)

- **The Overview before the first trap** is three pictures: point the equipment here (the trap
  destination to copy), confirm the situation and open a case, the NOC works it (#483).
- **Learning** replaces Labelling and Corpus: a UML class diagram of how a judgement teaches the
  models, with live numbers and clickable classes, then *To judge* and *Corpus* tabs (#484).
- **Judge & promotion** in five tabs — Overview, Charts, Site labels, Live, Record; the ROC chart on
  linear axes with its chance line drawn only where both axes cover it (it ran along the bottom
  edge before); charts as cards in an even grid (#485).
- **The audit log** by period, person, section, outcome and text, rows that open in place, paging,
  and the view as CSV; `GET /api/audit` takes the filters, `GET /api/audit/facets` is new (#486).

### Fixed — a local Ollama that answers and acts (#487)

- An agent's turn on Ollama goes to its **native API with a context window** (16k by default,
  8k-64k per agent) and `keep_alive`; the OpenAI-compatible endpoint it used cannot set one, so
  Ollama cut the start of the prompt — the agent's instructions and tools.
- **Connect Ollama finds it** at the usual addresses (`GET /api/noc/providers/ollama/detect`) and
  each model can be **tried** for an answer and a tool call, timed
  (`POST /api/noc/secrets/{id}/try`).

### Changed — only a confirmed grouping is open; merging that asks New or Open (#489)

- **Confirm grouping is the only press that opens a situation.** Merging, moving members, splitting
  one off and clearing by hand keep it New; a merge into a New situation leaves it New.
- *Grouping is wrong* is gone from the card; **Merge another situation in** (and **Move N members
  elsewhere**, once members are ticked) sits in its place and asks **New or Open** first, then lists
  the situations most likely related — devices in common, same customer, how close they started —
  with Back. A New situation merged with an Open one joins the Open one.
  `GET /api/situations/{sid}/related` is new.
- A situation with no member left is no longer listed.

### Changed — fewer words, aligned cards (#490)

- **Overview**: *Planned work* counts every live window, shows the week ahead and a picture when
  nothing is planned; the **trap pipeline** is a third of its height; the **models** card's ROC
  uses the score bars as its key.
- **Entities**: no empty column when no component is learned.
- **People & access**: one person is shown like Your account — header, then Profile, Access and
  Security tabs.
- **NOC Overview**: three set-up panels (customer, agents, cases) replace the checklist card.
- **Agents**: an agent's Overview is four numbers, then runs per day and its cases in two aligned
  cards.

### Added — routines: each customer's troubleshooting, by tier, in one call (#492)

- **Playbooks are Routines.** A routine is for one customer or for every customer (a customer's own
  is chosen first) and has a tier: an agent sees, runs and writes routines at or below its own tier,
  and one above it answers 404. Migration `0046_routines.sql`.
- **An agent runs a routine on a case** — `POST /api/noc/playbooks/{id}/run`, MCP
  `noc_run_playbook`: the read-only checks run, each audited under the agent and posted to the
  feed, and the conclusion comes back as advice; nothing is applied. One run per case at a time.
- **NOC → Routines**: grouped by customer, filtered by customer, tier and a word, each opened as its
  flow of checks with who ran it; a guided form, with templates, to write one.

### Changed — each status its own gestures; an import that shows its file; full-width screens (#491, #493)

- A Pending situation is answered by Accept or Reject only — *Confirm* there opened a second Open
  situation. *Confirm grouping* is offered on New only; *Close situation* is gone (*Clear all
  active* resolves). The NOC Overview's set-up panels go with the first case (#491).
- *Import a trap list* shows the columns it reads, a template to download, a drop zone that refuses
  a MIB with what to do instead, and a preview of the file before the check (#493).
- Settings → Email: provider cards with their marks; *Server details* no longer closes on every
  keystroke and its tick boxes fit. Models, Autonomy, Learning and the Audit log use the page's
  width; the audit log's paragraph is a badge (#493).
- An id or a number past what its column holds (`GET /api/noc/customers/99999999999`) is a **422**;
  it was a 500 and a traceback (#493).

### Fixed — starting a site search no longer holds the event loop (#488)

- Building the search's rows and payload and starting its worker run in a thread: a spawn start
  waits on a pipe until the child has imported enough to read the payload, which held ingestion
  and HTTP for up to 1.8 s on a loaded host.

### Added — each customer's credentials and email; secure Telnet (#481)

- **A device credential belongs to a customer**: stored, listed and opened in the customer's book
  (*Customers → a customer → Access*); a custodian moves one with *Change…*. Credentials stored
  before are under *Vault access → Not assigned*. An agent's credential list names each one's
  customer. Migration **0044** (schema 44).
- **Email**: each customer's recipients, sender, and its own SMTP and IMAP credentials. Sending
  the customer update also emails it (subject `[NetCoreNOC #N] …`); the customer's reply, read
  every minute, is posted to the case's feed as the customer's, and a case waiting on the
  customer goes back to the queue **unassigned**, for the agent at its tier with the fewest cases.
  Replies from unregistered addresses and automatic replies are refused; every message is logged
  on the customer's Email tab.
- **Secure Telnet**: a `telnet` credential (Telnet over TLS by default, its certificate pinned on
  first use; plain Telnet for equipment with nothing else), and `noc_exec` action `telnet`.
- **AI providers** move to *Agents → AI providers*; *Secrets* becomes **Vault access** (custodians,
  leads, agent tokens, and the credentials no customer owns yet).

### Changed — Start working this opens the case; the password meter and the cards (#480)

- **Opening a situation no longer opens a case.** Confirm or correct the grouping and the situation
  is Open; *Start working this*, on an open situation only, opens its NOC case
  (`POST /api/noc/cases/{sid}/open`). Migration **0043** drops the trigger.
- The password length meter is four segments, a sentence and a count; the reveal control sits
  inside the field.
- Every card of both overviews and every Settings section leads with its mark; the Settings tabs
  carry icons; the network graph sits on a dot grid with ring nodes; chart legends are pills.

### Changed — the console's identity, after Paperclip (#479)

- **Neutral surfaces**: near-black and white with hairline borders, no blue cast; a neutral primary
  button; the accent kept for what is selected, linked or live; panel titles in sentence case.
- **Inter, served by the appliance** (`vendor/inter-5.3.0.latin.woff2`, OFL-1.1, pinned in
  `vendor/CHECKSUMS.txt`); the CSP gains `font-src 'self'`. Figures in tabular numerals.
- **One control** for every "one of these" — ranges, filters, states, the Broker | NOC switch (now
  with each plane's icon); the sidebar's rows as rounded pills.
- **Charts without frames**: hairline grids, 2 px lines, the Overview's severity area translucent
  under a bright edge. The marks are unchanged.
- **A new mark**: an N drawn as a network (`app/logo.js`, `favicon.svg`), on the sidebar, sign-in
  and recovery.
- An open case refreshes every 5 s (was 15 s); a case pending connectivity says what wakes it.
- **README**: summarised, with a one-minute video (`docs/media/`). Documentation reviewed: the NOC
  and its agents in `operate.md` and `troubleshoot.md`; stale statements corrected in
  `architecture.md` (phase 2 and the MCP server exist), `console.md` (the health control's
  readings), `operate.md` (seven models compete, schema 42), `ROADMAP.md` and `plans/noc-phase2.md`.

### Added — agents that work a case with nothing typed (#478)

- **An agent knows its job out of the box**: the hiring form comes prefilled with a first-line
  engineer's instructions, the first agent hired is the entry point, and the NOC's rules say what
  to do in order — read the case, its alarms and the customer's book; with **no access to the
  device, say so on the feed and set the case Pending connectivity**; post each finding as it
  comes; update the customer update, **send it**, and set the case pending on whom it waits. The
  run's first message names the case's devices and whether the agent may reach each.
- **A case that comes back wakes its agent**, its escalation clock started over; **granting the
  agents access to a device** brings back every case waiting on it (cycle reason `access`).
- **The restore clock pauses while a case is pending** ("paused · 3.2h left"). Migration **0042**
  (schema 42).
- **Send customer update** works: the saved update, complete, is posted to everyone who may read
  the case, the customer included (`POST /api/noc/cases/{sid}/customer-update`, MCP
  `noc_send_customer_update`). Email is not connected yet.
- The NOC overview lists **what is still missing for the agents to work** (AI provider, agent,
  entry point, device credential), each a link.
- **Ollama from Docker**: Compose maps `host.docker.internal` to the host; in a container the
  Ollama card proposes it and explains why 127.0.0.1 fails. An AI provider's key is no longer
  offered to agents as a device credential.

### Added — the owner's adjustments (#477)

- **A local Ollama needs no key**: connect it by where it runs, and it lists the models pulled on
  that machine — size, quantization, context, what each can do and whether it **can work a case
  (calls tools)**, the one to try first named; the hiring form asks for the Ollama server, lists
  the same and warns when a model cannot call tools. **Ollama Cloud** (ollama.com, with a key) is
  a provider of its own.
- **End service with a customer** (an admin's, with a step-up and its name typed): its book is
  deleted, its elements return to the default organization, its history stays; adding it again
  reinstates it. Migration **0041** (schema 41). A circuit is removed from its row in the list.
- **Organization**: an admin drags an agent onto its new manager; a dialog confirms the move and
  its tier ("Make Ollie a Tier 2 agent?") before anything changes.
- The hiring form's section titles sit inside their cards.

### Added — from the operators' review round on a lab like the owner's (#474-#476)

- **A case hears its alarms** (#474): every half minute, what joined its situation, raised again
  (even between two looks — a port that flapped) or cleared is one event on its feed; a pending
  case whose fault came back or grew returns to the NOC queue. An alarm just told of waits five
  minutes, so a flapping port is a line every five minutes; one back in a newer situation is named
  with it ("[now in situation #95]", a link). New pending status **Pending
  monitoring (watching for stability)**. Migration **0040** (schema 40).
- **Vendor recoveries clear their faults the first time** (#475): the bundled pack's own names pair
  1 437 faults with their recovery in the same MIB (`hwPortPhysicalDown`/`Up`, Ciena's
  `…SignalDegradeSet`/`Clear`, `hwOpticalInvalid`/`…Resume`…); before, a `PortUp` was an active
  "cleared" alarm until that port had alternated twice.
- **NOC → Overview shows equipment reachability** (#476): the elements whose management stopped
  answering, worst and longest first — a switch that loses power sends no trap.
- **Entities**: name an element and put it in its customer from its own page (#476).
- **Situations**: each row and the merge picker name the probable root and its port ("linkDown
  on tim-rjo-barra-crs326 (ether5)"); members read their port (`ether5`) where they read the
  ifIndex; a new situation says that a gesture on it opens its NOC case (#476).

### Fixed
- Every stop of the appliance logged "Task was destroyed but it is pending!" and a traceback:
  uvicorn is now told to exit and given time to (#476).
- The decision bar's buttons inherited a health panel's margins ("Close situation" stood taller),
  and the member table's actions cell left the row's layout; Secrets' status counts were dots with
  no words; a 24-hour chart printed gridlines "0, 1, 1"; SNMP's grey light promised a check that
  never runs; a case asked to validate said `(self_cleared)`; the agents page wrapped a long "last
  run"; the KPIs' missed-takes chart said "nothing taken yet" beside seven takes met (#476).
- `noc_set_case_pending` lists its ten-plus-one statuses in its schema, so an agent picks one over
  MCP (#474).
- A trap's instance is no longer a scalar's number: MikroTik's `mtxrTemperatureException` carries
  `mtxrHlTemperature.0 = 810` (81.0 °C), and each temperature opened a new alarm no trap clears; it
  is now one alarm per device. A scalar's text and a table column's value still identify (#476).
- `test_the_search_runs_out_of_process_and_never_blocks_a_tick` measured wall time and failed a
  loaded CI runner at 0.53 s; it now measures how long a tick holds the event loop, against a fit
  big enough (4.7 s inline) to tell a fault from a slow host.

- **A link-down the Broker shows as critical opened a minor case, and raising it kept the minor's
  take target** (#464): a case opens at the worst severity the Broker shows for its situation, is
  raised (never lowered) while the priority is still the appliance's, and the open cycle's take
  target follows the priority. The handbook's **restore** clock (4 h / 24 h / 72 h) runs from the
  event to validate or resolved. Migration **0036**.
- **No command could reach a MikroTik**: RouterOS's `/interface print` has no read verb in front.
  Read-only RouterOS lines are allowed — `print`, `monitor … once`, `ping` — and every write is still
  refused (#469).
- **An agent's tool calls counted twice against the rate limit**, so a burst ran dry mid-case; a
  pending case showed a climb that never happens; on a phone the agents' hidden state text widened
  the NOC pages (#469).
- A hovered primary button lost its fill and read as an empty box, in both themes
  (`button:hover` outranked `button.primary`).

### Security (#453)

- **A secret key the database never sees** seals, with AES-256-GCM, every person's recovery email,
  display name and photo, the SMTP and SNMPv3 settings and the community HMAC key; keys password
  hashes (`scrypt-p1`: a dump alone cannot test a guess; an older hash is rewritten at sign-in);
  and seals each audit row with an HMAC, so rewriting the chain needs the key too. Created
  owner-only on the first start (`NETCORENOC_SECRET_KEY_FILE`, default `<data dir>/secret.key`);
  values an earlier release left plain are sealed at start; a different key stops the start.
- **Administrators reset passwords and never read one**: People & access → *Reset password…*
  (`POST /api/users/{uid}/password-reset`) issues a one-time password, shown once, that must be
  changed at the next sign-in; the account's sessions and reset links end. Changing your own
  recovery email takes your current password.
- **The appliance's role owns nothing** (`0032_hardening.sql`): a schema owner migrates and grants
  (`NETCORENOC_DATABASE_OWNER_URL`, `NETCORENOC_DB_RUNTIME_ROLE`); the runtime role reads and
  writes rows, and cannot alter, drop or truncate a table, disable a trigger, or delete an audit
  row. Compose runs `db-migrate` as `netcorenoc` and the appliance as `netcorenoc_app`. TRUNCATE
  is refused on append-only tables even for the owner; the audit log is pruned by a function that
  refuses the last day.
- **Escalation and leak fixes**: a narrowed admin token cannot mint, promote to or take over a
  wider account; the event stream ends with its session; maintenance windows and move/split respect
  the caller's scope; a confirmed window made longer needs confirming again; CSRF on every
  cookie-authenticated mutation; 422 answers no longer repeat the submitted values (passwords
  included); a 500 carries the security headers; quarantine keeps no hash or prefix of a
  community; slow-query logs omit bound values; `?password=` in a URL is redacted; an unverified
  remote database is a posture warning; the SQLite import brings no session or reset link.

### Added

- **PostgreSQL storage** (#452): PostgreSQL 15 or newer through `asyncpg`, which replaces
  `aiosqlite` (still five runtime dependencies). One schema per appliance (`NETCORENOC_DB_SCHEMA`),
  its privileges revoked from `PUBLIC`, held by a session advisory lock so a second appliance
  against it stops at start. One writer connection under `store.lock`, as before, and a pool of
  read-only connections (`NETCORENOC_DB_READERS`, default 4) on which console reads run in their
  own `REPEATABLE READ READ ONLY` snapshots, without the lock. The schema, `0031_postgresql.sql`,
  is designed rather than transcribed: `timestamptz`, `inet`, `jsonb` varbinds under a GIN index,
  `boolean`, identity columns, `CHECK`ed vocabularies, `COLLATE "C"`; `device` folded into `ne`;
  `user` is `app_user`; one append-only trigger function; fillfactor and autovacuum on the hot
  rows. Measured on a 4 vCPU host against v0.30.x, full durability, a 20 000-alarm storm with four
  console clients: console latency during the storm 720 -> 19 ms at p50 (−97 %) and 889 -> 79 ms
  at p95, 15× the requests answered, console reads at rest −43 % at p50; classification alone 8 %
  slower in wall time and 12 % cheaper in CPU (one round trip per statement). Details, and what
  stays slower: `docs/plans/postgresql.md` (at `e55975d`, [`docs/record.md`](docs/record.md)).
- **`python -m netcorenoc db import-sqlite <file>`** (#452): copies a v0.30.x SQLite database
  (schema 29 as released, or 30) into an empty schema in one transaction, verifies every table's
  row count and the audit hash chain before committing, refuses a source that fails
  `PRAGMA integrity_check` or a target that holds history, reads the file read-only, and audits
  itself (`db.import`).
- **`python -m netcorenoc db status`** — the server, database, role, schema, the schema's version
  against this release's, and its size — and **`db migrate`** (`make migrate`), which creates the
  schema and applies pending migrations beside a running appliance.
- **Settings for the database** (#452): `NETCORENOC_DATABASE_URL`,
  `NETCORENOC_DATABASE_PASSWORD_FILE` (the password from a file — a Docker or Kubernetes secret, a
  systemd credential — never from the environment; shown as `***` wherever the URL is printed),
  `NETCORENOC_DB_SCHEMA`, `NETCORENOC_DB_READERS`, `NETCORENOC_DB_STATEMENT_CACHE`, and
  `NETCORENOC_DATA_DIR` for the appliance's own files (the spool).
- **`docker compose up` brings its own PostgreSQL** (#452): `postgres:17.5-alpine` on an internal
  network with no published port, read-only, capabilities dropped to the five its entrypoint
  needs, SCRAM-SHA-256, data checksums, a health check and tuned settings. The appliance's role,
  `netcorenoc`, is not a superuser: it owns its database and nothing else. Both passwords (that
  role's, and the `postgres` superuser's, which only the database container reads) are generated on
  the first start by a `db-secret` service into a volume only the two containers mount — nothing to
  type, nothing in `.env`. Volumes `netcorenoc-pgdata` and `netcorenoc-secrets`.
- **`docker-compose.supabase.yml`** (#452): the appliance alone on Supabase (session pooler, port
  5432, `sslmode=require`) or any managed PostgreSQL, the password a Compose secret. The
  transaction pooler (6543) is unsupported: the instance lock is a session advisory lock.
- **`docker-compose.test.yml`, `make pg-test-up` / `make pg-test-down`** and `tools/pgtemp.py`:
  throwaway databases for the suite, `make eval` and the benchmarks — a test server on
  `127.0.0.1:55432`, or a private cluster from the local PostgreSQL binaries
  (`NETCORENOC_TEST_DATABASE_URL` picks the server). `make db-bench` (`tools/db_bench.py`).
- **The systemd unit takes the database password as a credential** (`LoadCredential=`), never in
  the unit or the environment.
- **The trap spool** (#450): the receiving process appends each admitted datagram to an
  append-only, CRC-checked log on disk (group commit, one `fdatasync` per group) before anything
  parses it; decoding happens behind it, in a decoder process, as the engine is ready. The engine
  commits the spool's **cursor in the same transaction** as the batch it classified, so a crash or
  restart resumes after the last classified trap — nothing skipped, nothing twice — and a segment is
  deleted only once the database has made that cursor durable (`store.checkpoint()`). The same
  design as Zabbix's SNMP trapper (a trap file and an offset in the database) and Kafka (segments
  and a committed offset). `NETCORENOC_SPOOL_DIR`, `NETCORENOC_SPOOL_MAX_MB`.
- **A trap that crashes the engine is set aside, not retried forever** (#450): after a crash the
  traps in flight are replayed one at a time, and the one the engine still cannot classify goes to
  `dead-letter.jsonl` with the error; a datagram that stops the decoder is quarantined by its
  metadata. Everything else is classified.
- **The classification KPI** (#451): a target (60 s) and a limit (120 s) per trap, from its own
  arrival, set by an admin on Settings (`POST /api/config`) or by `NETCORENOC_KPI_TARGET_S` /
  `NETCORENOC_KPI_LIMIT_S`. A trap past either is still classified and is counted; past the limit
  it raises a warning. Zabbix's delay buckets (≤5 s … >10 min), p50/p95/p99, the worst, and the
  share within each threshold.
- **The Overview's trap pipeline** (#450, #451): the backlog and its oldest wait, throughput in and
  out, decision latency, KPI compliance, the spool, the delay buckets, and four charts over the
  range picked — throughput, backlog, latency (p95 and worst) and traps outside the KPI. Each is the
  30 s **interval**'s, recorded on disk (migration 0030).
- `tools/storm_check.py` / `make storm`: a storm of distinct alarms over real UDP through the real
  path, every trap's latency against the KPI, `--restart-at` to restart the engine halfway; exits 1
  if any trap was not kept.
- **A per-trap classification clock** (#447): each trap is timed from its own arrival to the
  commit that placed it, published in `GET /api/stats` as `classification`.
- **Traps are received in a process of their own** (#449), on a socket the main process binds,
  restarted on the same socket if it dies. The kernel's receive time is each trap's arrival
  (Linux), and the socket asks for a 32 MiB buffer, warning when the host grants less.

### Changed

- **The maintenance CLI refuses a schema that is not there** instead of creating it — an
  `audit verify` against an empty schema would report someone else's chain as intact. `db migrate`
  and `db import-sqlite` are the two commands that create one. Every command reads
  `NETCORENOC_DATABASE_URL` and refuses `NETCORENOC_DB`, except `db import-sqlite`.
- **`python -m netcorenoc backup <file>` writes a `pg_dump` archive** (custom format, the schema
  only), checked with `pg_restore --list`; it needs the PostgreSQL client tools, and passes the
  password in the child's environment, never on its command line. Restore with `pg_restore`.
- **A storage error that drops the connection** is retried on a new one (#452): the batch is rolled
  back, the connection re-established and the instance lock taken again.
- `GET /api/config`: `startup.db_path` is replaced by `startup.database` (the URL, its password as
  `***`) and `startup.db_schema`.
- **Flags in API responses are JSON booleans** (#452): a column that held 0/1 is `true`/`false`
  where a response returns it as stored — `disabled` and `must_change_password` in `/api/users`,
  `is_flapping` in a situation's members, `revoked` in `/api/tokens`, and the like. The console
  reads them by truthiness and is unaffected; a client comparing `=== 1` must compare to `true`.
- **A session's idle expiry and a token's "last used" are written at most every 30 s** (#452),
  instead of on every request: an idle session may expire up to half a minute early.
- **`/readyz` is not ready only when the spool refuses writes** (#450). It used to be not ready
  for a nearly full queue and, briefly, for a late trap — and an orchestrator acting on that stops
  sending traffic, which for UDP is traps lost in front of the appliance.
- **A storage error is retried, not a dropped batch** (#450): the batch is rolled back and tried
  again with backoff; the warning says so.
- **The batch lock is released every 250 ms** during a storm (#447), instead of being held for a
  whole 500-trap batch (measured: up to 8.6 s, during which the console waited).
- **The batch path is faster, and exact** (#448): a situation's name is refreshed once per batch,
  the root's sample is kept rather than sorted, links are one statement, pair vectors are built per
  activation, the logistic regression's logit is one loop. `make eval` is byte-identical, and so is
  every row of five tables on a 6 000-trap stream through the old and new engines. Measured on a
  4 vCPU sandbox: 107-110 -> 180-183 traps/s on an activation storm.
- `queue_depth` in `GET /api/stats` is the backlog wherever it waits; the health control says
  `backlog`, and "behind" means the oldest waiting trap is past the KPI's target.
- The Overview's "Is the appliance keeping up" is two panels: the trap pipeline, then the host.
- `make loadtest` and `make burst` are replaced by `make storm`, which measures instead of sending.
- `docker-compose.yml` gives the container two CPUs; the resource notes describe the spool.

### Fixed

- **The queue chart drew a storm as zero** (#451): it sampled the in-memory queue at one instant
  every 30 s. It is now the backlog's peak in each interval, including what waits on disk.
- **A rolled-back batch left the store's id caches and the engine's membership pointing at rows
  that no longer existed** (#450): the next trap from a new source failed its foreign key, or —
  once SQLite reused the id — was filed under another device; a retried trap was left out of its
  situation. Found by replaying a rolled-back batch; both are rebuilt from the database on rollback,
  and a replay now groups exactly as an uninterrupted run (asserted).
- **A storm's datagrams were dropped by the kernel with nothing counting them** (#449, #450):
  4 032 of 20 000 at 5 000/s into a 4 MiB buffer with the in-process receiver, and 4 238 into an
  8 MiB buffer with a receiver that decoded before spooling. Spooling raw: none.
- `NETCORENOC_CLASSIFY_DEADLINE_S` (unreleased) is replaced by the two KPI settings.
- **The once-a-minute prune held the store lock for seconds on a year of history** (#453): its
  `NOT IN (SELECT ...)` rescanned two million dataset pairs per candidate (7.1 s; now 0.17 ms as an
  anti-join), and a resolved-situation id list past 32 767 ids failed the pass outright. The
  situation list aggregated every membership before its `LIMIT` (290 ms → 24 ms, every 2 s per open
  console); the audit export read the whole log into memory under the lock (7.6 s, 570 MiB at 500k
  rows; now streamed from readers, the same bytes). Two indexes added, two no query read dropped.
- **A maintenance pass that failed half-way left its transaction open** for the next batch to
  commit (#453); it now rolls back and memory is reloaded. A writer that cannot re-take its instance
  lock after reconnecting stops instead of writing beside another appliance.

### Removed

- ⚠ **`NETCORENOC_DB`** (#452): SQLite is no longer the store. Set, the variable stops the start
  with the import command in the message, never silently ignored — an empty PostgreSQL schema would
  look exactly like the whole history lost.
- `aiosqlite` as a dependency, the SQLite migrations `0001`–`0030` (the PostgreSQL baseline
  replaces them) and the nineteen schema probes that read an older SQLite file's version.

## [0.30.0] - 2026-10-09 — "SNMPv3, recovery by email, and the console reviewed"

An operator's review of the console (sign-in, alignment, tokens, roles) and two capabilities the
appliance lacked: SNMPv3 traps and password recovery by email. **Migration 0029** (schema 29) is
additive. See [`MIGRATION.md`](MIGRATION.md): an admin can no longer be narrowed, and the Docker
image must be rebuilt for SNMPv3 privacy.

### Fixed

- **Narrowing the admin role broke the console** (#443). Unchecking capabilities on the admin role
  (or on an admin person) took away `users.manage`, so People & access — where the repair lives —
  disappeared with Settings and the Overview; #64's recovery set held only at the API. The admin
  role and every admin person now always hold every capability: a stored entry is inert, the write
  routes refuse a new one, and the Roles tab draws the admin grid as a fact. A narrowed admin
  *token* no longer silently keeps `rbac.*`/`scope.*`.
- **The sidebar's wordmark and the top bar were 7 px out of line** (#446): both now take one
  height, `--bar-h`, so their rules meet on every screen.
- The Visibility tab's selector tip and the retention note printed `&lt;` literally; six
  capabilities (autonomy, the decider, the search, a situation's severity) sat unnamed under
  "Other" in the access grid and now have names and a group.

### Added

- **SNMPv3 traps** (#444): USM with HMAC-MD5/SHA/SHA-224/256/384/512, DES, 3DES, AES-128/192/256
  (Net-SNMP's and Cisco's key extensions), keys localized per sender engine and cached, RFC 3414
  replay protection, a user pinnable to one engine. Checked against RFC 3414's test vectors and
  against messages encoded by pysnmp's own originator. Privacy uses the optional `snmpv3` extra
  (`cryptography`); the Docker image and the Nix package include it.
- **Settings → SNMP** (#444): which versions are accepted, *any community* (the default) or a list
  (stored as keyed hashes), SNMPv3 users with the device configuration to match (Cisco IOS, a
  Net-SNMP test command), replay protection, and what the receiver refused since it started, by
  reason. A save reaches the running receiver at once. `GET/POST /api/snmp`.
- **Recovery by email** (#445): Settings → Email configures SMTP with presets for Gmail, Microsoft
  365, Yahoo, iCloud, Zoho, SendGrid, Amazon SES and Mailgun, or a custom server with every field
  (security none/STARTTLS/TLS, authentication, certificate verification, timeout); a test message
  reports exactly what the server said. People set a recovery address under Your account (admins
  in People & access); "Forgot your password?" sends a single-use, 30-minute link. No account
  oracle, no Host-header link, bounded requests, every session ended by a reset.
  `GET/POST /api/email`, `POST /api/email/test`, and the public `GET /api/login/options`,
  `POST /api/password-reset`, `POST /api/password-reset/confirm`. `NETCORENOC_SMTP_PASSWORD`
  keeps the SMTP password out of the database.
- **An API reference on Service tokens** (#446): every route's summary, group, required capability
  and scope posture, in the OpenAPI schema itself (`GET /api/reference`, and `/openapi.json`),
  searchable, narrowed to what a chosen role or token may call, each with a ready `curl`; and a
  three-step start. **Visibility** shows the common policies as complete documents to start from.

### Changed

- **Sign-in** (#446): two columns over a network artwork drawn by `tools/login_art.py` and served
  from the appliance; the card holds only what signing in needs. The two-factor statement moved to
  Your account → Password; "cannot get in" is one line, or the recovery link once email is set up.
- Your account's Save covers the name and the recovery address; the token form's fields share one
  baseline.

## [0.29.0] - 2026-10-05 — "the field review, and two more models"

A field review of the console (eight items) and a longer, harsher training with two new league
members. **Migration 0028** (schema 28) is additive. See [`MIGRATION.md`](MIGRATION.md): an agent
that omits `patch_s` now gets a 1-minute patch band.

### Fixed — from the field

- **Moving every alarm between situations** (#436). Moving twenty alarms sent twenty single moves:
  twenty history rows, negative labels about pairs the operator had kept together, an empty
  `(no members)` situation left behind, and Confirm gone from the decision bar. A move of several
  alarms is now one request, one history row and one label (`POST …/move` takes `alarm_ids`;
  migration 0028 lists the set); moving every member is refused and the console merges instead;
  Confirm stays offered after a restructure; identical consecutive gestures show as one row.
- **Maintenance: Confirm did nothing** (#440). A long window starting now was expired by the sweep
  at its start, the list was stale, and the console swallowed the 409. A refused Confirm is now said
  on its row and the list re-read (and re-read every 30 s); the 409 says the window expired. A person
  who may confirm schedules and confirms in one gesture (`confirm: true`).
- **Overview charts changed shape on every refresh** (#437): buckets now sit on fixed boundaries and
  each is the most alarms active at once inside it (eight sub-readings), not one instant.

### Changed — the console

- **Overview** (#437): the severity card fills its row; Top assets shows six rows like Situations;
  *Planned work* is three counts and the next three windows; *Is the appliance keeping up* adds the
  **trap rate** and the **correlation latency (p95)**; *The models* shows who decides and three
  charts — score by model, ROC, live agreement with the champion — from `GET /api/judge?brief=true`
  (a few KiB against ~240).
- **Maintenance form** (#440): the site's zone shown as a value, start presets (*Now*, *In 1 h*,
  *Tonight 22:00*) and duration chips (30 min–8 h), the length kept when the start moves, the patch
  band default **1 minute** (was 10, in the form and the API), Back/Next at each card's foot, Cancel
  at the top; the list is a grid, a pending row counts down to its expiry, and an opened window shows
  its actions first.
- **Judge & promotion** (#441): *Who decides* is the champion, its score and five icons with a line
  each; *Learning and comparison* is grouped (how good, how honest, what it costs), without numbered
  titles, with log axes where values span decades (ROC false-positive rate, search loss, training
  time, scoring cost) and a score axis that starts above zero and says so.

### Added — models and training

- **XGBoost** and **k-nearest neighbours** league members, written without a library (#438): the
  league has seven. XGBoost is the algorithm (regularised second-order gain, L1/L2 leaves,
  `min_child_weight`, `gamma` pruning, `max_delta_step`, row/column sampling, early stopping), served
  as a tree document; k-NN votes over learned-metric prototypes with *k* chosen on validation, and
  its explanation is a sampled Shapley estimate labelled `shapley-sampled`.
- **Bad days in the training data** (#439): seven adverse families (cascading site outage, rolling
  upgrade, power flicker, chatter storm, intermittent optics, control-plane overload, HVAC failure)
  and a per-stream regime of twin incidents, storms, working-day noise and a congested management
  network. New splits `valid_adverse` and `test_adverse`; the judge averages **six** suites.
- Search spaces reviewed against overfitting and trials roughly doubled; training uses up to 320 000
  rows and validation 100 000.

### Added — alarms at different times (the focused round, #442)

A second, shorter training round on what a field review called the most common situation: one
incident whose alarms arrive minutes apart (degradation, break, services, protection, repair), among
isolated alerts. The review's own twenty-trap DWDM script is in the corpus, at its pace and ten times
slower.

- **The analysis first** (`docs/correlation.md`, *Alarms at different times*): 92 % of the positive
  training mass was pairs under ten seconds apart; past a minute only `same_ne` (and its twin
  `entity_affinity`, ρ 0.97) carried information in a per-band SelectKBest ranking; every model
  grouped about a third of an incident's alarm pairs one to thirty minutes apart; and a quarter of
  the late alarms could not reach their incident through recall at all.
- **Recall by name**: candidate recall also reaches the element a trap names (a far end, a peer) and
  the traps that name this one — the topology a trap carries, available from the first trap.
- **Time-spread training data**: five families whose alarms arrive minutes to an hour apart, a
  regime that stretches some incidents and puts isolated alerts on the very elements an incident
  touches, far-end addresses in the traps of half the vendors, and three splits (`train_spread`,
  `valid_spread`, `test_spread`). The judge averages **seven** suites; every manifest carries
  `by_gap`, the share of an incident's alarm pairs grouped per time-gap band.
- `cross_ref` is always kept by the ablation — and on the new data it is the feature the ablation
  values most. A focused search: half the trials, the grouping grid's proven region (42 settings).
- **Measured and not adopted**: balancing the training weight over time-gap bands (trained in full
  and compared on validation: more far pairs grouped, fewer burst pairs, more repair gestures for
  five of seven members; `--weights balanced` reproduces it), capping each incident's weight, two
  models either side of a minute, joining on a situation's strongest pairs.

### The league, as shipped (`make train`, dataset `e217e9d43cde21ad`, seed 2026)

320 000 training rows and 100 000 validation rows from 380 recorded streams (one unit of weight per
activation). Pairwise F1 on the held-out test streams (test draw 5), model / the fail-safe formula on
the same streams for the champion; `by_gap` on `test_spread` is the share of an incident's alarm
pairs 1-5 and 5-30 minutes apart that end up in one situation:

| member | unseen | concurrent | optical | protocol | adverse | **spread** | time | corpus | by_gap 1-5 / 5-30 min | repair (spread) model / formula | µs/pair |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Logistic regression** (champion) | 0.849 / 0.767 | 0.889 / 0.846 | 0.936 / 0.924 | 0.901 / 0.904 | 0.892 / 0.782 | 0.962 / 0.956 | 0.812 / 0.813 | 0.871 | 0.53 / 0.21 | 1.19 / 1.43 | 4.6 |
| XGBoost | 0.859 | 0.887 | 0.931 | 0.858 | 0.888 | 0.964 | 0.812 | 0.844 | 0.58 / 0.24 | 1.09 / 1.43 | 59 |
| k-nearest neighbours | 0.848 | 0.897 | 0.937 | 0.926 | 0.900 | 0.957 | 0.812 | 0.775 | 0.53 / 0.21 | 1.20 / 1.43 | 59 |
| Random forest | 0.851 | 0.866 | 0.934 | 0.872 | 0.877 | 0.963 | 0.814 | 0.828 | 0.60 / 0.36 | 1.08 / 1.43 | 30 |
| GAM | 0.851 | 0.838 | 0.929 | 0.885 | 0.882 | 0.961 | 0.813 | 0.848 | 0.55 / 0.23 | 1.18 / 1.43 | 1.9 |
| Gradient-boosted trees | 0.854 | 0.866 | 0.932 | 0.857 | 0.887 | 0.964 | 0.811 | 0.768 | 0.58 / 0.27 | 1.07 / 1.43 | 166 |
| Decision tree | 0.850 | 0.840 | 0.933 | 0.805 | 0.872 | 0.963 | 0.813 | 0.574 | 0.55 / 0.22 | 1.15 / 1.43 | 0.5 |

- **Against the first round's league on the same test streams** (same recorded candidates, so only
  the models differ): across the league, pairs 1-5 minutes apart grouped 43-58 % → 53-60 %, 5-30
  minutes 14-24 % → 21-36 %, repair gestures on `test_spread` 1.16-1.27 → 1.07-1.20 per incident.
  **The gain is in the tree ensembles** — random forest 48 % → 60 % and 17 % → 36 % with 1.21 → 1.08
  gestures, gradient-boosted trees 43 % → 58 % and 14 % → 27 %, XGBoost 43 % → 58 % and 15 % → 24 % —
  while logistic regression and the GAM stay level with (a point or three below) their first-round
  selves. Champion against champion (the first round's decision tree): 50 % → 53 %, 20 % → 21 %,
  gestures level at 1.19. On this kind of traffic, pinning the random forest (Settings → Models) or
  letting a site's labels re-rank the league is what gains most.
  Every member needs fewer gestures than the formula on every test split.
- **The corpus**: `dual_incident_same_vendor` is back at 1.0 (the first round's trade); the field
  review's DWDM fibre cut reaches 0.94 at its script's pace and **0.39 ten times slower** — the
  champion splits the slow one into the break, the services and the protection-and-repair phases.
  `background_noise` falls from 1.0 to 0.0: its twelve devices each send two traps under one vendor
  subtree a minute apart, labelled unrelated, and the league now groups them — the behaviour this
  round was asked for, which this scenario labels the other way.
- **Overfitting**: the train/validation log-loss gap at the kept capacity is under 9 % for every
  member but XGBoost (17 %) and gradient-boosted trees (14 %). Gradient-boosted trees early-stopped
  at 500 rounds of depth 5, ~165 µs per pair on the reference host — over the 150 µs budget, so it
  scores in shadow and never decides.
- **`make eval`** is re-baselined (`c80b818b…`; it was `31ea7583…`), with the reason in
  `eval/baselines/REBASELINE-LOG.md`.
- **The first round** (dataset `84c1059615d3ba44`, the decision tree deciding) is in commit
  `78b3539`. Along the way it found and fixed a training defect (#439): the feature ablation had
  dropped `same_ne` with `entity_affinity` and `ne_episodes`, and every member split the corpus's
  fibre cut; the ablation now always keeps the formula's relations.

## [0.28.1] - 2026-10-03 — "the repository, organised"

The repository reorganised for the next phase and for new contributors. **No product behaviour
changes**: no migration, the HTTP surface and the console are byte-identical apart from comments
that cite tests by path, and `make eval` is unchanged.

### Changed — layout

- **`tests/` is grouped by area.** 116 test modules sat flat in one folder; they now live in
  thirteen folders that follow the package (`ingest`, `correlation`, `lifecycle`, `model`,
  `dataset`, `store`, `api`, `security`, `ui`, `ops`, `repo`, `evaluation`, `lab`), with shared
  helpers in `tests/support/` and frozen outputs in `tests/fixtures/`. Basenames are unchanged.
  `tests/repo/test_structure.py` refuses a test at the root of `tests/` and a folder that
  `tests/README.md` does not describe.
- Repository paths in tests come from one module, `tests/support/paths.py`, instead of counting
  `Path(__file__).parents`; helpers are on `pythonpath` (`pyproject.toml`) instead of a
  `sys.path.insert` per test, and no test imports another test module.
- **`testbed/` is `tests/lab/`**, and its names follow: `NETCORENOC_TESTBED_STATE` is
  `NETCORENOC_LAB_STATE`, the compose project, containers and volume are `netcorenoc-lab*`, the lab
  database is `tests/lab/state/lab.db`. The `make lab*` targets are unchanged.
- `eval/scenario_dsl.py` moved into `eval/simulation/`; `eval/corpus_gen.py` and
  `eval/background_gen.py` into `eval/generators/`.

### Added — documentation

- [`docs/simulate.md`](docs/simulate.md): trying and developing NetCoreNOC with **no network
  equipment**, on Linux and on Windows (WSL 2) — bundled scenarios, DSL scenarios, writing your own
  scenario file (with a `linkDown`/`linkUp` example), synthetic load, `snmptrap` one trap at a time,
  and the lab. Every command in it was run against this release.
- `tests/README.md` (the areas, how to run a slice, where a new test goes, the pins),
  `tools/README.md` (what each tool is for), and `eval/README.md` rewritten around its folders.
- `CONTRIBUTING.md` has a repository map and says where each kind of change goes.
- `tools/corpus_census.py` and `tools/release_check.py` answer `--help`.

### Removed

- `tools/evidence/`: six one-off measurement scripts from v0.13.0–v0.16.1, run by nothing; their
  results are in this file and in `docs/findings.md`.
- `r2/after/`: a screenshot of the v0.23.0 console.
- `tests/lab/README.md`'s v0.17.0 measurement tables, which described a lab that has changed since.

### Fixed — documentation that was wrong

- `docs/install.md` linked to an anchor that did not exist, and both it and the `Makefile` cited
  `tests/test_perf.py::burst`, a test that does not exist (`make burst` is the 100 000-trap check).
- `docs/architecture.md`, `docs/record.md` and the `Makefile` said the `make eval` hash had held at
  `c2e8a0ce…` since v0.7.0; it has moved four times since, as `eval/README.md` records.
- `docs/ROADMAP.md` pointed at `HANDOFF.md` §1 for the SNMP polling plan, which a later handoff
  replaced; it now names the commit that holds it, and `docs/record.md` says how to read any
  `HANDOFF.md §N` citation.
- The appliance does not start on native Windows (POSIX signal handling, `os.statvfs`); the
  documentation now says so and gives WSL 2, and `docs/ROADMAP.md` records what native support
  would take.

## [0.28.0] - 2026-10-02 — "the field review"

A review that used the product the way a novice, an experienced operator and a team would — from
the README to a deployment — and drove new field scenarios (site power failure, faulty switch
ports, OLT power loss, optical power too high, an OTM2 service mismatch whose clear is lost, an
intermittent port) through the real engine. No migration; `make eval` is unchanged.

### Fixed — alarm lifecycle (#431–#433)

- An alarm that repeats after its situation was **closed by an operator** opened nothing: every
  trap went into the resolved situation and the alarm was in no live view. It now opens a new one.
- An alarm whose **clear was lost** and that came back hours later stayed in the old situation,
  untouched. After `NETCORENOC_REARM_S` (3600 s) of silence it is a new occurrence: the old
  situation resolves (*it went quiet*) and a new one opens. A situation with another member still
  active keeps the repeat.
- A trap whose X.733 severity is `cleared` is a clear on the **first** occurrence (it needed two
  learned cycles); a `cleared` with nothing to clear no longer creates an alarm; a severity word is
  never used as the alarm's instance.
- `coldStart`, `warmStart`, `authenticationFailure`, `entConfigChange` and the UPS-MIB on-battery
  and test traps have no clear: their alarms end after 5 minutes of silence instead of keeping a
  situation open for good.
- An intermittent port no longer opens a situation per bounce: from its second bounce in an hour its
  situation is held while it keeps bouncing.

### Fixed — security and robustness (#434)

- The login throttle and the HTTP rate limiter emptied their tables past 4 096 keys, so a flood of
  throwaway usernames or addresses reset the lockout of the account under attack.
- No route reads a request body over 1 MiB (an unauthenticated login post could exhaust memory).
- CI actions moved to their Node 24 releases (checkout v5.0.1, setup-python v6.0.0,
  action-gh-release v3.0.3), pinned by commit.

### Fixed — deployment (#435)

- `docker-compose.yml` now passes and maps `NETCORENOC_TRAP_PORT`; setting it in `.env` did nothing.
- `python -m netcorenoc.main --help` started the server; it now prints usage (`--version` too).
- `python -m netcorenoc audit verify` on a missing database created an empty one and said OK; every
  CLI command now refuses a database that is not there.

### Added

- `python -m netcorenoc backup <file>` — a consistent copy while the appliance runs.
- `python -m netcorenoc admin reset-password <user>` — account recovery from the host, audited.
- `NETCORENOC_REARM_S`; a start-up log line naming the deciding model.

### Documentation

- README, `docs/README.md`, `operate.md` and `troubleshoot.md` rewritten as direct guidance, with a
  team checklist, backups, password recovery and the alarm rules in one table. Outdated statements
  removed (the v0.26.0 "no model" notes, view counts, test counts, a wrong log example).
- Seven stale release briefs removed from `docs/plans/` (`docs/record.md` says where they are).

## [0.27.0] - 2026-10-01 — "the league"

**Five pre-trained models compete from the first trap, and a judge chooses which one decides**
(#423–#428). The additive formula is retired as a decider: it remains only as the fail-safe when no
model can load. Confirmed work stays confirmed: a model never grows a situation an operator has
opened; what it would add waits in **Pending** for an answer.

**What ships** (#429): five models, all beating the formula on every generated test split, none
clearing the whole quality bar. The judge's day-0 champion is the **random forest** — tied within
0.002 with the logistic regression and the GAM, first on fewer repair gestures (0.344 per incident
on unseen streams against the formula's 0.403). On the hand-labelled corpus it is better than the
formula on `dual_incident_same_vendor` (pairwise F1 0.636 → 1.000) and **worse on three
scenarios** — `background_noise` (1.000 → 0.000), `camera_nvr` (→ 0.713), `pon_pon_port_down`
(→ 0.680). The logistic regression fails only `background_noise`; an admin who trusts the corpus
more can pin it. `make eval` now gates every scenario, and its baseline was re-cut with that reason.


### Added

- **The league** (#424): a GAM, gradient-boosted trees, a random forest, a decision tree and a
  logistic regression, over one shared feature vector. Each is a JSON document validated field by
  field on load (never code), with a manifest carrying its search, its train × validation trace,
  every test-split and held-out-family number with its interval, the hand-labelled corpus replayed
  through the real engine, its latency and its scorecard. Tree ensembles are explained by exact
  interventional Shapley values against a reference, so every link still decomposes exactly.
- **Two loops** (#423), after O-RAN's near-real-time and non-real-time controllers: the **fast
  loop** (the batch) groups every trap with the champion while every challenger scores a sample of
  the same pairs in shadow; the **slow loop** (every five minutes) re-ranks the league on this
  site's labels and records each change of champion, append-only and audited.
- **Pending** (#428): a fourth situation state between New and Open. Accepting merges the bag into
  the confirmed situation; rejecting makes it New and it is never proposed there again. Both answers
  are labels. `POST /api/situations/{sid}/proposal`.
- **Judge: ten charts per model, and every model on one axis** (#427): validation score ×
  hyperparameter, train × validation curve, performance, hyperparameter importance, optimisation
  history, confusion matrix, ROC and precision–recall, prediction vs actual (the reliability curve),
  residual distribution, training time × performance. Each names its dataset and n.
- **An admin pin** (#425): Settings → Models can pin one model, with a reason, audited; automatic
  is the default.
- **Training data covers the corpus's storms** (#426): two proxied-storm families and decoy
  varbinds join the generator.

### Changed

- **No labelling floors** (#425): models decide from the first trap; labels only re-order the league.
  The judge switches only when a challenger's per-incident log-loss advantage has a 95 % interval
  wholly below zero. The Labelling screen no longer shows "what a model needs before it can decide".
- **The quality bar is a scorecard, not a gate** (#426): every member ships with its scorecard and
  the judge reads it.
- **Settings** has four plainly named tabs — Models, Autonomy, Site training, System — each with an
  introduction; the desktop layout no longer overflows. Corpus and Labelling read as sentences, not
  codes.
- `make train` trains the league (`synth.league`); `make train-verify` reproduces every member's
  numbers. Training streams are read one at a time.
- **`make eval` gates every corpus scenario**, not only the pooled aggregate (#429): three storms
  hold almost all of the corpus's pairs, and a split ten-alarm scenario barely moved the pooled F1.
  The judge's corpus suite is likewise the mean over scenarios. `--cold` (parity with v0.2.0) runs
  the fail-safe formula, the only decider v0.2.0 had.
- The test suite runs on the fail-safe formula unless a test asks for a model (`test_model`,
  `packaged_league`), so its verdicts do not depend on which model won a release's training.
- `0027` hands the choice to the judge on an appliance that had chosen the formula or a site model
  (one appended decider row).

### Fixed

- **A model-decided link was not explained on the wire** (#430): the engine stored a trained
  model's per-feature explanation (`0026`) and no route read it, so the console showed the
  formula's three terms — not summing to the score — for every link a model decided. The detail
  route now serves the names once per situation and the contributions per link (`base + Σ terms =
  score`), and "why grouped" names each feature and reads a model's margin in probability.

### Removed

- The formula and the site mode as selectable deciders (`POST /api/decider` answers 409 for them).
- The v0.26.0 "shipped model" Judge view (`shippedjudge.js`), replaced by the league board.

## [0.26.0] - 2026-09-28 — "the model, and the bar it did not pass"

**This release ships no model** (#422). It builds everything a pre-trained model needs to decide
from the first trap, trains one, and holds it to a quality bar fixed before the test was read. The
model missed that bar on its first test reading (7 of 70 checks: it merged more than the formula on
unseen families), was corrected on validation alone, and missed again on fresh test streams (2 of
70, both on heavily concurrent streams: 7 % less repair work than the formula where the bar asks
10 %). Once validation covered that regime, no setting passed it there, so no third reading was
taken (#420, #421). On `make eval`'s hand-labelled corpus, which no training step reads, the same
model separated the two concurrent-incident scenarios perfectly and split five of the other nine
(aggregate pairwise F1 1.000 → 0.388) — validation on generated streams did not transfer (#422).
Every appliance therefore keeps grouping with the additive formula, and the bell says why.

### Added

- **The shipped-model path** (#405, #407, #419): a boosted generalised additive model kind over
  fifteen pair relations, trained by `make train` on generated incidents recorded through the
  appliance's own engine, judged on two whole incident families it never saw, and packaged — only
  when it passes the bar — as a JSON document plus a manifest (dataset digest, seed, commit, every
  trial, every held-out number with its interval and n). Validated field by field on load; never
  code. Every link stores its exact per-feature explanation. **This build packages none** (#422).
- **Two-stage recall, episode memory and correlation clustering** (#418): candidates back an hour on
  the same element, OID parent and learned neighbours; co-failure counted in separate occasions;
  situations joined and merged on average evidence, so one bridge no longer merges two incidents.
- **Autonomy** (#412, inert until a build carries a model — it never acts on the formula): four grades (grouping, naming, closing, severity), off by default,
  attributed to the model, explained, judged by what operators do next, self-suspending below an
  agreement floor, with a kill switch in the top bar of every screen.
- **Site adaptation** (#411, #413; refuses to start without a shipped model, its base and
  benchmark): an in-product hyperparameter search (random search with
  successive halving, seeded, bounded, stoppable, in its own process) fits a site model; a paired
  comparison on the newest labels, plus a do-no-harm benchmark, decides whether it may be switched
  to.
- **`make train` / `make train-validate` / `make train-verify`**, the generator under `eval/synth/`,
  and the evaluation it prints (#408, #409); `train-verify` loads the installed model as the
  appliance does and reproduces every published number exactly.

### Changed

- **The additive formula becomes opt-in once a build carries a model** (#405, #415). The decider
  mode is `shipped` unless an admin had retuned the formula or promoted a model; with no model
  packaged — this build — the formula as configured runs by the fail-safe and the bell says
  *"This build ships no model; one is packaged only when it passes its quality bar."*
- **Settings absorbs the Link scorer** (#414): Correlation, Autonomy, Search and System tabs;
  `#/scorer` still lands on Correlation.
- **Judge & promotion is chart-first** (#414): hand-written SVG charts, each naming its dataset and
  n; generated, site and live data never share an axis; the v0.11.0 record folded below.
- **A cleared situation is held five minutes** for a bounce to rejoin it (#410).
- **Closed situations no longer teach the learner**; its epoch is an hour of stream time (#406).
- `INSUFFICIENT_EVIDENCE` is final for the labels it was computed on, not for the release (#417);
  generated truth trains the shipped model and never enters a site verdict (#416).

### Superseded positions

- "Do not replace the formula with ML" (#415), "synthetic truth never enters the promotion path"
  (#416), "`INSUFFICIENT_EVIDENCE` is terminal within a release" (#417).

## [0.25.0] - 2026-09-26 — "people"

### Added

- **Profile photos** (#402): a round photo per person in the navbar, the People list, a
  situation's history and the account page; initials on a colour when there is none. Re-encoded to
  192 px in the browser (EXIF stripped), re-checked on the server from its own bytes (PNG, WebP or
  JPEG; ≤ 320 px; ≤ 64 KiB), served `nosniff` under a closed CSP and cached once per browser.
- **Display names** (#401), editable by the person and by an admin.
- **Per-person access** (#403): a capability grid, grouped by category, on each person and each
  service token; role baselines in the same grid. Every change is a versioned, audited, restorable
  policy version, and can only narrow.
- **Service token purpose** (#404), a copy button and a working example for the value shown once.

### Changed

- **People & access** replaces Users, Service tokens and Governance (#403); the old addresses open
  the matching tab.
- **Your account** is redesigned: profile (photo, name), password, and what you can do by category.
- An account an admin creates must set its own password at first sign-in (#401).
- A destructive control inside a list row is one small button until opened (`compact`).

## [0.24.0] - 2026-09-26 — "plug and play"

Seven items from the maintainer's third pass. No migration, no new capability, no new route.

### Fixed

- **A maintenance window let every trap through, late** (#397): each raise it had suppressed became
  an alarm and a situation when it closed. Windows now discard what they cover by default; reporting
  what outlived a window is opt-in, and arrives as one situation for the window.
- **The network graph barely moved when dragged** (#399): the drag read a stale view between
  frames, and at 1× the view could not move at all. It now pans 1:1, at every zoom.
- **"— critical of 98 active alarms"** (#398): the count reads 0 once a census has arrived.
- **The top of the active-alarm chart touched the frame** (#398): the axis now has 12 % headroom on
  round steps (100 → 120).

### Changed

- The active-alarm chart is drawn as a Grafana-style stacked series: translucent bands under solid
  edges, labelled dashed gridlines, a hover cursor (#398).
- The estate graph on the Overview is bounded and sits in the narrower column; the "Keeping up."
  line is gone — the card prints a verdict only when something is wrong (#398).

### Added

- **A built-in trap pack** (#400): 15 117 notifications and 115 771 varbind objects from 28
  network vendors' own MIB modules and the standard MIBs, named with no configuration, each
  notification with a default severity from a published category table. The lowest rung of the
  catalogue; free on the ingest path (`make eval` unchanged). Built by `tools/trappack_build.py`.

## [0.23.0] - 2026-09-26 — "the console, round two"

Nine items from the maintainer's second pass over the console. No migration and no new capability;
four read-only API routes. Checked in Chromium at 390 and 1440 px.

### Fixed

- **"What is happening" dropped to zero while alarms were still active** (#393). It counted raises
  per bucket; it now counts alarms **active** at each point, per severity band, as a stacked area
  whose last point equals the severity card.
- **Severity glyphs from v0.21 were still on screen after v0.22** because the console's files had
  no `Cache-Control`. They are served `no-cache` with a content `ETag` and revalidated (#391).
- **The Overview had holes** beside short cards. It is a 12-column grid whose rows are level (#393).
- **The network graph could not zoom** (#394): wheel, buttons, keys, double-click and pinch zoom,
  drag pans, and a find box centres an element. The element panel is redrawn beside the map.
- **Sequence steps showed trap OIDs** where a catalogue rule named the trap (#396).

### Changed

- **Severity is a four-bar level** beside its colour and word, replacing the shapes (#391).
- **Open situations** moved up and summarise New and Open with the six newest (#393).
- **Entities is an inventory** (#395): estate counts that filter, search, organization and sort,
  one row per element with its severity mix, situations, components and last trap; an opened
  element shows its last day, its busiest components, and the evidence behind a disclosure.

### Added

- **Top 10 assets** by active alarms, switchable Critical / + Major / + Minor / All, each with its
  trend (#393). `GET /api/activity/top`, `GET /api/activity/active`.
- **Timeline filters** by organization, element, trap (a name or an OID branch) and situation, as
  query parameters applied in SQL, each shown as a removable chip (#392).
- **A situation's sequence of events** at `#/timeline?sid=N`: the chain in order with offsets,
  the first step marked, and "Copy as text" for the RFO (#396). Linked from every situation card.
- `GET /api/inventory`, `GET /api/elements/{ne_id}/components` (#395).

## [0.22.0] - 2026-09-25 — "the console, repaired"

A repair pass over twenty console items the maintainer found by using the product, not a feature
release. Every item was checked in Chromium at 390, 820 and 1440 px as viewer, editor and admin.
**Prose on the seven screens in scope went from 9 582 words to 1 821** across those 63 views (admin
at 1440 px: 1 089 → 204); what still needed saying moved behind one shared info icon.

### Fixed — defects that misled

- **The Overview's range control reached no query** (F154, #380). Host readings are persisted and
  bucketed in SQL for the window picked; an unsampled bucket is a gap, not a zero.
- **The Timeline's axis followed a row limit** (F155, #381): 1 000 marks spanned 124 s under a
  "24 h" control. Now window-bounded reads; bursts of one trap on one element are one row.
- **During an outage the Timeline said nothing had happened** (F157): re-fired active alarms are
  counted as *re-reported*.
- **Health bars were drawn at the wrong width** — at 390 px, not at all — because another screen's
  stylesheet reused `.meter` (F156). A stylesheet guard now refuses the collision.
- **Renaming a situation promoted it; an operator's split created it `new`** (#382). The lifecycle
  is a table and only attention promotes.
- **Bar values read "1 alarms".**

### Changed

- **Graph** (#383): deterministic layout, keyboard-operable nodes, an element panel, one "Elements
  by load" table. **d3 is removed.**
- **Trap catalogue** (#384, #385): search, a branch browser by OID arc, rules on an OID or a
  branch, a table showing which rule wins, and a bounded, all-or-nothing CSV import. Imported data
  names and grades; it is never evidence.
- **Severity** (#386): one chip — shape, colour, word — on the X.733 scale; `low` is `warning`;
  `unplaced` is its own band everywhere. The Overview charts raises per band.
- **Maintenance** (#389): a detail view with End now, extend and shorten; a running window's
  start, targets and rules are frozen.
- **Correlation health** moved from Situations to Judge & promotion (item 7).
- **Every section hint** in the console renders behind the info icon.

### Pushed back, and what shipped instead

- **Dismiss notifications (item 1)** → a per-user, audited snooze; a security-posture warning's
  snooze always expires and an admin can see who snoozed it (#387).
- **Remove the "raised during maintenance" marker (item 8)** → kept, scoped to faults still active
  and not re-reported since, and acknowledgeable (#388).

### Deferred

- The regional heat map (item 11) is a schematic site map over a canvas or an uploaded image — no
  tile provider — and it is its own release (#390).

## [0.21.1] - 2026-09-24 — "planned work, repaired"

v0.21.0 shipped maintenance windows with every gate green and the screen unusable. An operator
opened it, filled the form, pressed **Schedule it**, and nothing happened — no window, no error, no
sign that the appliance had been asked anything. This release is what that report was worth: two
console defects, one missing stylesheet, and three disclosure defects found by driving the feature
as each role in turn rather than as a test fixture.

### The report, and what each line of it was

| what the operator saw | what it was |
|---|---|
| "the Schedule it button doesn't work" | the form sent `targets: [null]`; every call was a 422 (F149) |
| `[object Object]`, five times on one screen | FastAPI's `detail` is a list of dicts and `ApiError` stringified it (F149) |
| `51020`, `Patch windowminutes either side` | the screen had **no CSS rules at all** (F150) |
| `Owner:` followed by nothing | `me.username`; the session carries `me.user` |
| "Pick at least one host" with a host picked | the preview had 422'd, so the card had no counts |

### Fixed

- **The form submits.** `normaliseHosts()` in `views/parts/mwdraft.js` adapts `/api/entities` at
  the boundary — it serves `id`, the form read `ne_id` — and accepts either spelling and either
  envelope. **F149.**
- **No screen can print `[object Object]` again.** `readableDetail()` in `app/api.js` turns a
  validation body into *"field: message"* sentences once, for every view. **F149.**
- **The maintenance screen has a stylesheet.** ~200 lines: the stepper as a spaced row, card
  padding and line boxes, `not set yet` for an unfilled summary, a ✓ on a chosen host, labels on
  the rule composer, explicit `fill` on the timeline rects (an SVG rect with no fill paints
  **black**, which is what the "solid bar" was), and a narrow-screen block. **F150.**
- **`GET /api/maintenance-windows` counts what it returns.** `total` applied the status filter and
  no other, and ignored the caller's visibility scope entirely — so a device card said *"showing 1
  of 3"* and a scoped viewer's total was a census of the windows they may not see. One WHERE
  clause now builds both statements, and the scope moved **into the query**, where prime directive
  6 says it belongs. **F151, #376.**
- **An idempotency key no longer discloses a window the caller cannot open.** The retry answer was
  the one route on this resource that skipped the scope check; it now answers with the public half.
  **F152, #377.**
- **A scope denial is audited under the action attempted** — `read`, `confirm`, `cancel`, `end`,
  `extend` — rather than all five as `maintenance.window.update`. **F153, #378.**
- The rules card rendered a blank host heading (`target.address`; the field is `target.ip`), the
  upcoming list printed *"1 1 device"* (`plural()` already carries the number), and two lines ran
  together where htm collapsed a newline between expressions.

### Added

- **A *Planned work* card on the Overview.** A running window leads as a sentence, because it is a
  caveat on every alarm count above it; then up to three upcoming rows and a link. It fetches its
  own data and holds its own error state, so a deployment that withholds `mw.read` or an appliance
  mid-migration costs one quiet line rather than the dashboard. **#379.**
- **`tests/test_maintenance_roles.py`** — anonymous, viewer, editor, admin and a service-token
  agent, driven across all thirteen routes of the surface as a permission matrix, then each one
  doing its actual job end to end. The matrix found nothing; the four days found F151, F152 and
  F153, which is the point of writing both.
- `maintenance.window.read` in the audit catalog, written **only** as a denial.

### Changed

- `count_maintenance_windows()` takes the filters `list_maintenance_windows()` takes, and both
  build their WHERE clause from `_window_filters()`.
- `WindowAccess.visible_or_404()` takes the attempted action; `WindowAccess.in_scope()` is the
  scope half, lifted so the create route can ask it too.

### Not in this release

- **No migration, no new capability, no new route.** The served surface moves 146 → 148 and both
  additions are console modules.
- SNMP polling. Still `HANDOFF.md` §1.

## [0.21.0] - 2026-09-21 — "planned work, and the severity that was there all along"

The brief was **maintenance windows**: a target under planned work is not collected by default, and
the exceptions are rules the operator writes. Building it found that the rule had nothing to read.

### The headline measurement (II.1)

In the reference lab, after fourteen cut/repair cycles:

| | before | after |
|---|---|---|
| alarms carrying an X.733 severity word | 29 of 30 | 25 of 25 |
| **rows with a severity placed** | **0 of 30** | **25 of 25** |
| carried a severity, unplaced | 29 | **0** |
| distinct alarms | 30 | **26** (the true fingerprint count) |
| entities named after a severity word | 4 | **0** |

v0.17.1 taught the **census** to read the standard column, which made the Overview's numbers right
and left every row unplaced. A maintenance window's severity rule runs at **ingest**, where there
is no census — so `alarm.severity` would have been NULL for every rule to test. That is why D5
ships in this release rather than a later one (#364, #365).

### Added

- **Maintenance windows.** `maintenance_window`, `maintenance_window_target` and
  `maintenance_window_rule` (`0021`), six statuses, a mandatory IANA zone stored beside the
  instants (#362), and a patch band that widens the window equally at both ends.
- **Per-target collection rules** in three kinds — severity, OID subtree, time slot. **Different
  kinds are ANDed; the same kind is ORed** (#368). An OID rule matches on **arc boundaries, never
  string prefixes** — `…1.1.1.1` does not admit `…1.1.1.10` — and says whether it looks at the
  trap OID or at the varbinds (#369).
- **The state ledger** (`maintenance_ledger`): per `(window, device, class, instance)`, raise seen,
  clear seen, and two instants. Six scalars, **no varbinds, no severity, no payload** (#371). A
  fault raised inside a window that never clears surfaces when the window closes; one that cleared
  inside it does not.
- **`/api/maintenance-windows`** — list, read, create, update, preview (dry-run through the same
  code the form uses), confirm, cancel, end now, extend. RFC 3339 with an explicit offset always;
  **a naive datetime is rejected**. Idempotency keys, machine-readable refusals naming field and
  rule, `Literal` enums so `/openapi.json` carries the permitted values.
- **Organizations** (`0020`, `/api/organizations`): every network element belongs to one, seeded
  with a single default. **Attribution, not isolation**, and the migration says so in a banner
  (#366, #367).
- **`/api/timezones`**: 114 curated cities over 94 canonical zones, plus a **startup self-check**
  that resolves every one against the `tzdata` the running image actually has (#363).
- **The Maintenance console**: a four-card form opened one card at a time, an upcoming list of the
  next 5/10/20, a hand-written SVG timeline drawing the window and both patch bands, and a marker
  on every device and situation under planned work — **visible to every role**, with the details
  following visibility.
- **`alarm.severity_source`** (`0019`): `standard`, `learned` or absent. Provenance, never a guess.
- **`POST /api/entities/{ne_id}/organization`** (admin): move one element between organizations.
  Without it an organization is a row nothing can be put into and D1 is a column whose only
  reachable value is its seeded default.

### Fixed

- **Severity is placed at ingest from the RFC 3877 / X.733 column** and wins over the learned path
  (#365). The learned path is unchanged and still runs second.
- **The severity varbind is no longer promoted to the entity role** (`0019`,
  `varbind_profile.speaks_severity`). It was the most-observed varbind on every NE, so it crossed
  the promotion floor first and won uncontested as the lowest-scoring of five candidates; the dedup
  instance then became a severity word and **six ONUs collapsed into one alarm row**. `0019`
  withdraws the role where every promoted key is an X.733 token.
- **The census read is 3.7× cheaper**: 5 105.2 µs → 1 374.8 µs over 737 active alarms.
- **The maintenance marker reaches the screens (F146).** The component and the query were both
  written and **neither end was wired** — no route served a marker and no view rendered one, so
  IV.3's *"visible to every role"* was documented and did not happen. It is v0.16.3's `ne.label`
  again, found by `vulture` rather than by a test, because every marker assertion ran over a
  fixture instead of a response. Markers now ship on `/api/entities`, `/api/entities/{ne_id}`,
  `/api/situations` and `/api/situations/{sid}`, with `SurfacedMark` beside the member instance,
  and the test that would have caught it drives a real window through a real viewer.

### Changed

- `models.py` splits mechanically at the 400-line guard and **re-exports by identity** (#374).
- `crosscutting/rbac/` splits the route map out of the capability table, same rule, same guard.
- `docs/plans/releases.md` is brought current — v0.19.0 and v0.20.0 had no row at all, and v0.16.8
  still claimed `maintenance-windows` (#375).

### Found by the live pass

A real process, a real UDP socket, a real database and a real Chromium found two defects that no
test in this repository could have:

- **The time-zone search was not accent-blind (F147).** Typing **`Brasilia`** returned nothing —
  the one city the brief names most often, unfindable from an ASCII keyboard, in the feature whose
  premise is mandatory time zones. `timezones.fold()` now folds for comparison only; what is shown
  is still `Brasília` and what is stored is still `America/Sao_Paulo`.
- **A surfaced fault belonged to no situation (F148).** `POST …/end` answered `{"surfaced": 2}` and
  the console showed nothing, because Situations is the only view that lists alarms and it lists
  them as members. II.2 was true of the database and false of the product. Each surfaced alarm now
  opens a **singleton** situation — never correlated, because it carries nothing to score — and the
  engine's own membership map is updated with it, so the element's next real trap joins that
  situation instead of opening a second.

### Not in this release

- **D3, basic SNMP polling.** It slips to **v0.21.1** rather than ship below the security minimum
  II.6 defines (#373). `HANDOFF.md` §1 carries the plan. The placeholder capabilities `poll.read`
  and `poll.write` and the `poll.target.update` audit action are **removed**, not left: a
  capability with no route behind it is a promise of a feature nobody built.

### Cost

**+82 ns per trap** on an appliance with no windows, or with windows on other elements — one
dictionary lookup, no query, no lock, no I/O. A suppressed trap is *cheaper* than a collected one,
because it writes no alarm.

## [0.20.0] - 2026-09-21 — "the value is the control"

The brief was the operator's own reading of what v0.19.0 shipped: *"the Overview needs to be more
compact, direct and intuitive"*, *"the user doesn't want to know all that — they want to know what
to do right away"*, *"instead of clicking on a specific action button, it would be more intuitive
to simply click on the device to change its name"*, and, marked **extremely important**, *"the
database needs optimization to prevent waste and improve integration with the UI"*.

### The three measurements

| | before | after |
|---|---|---|
| sink rows on identical traffic (F143) | 29.1 MB | **3.5 MB** |
| Overview activity chart, per load (F144) | 108.5 KiB | **0.2 KiB** |
| one 1 051-member situation (F145) | 1 843.9 KiB / 73 ms | **1 028.3 KiB / 40.7 ms** |

**F143** — the sink wrote one row per evaluated pair with no per-situation cap, so a storm's rows
grew with the square of its membership while the bag that can ever be built from them is capped at
256 pairs. 99.3 % of what was written could never be drawn on. **F144** — the activity chart asked
for a thousand alarm marks and counted them in the browser, so the window it drew was whatever
those thousand happened to span rather than the window it was captioned with. It counts in SQL now
and covers the range the operator picked. **F145** — every link carried its decomposition twice,
once as the three stored columns and once as a `terms` list rebuilt on every read: 194 bytes per
link, 5 240 links, held for as long as the card was open. The names are built in the console now,
where `TERM_LABEL` and `TERM_KEY` already knew all three.

### The Overview

Two panels per row (`.grid-2`, one column below 900 px, so the phone layout is unchanged). A
**time range** at the top — 15m, 1h, 2h, 6h, 12h, 1d, 3d, 7d — that drives the activity chart and
is remembered in a cookie beside the theme and the sidebar, because ADR #172's *"no `localStorage`
anywhere"* is an absolute and `tests/test_security_ui.py` refused the first draft that forgot it.
"Where it is happening" and "Busiest 5 elements" merged into one estate panel; the two
learned-from-the-stream counters folded into the open-situations card; the model line moved down
from above the alarm summary.

### The situation card

**One decision bar above the member table.** The promote was a strip of its own, the verdicts a
second strip below the judged note and the bulk clear a third block — three rows of buttons around
one table, which is why the clear *"felt completely tacked on"* and the promote *"disconnected"*.
`.fb` keeps its exact membership (the controls that assert something about the grouping, and what
the judged disclosure folds); the bar is around it.

**The value is the control.** The device, the class and the severity are each wrapped in the
button that declares them, with a dotted underline at rest so an operator who never hovers still
sees it is editable. The three `Declare element` / `Declare class` / `Declare severity` buttons are
gone from the actions cell, which now holds the hand-clear alone — a hand-clear has no value to
click.

**"Why these were grouped" is one disclosure, closed.** Its closed state carries the verdict —
the band, in a sentence, computed from every link — because that is the one bit that changes what
the operator does. Everything else is one press away, and it is *one* press now rather than two:
the per-link decomposition had a disclosure of its own nested inside the section.

**Restructure is a selection, then a destination.** Tick members, then `Move N elsewhere` or
`Merge another situation in`; either opens a list of the situations that exist, filtered by id or
name, with `A new situation` as the first row of the move list — which is what an operator-split
is. The two typed situation-id fields are gone. This section had **no rules in the stylesheet at
all** until now.

`Split (wrong grouping)` reads `Grouping is wrong`. It is renamed and **not removed**: `split` is
the name of the route, and a console offering only `confirm` would feed the correlator a corpus
with no negative evidence in it. The DOM harness locates both verdicts by class now, so a future
rewording costs a label and not four scenarios.

### Structure

`store/timeline_models.py` and `engine/dataset/sweep.py` came off `store/read_models.py` and
`engine/dataset/capture.py` at the 400-line guard, each on a seam the parent's own header already
drew. Migration `0019` is not needed; `0018`'s indexes are still the ones the dataset reads use.

## [0.19.0] - 2026-09-20 — "the operator's day"

The brief was to **use the appliance the way its operator does**: set it up from the boot banner,
point real traffic at it, work the queue with three people over several shifts, and fix what hurt.
Five defects came out of driving it that no test in this repository could have found, and the
worst of them merged an entire estate.

**The headline defect (F138): seventy independent failures became one situation.** Seventy devices
on distinct addresses, four vendor arcs, one card failure each — every incident separate by
construction. The appliance produced **one** situation of 140 alarms: 650 links, **580 between
different devices**, and **492 of the 650 carried by class affinity**. Every device raised the same
two trap classes, so `A[c_i, c_j]` climbed, and after a few dozen `0.294 + 0.220 = 0.514` cleared a
`0.50` threshold for any two of those alarms anywhere in the estate. A situation is a connected
component, so one chain of defensible links swallowed the lot.

This is [F76](docs/findings.md) one term over, and v0.18.0 measured exactly this repair and found
it changed nothing — on ten scenarios of two to four elements each. Seventy have a failure mode
four cannot exhibit. **Class affinity is now withheld when the two alarms are on different network
elements and `E` is exactly zero**, which is where the appliance has learned nothing whatever
connecting them. The same replay after the fix: **70 situations, two alarms each, zero cross-device
links**, and the whole shipped corpus **unchanged on every metric** (#353).

### The models stopped being prose

The Judge screen carried a heading reading *"Not drawn, because nothing measures it"* over the loss
curve, and the Labelling screen said the corpus figures were *"deliberately not computed here"* and
pointed at a `make` target needing shell access. Both were honest and both answered the wrong
question.

* **The optimiser records its loss now** (#355), so the curve is drawn rather than explained. On a
  separable fixture it runs 0.693 — `ln 2`, the coin-flip baseline — down to 0.061 over 21 points.
  Old rows are `NULL` and are not back-filled: those fits happened and nobody recorded them.
* **The Overview leads with one line and one bar**: *"The built-in formula is deciding. Your
  judgements are 12 % of the way to training a model."* Behind a click: the four registered floors
  as bars, the curve, and — for an admin — the two controls.
* **The bars are live.** A verdict moves them on the very next read (5 → 6, measured), because the
  census is cached against the row count and highest id of the tables a judgement writes rather
  than read off a training run that happens every five minutes (#356).
* **An admin can register the appliance's own fit from the console** (#354) and then ask the
  server to hand correlation over. Registering is not promoting: the judge still re-derives every
  floor, the power condition, the sealed holdout and the verdict. **The request body names a run
  id and nothing else**, so it cannot assert a model this appliance did not fit — the same
  construction `POST /api/promotion` uses, one table earlier.

### A query that took three minutes to return nothing (F140)

`gesture_positive_pairs` matched alarm ids in both orders as an `OR` inside a join, which no index
can serve, against a table with no index on an alarm id at all. On 222 050 sink pairs: **176.550 s,
returning 0 rows** — on every training tick. Migration `0018` adds the two indexes and the query
became a union of two indexable joins **in the same commit**, because neither half is worth
anything alone:

```
                   OR in the join     UNION ALL
without the index     176.550 s        220.591 s
with the index        175.345 s          0.003 s
```

### What an operator actually looks at

* **The health charts are readable** (F141, F142). CPU and memory ran at 5 % against a fixed 100 %
  ceiling — a flat line along the floor — so a percentage axis now takes the smallest band that
  contains the data and **prints its ceiling**. Charts were blank for the first ten minutes after a
  restart because buckets were sized against the ring's capacity rather than the readings taken;
  they now appear from the second reading. Axis ticks were rendering as `09:36:3309:37:03`.
* **The database has its own chart**, in megabytes beside the filesystem's percentage — "Storage"
  is the disk, and an operator reading 89 % could not tell how much of it was this appliance.
* **The panel answers its own heading.** *"Is the appliance keeping up"* now carries a one-line
  verdict above the charts, by the same rule and in the same three tones as the grouping verdict.
* **Captions say what is measured, not which endpoint served it.** `/api/stats.resources — the
  host's memory` became `this host's memory`, on the screen an operator opens first.
* **"Storm" is reserved for a storm** (F139). Seventeen situations in a live queue were all named
  `Storm -> …`, including groupings of two. The threshold is `STORM_ALARMS`, the count the engine
  already damps learning at, with a test pinning the two together.
* **`23 quieter elementsare not drawn`** — F112's missing space, third occurrence, found by
  reading the rendered page rather than the template.

### Screens that had stopped being true, and two that had stopped earning their place

* **The Judge screen no longer says the loss curve cannot be drawn.** That heading was correct
  until this release recorded the measurement; leaving it up afterwards would have been the same
  dishonesty in the other direction. The two absences beside it — a residual distribution and
  per-fold results — are unchanged and still named.
* **Labelling no longer says the corpus figures are "deliberately not computed here"** and points
  at a `make` target needing shell access. The objection behind that was right — a second
  implementation of the counts would be a second source of truth — and the answer is to call the
  *same* function, which is what the card now mounted there does. What genuinely stays offline is
  the shadow **verdict**, and that is still said plainly.
* **The decision comes before the analysis on a situation.** *Confirm* and *Split* sat below the
  per-term breakdown, so judging a grouping of 1 051 alarms meant scrolling past the member table
  and the breakdown to reach them.
* **Two on-demand panels left the foot of the Overview.** Each rendered *"Not computed yet"* beside
  a `Compute now` button — two dead boxes at the end of the screen an operator opens most. *Judge
  and promotion* is answered live by the model line at the top of the same page; *what capture is
  holding* is the Corpus screen's whole subject.

### The gates

**2 064 passed**, coverage **95.59 %**, `mypy --strict` clean on 226 files, ruff clean, vulture
clean, **79 DOM tests executed**, `make eval` with **no gated regressions** and every metric
identical to v0.18.0. Schema 16 → **18**. Still **five runtime dependencies**.

One guard was made less brittle rather than updated: `test_no_server_derivation_reaches_operator_name`
pinned a line number and went red when an unrelated constant was added above the method. It asserts
the property — one writer, in that file — because a guard that fails for a reason it does not care
about teaches people to update it without reading it.

## [0.18.0] - 2026-09-19 — "the audit"

Not a feature release. The brief was *use the product, find what is broken, fix it* — so the
headline is a count: **nine defects found by driving the appliance, of which six no test in this
repository could have found**, and one of them made a flapping link invisible.

**The headline defect (F134).** `CLEAR_PAIR_SEEDS` ships `linkDown → linkUp`. The alternation
learner registered the **inverse** of that pair as soon as a `(device, instance)` alternation
happened to begin with `linkUp` — the ordinary case for an appliance deployed while a link is
already down. From that moment every `linkDown` trap was dispatched to `_handle_clear` and no
alarm was ever raised for it again. Measured on a real appliance over UDP: eight traps ending in
`linkDown`, **0 active alarms**. The link was down and the console said the network was clean.
The corruption was durable — both directions were written to the `edge` table — so a code-only
fix would have come back on the next restart. After the fix, the same replay: **1 active alarm**.

**F76 is closed.** `eval/corpus/dual_incident.json` has described itself as *"two unrelated
incidents … must stay separate"* since v0.15.0 and they did not; a test pinned the wrong answer
on purpose, saying what to replace it with. The scorer no longer applies *learned* cross-element
affinity to a pair on two different elements whose trap OIDs sit in different enterprise subtrees
— `same_oid_root`, the fourth feature `PREREGISTRATION-0.9.0.md` §2.3 registered in v0.9.0 and
which went unimplemented for nine releases for one recorded reason: it needed an edit to
`correlate.py`, whose bytes were pinned. **The v0.18.0 brief withdrew that pin.**

Measured over the whole corpus: `dual_incident` `pairwise_f1` 0.6364 → **1.0000**, `ari` 0.0000 →
**1.0000**, `over_merge_rate` 1.0000 → **0.0000**; the other nine scenarios do not move on any
metric and `under_merge_rate` stays 0.0000 on all ten. Corpus-wide `over_merge_rate` 0.0312 →
**0.0000**. A score threshold could not have done it: the seven cross-incident links scored
0.5857 to 0.7243 against within-incident links at 0.6161 to 0.7684, overlapping, with one pair
either side of the boundary at 0.7134 and 0.7131.

**This is a declared correlation behaviour change**, so `make eval`'s stdout hash moves —
`c2e8a0ce…` → `c75b42aa…` (the intermediate `ecab6c45…`, before the baseline was re-cut, is recorded here because the printed table carries the baseline's own numbers, so the re-cut moves the hash a second time) — and the baseline is re-cut with its reason in
`eval/baselines/REBASELINE-LOG.md`.

### The appliance can see itself (Part II)

Nothing measured the running scorer. `GET /api/correlation` now answers *"is the correlator doing
a good job right now?"* without an offline report: accept rate, the score distribution against the
threshold, how many decisions land within 0.05 of it, which of the three terms carried each link,
merges per activation, and the subtree refusals — each **lifetime and over the last 500
activations**, because one number cannot say whether a figure is normal.

**On screen it is one line on Situations, and the detail is behind a click.** It shipped first as
a whole view and that was wrong: Situations already explains *this* grouping, and an operator
wants the *result* — whether what they are looking at is trustworthy — not a second screen of
metrics. So the answer is a sentence above the list (*"Grouping looks steady — 2.6 % of decisions
were close calls"*), and the panel is not in the DOM until it is opened.

It found something immediately. On four replayed scenarios: learned entity affinity carried
**518 of 520** accepted links. That is F58's arithmetic, visible in the product for the first time.

**It is not evidence.** Nothing is stored, no promotion path reads it, and the screen offers no
control that records an opinion.

### The newcomer path (F128, F129, F130, F131, F132)

`tools/trap_replay.py` bound each simulated source under `contextlib.suppress(OSError)`. **Eight
of the corpus's twenty-five source addresses are TEST-NET-3**, which no host has an interface in,
so `make replay SCENARIO=dual_incident` delivered its four devices as **one**, on every machine,
every time — and the appliance then merged them correctly, because on the wire they were one
device. `tests/test_operation.py` carried a private rewrite that worked around this, so the one
test that drives that scenario over a socket could not see it. The rewrite now lives in the tool
and the test calls it.

`testbed/Dockerfile.ne` could not be built: the root `.dockerignore` excluded all three of its
COPY sources. `docker compose config` parses YAML and never reads `.dockerignore`, which is why
v0.17.0 shipped it. Fixed, with a guard that derives every Dockerfile's COPY sources and checks
them against the ignore file — no daemon required, because a guard that needs one is a guard
that skips.

The lab now picks a free port when its default is busy and says so; `control.py` finds the
running lab through a descriptor instead of printing a hardcoded `8080`.

### What was deleted

* **`TRAP_PATH_HASHES` and `TRAP_PATH_BODY_HASHES`** (173 lines) — they protected the ingest path
  from casual edits, the brief withdrew byte-pinning by name, and they could not tell a comment
  fix from a blocking `open()`. Replaced by the constraint the brief keeps: a guard that reads
  `datagram_received` and fails on an `await`, a lock or an I/O call, with a control proving it
  can fail.
* **`test_score_link_body_is_unchanged_by_the_capture_change`** — a source-text hash policing one
  sentence of v0.8.0's build prompt, ten releases past. Replaced by a behavioural parity test
  that checks the *number* rather than the text.

### Also

* `shadow_opinion.same_oid_root` recorded a hardcoded `0` for nine releases — not empty, which
  would have been honest, but **wrong**, and no reader could tell. It now records the pair.
* A count chart's header printed its **last bucket** and called it the reading (F133): the
  Overview said `resolved 1` beside three resolved columns. A `column` series now reports the
  window total and a `line` series its latest sample, and the header says which.
* `eval/baselines/v0.2.0.json` was both an immutable historical record three tests assert against
  **and** the file `make eval-baseline` overwrites (F136). The first release to re-cut a baseline
  since that target was added found it. Split into `current.json` and `v0.2.0.json`.
* `learn.py` split at the 400-line guard: the two alternation learners answer *"which class turns
  this one off?"*, which is not the affinity matrices' question. `ui/app/charts.js` split at the
  module-graph ceiling: `Bars` and `Map` compare things to each other, `Series` compares a thing
  to its own past.

### What was measured and left alone

* **The snowball is refuted.** Three configurations, none of which grows: a cycler with its own
  situation forms a fresh one per re-raise and each resolves; a cycler sharing a never-closing
  situation stays at two members; with the structural bridge in place it grows **once** and then
  stops. The situation stays open and does **not** swallow. What was really wrong with repeating
  alarms is F134.
* **The idle-close decision (v0.16.2) is upheld.** A situation holding an active alarm is not
  resolved, is badged `stale`, is counted in an operator warning and can be closed by hand. The
  measurement above says it does not grow, so the population it leaves is bounded.
* **The gates**, all after the last change: **2048 passed**, `mypy --strict` clean on 252 files,
  `ruff check` and `ruff format --check` clean, **79 DOM tests executed** (not skipped), bandit
  and `pip-audit` clean, coverage **95.59 %**, wheel and sdist installed into a clean venv and
  the appliance booted through all 16 migrations from it.
* **The architecture is unchanged and still a real structure.** v0.17.0's measurement, repeated:
  `engine/` is six domains with **15** cross-domain edges, one 2-cycle (`dataset ↔ model`),
  `correlate` a pure sink, and `store/` 26 modules with **0** imports of `engine/` or `api/`.

## [0.17.1] - 2026-09-15 — "the alarm vocabulary"

The appliance had been receiving the word `critical` since v0.8.0 and refusing to use it. This
release reads it, says where every severity came from, and lets an operator overrule any of it.

**The headline number.** On one `make lab-demo` during a live cut: **0 placed / 14 unplaced** became
**13 placed / 1 unplaced**, every one of the thirteen labelled `standard`. After one operator gesture
on the remaining alarm: **14 placed / 0 unplaced**, `declared 1, standard 13`. `make eval`'s stdout
hash did not move — `c2e8a0ce…` before and after, checked against a stashed tree.

**What the release is not.** No vendor rows, no vendor MIB file, no severity anybody invented.

### The standard read (#337, #338, #340)

`known_oids.standard_severity` reads the X.733 perceived-severity word a trap carried in its own
varbinds. **This asserts nothing about any vendor**: the device transmitted the word, ITU-T X.733
defines that word as a perceived severity, and the appliance believes the device about its own alarm.
Its provenance is `standard`.

Precedence is **declared > standard > learned**, resolved at *read* time in `store/read_models.py`
consistent with #315 — so the trap path is untouched, its content hashes are intact, there is no
migration and no per-packet cost. An operator's declaration outranks both, because a severity read
out of a standard column is knowledge and not consent (`PREREGISTRATION-0.10.0.md` §6).

**The read is keyed on the value, not the OID.** The intended design keyed on RFC 3877's registered
column; `www.rfc-editor.org` and `www.iana.org` both answer 403 to the environment this was built in,
so every OID-keyed row would have carried a citation nobody here could open. Keying on the value
needs only the vocabulary already shipped — and works at whatever OID a device chose.

`unplaced` stays a first-class count. A trap that carries no severity word, matches no bundled row
and has no declaration is still unplaced, counted, and rendered `—`.

### The console (#341, #348)

The Overview's severity band now reads *"14 placed, 0 not placed — 13 read from the word the trap
carried, 1 from an operator's declaration"*, and its source line names the whole precedence chain.
The arms are derived from the payload with a fallback to the raw key, so a later release that adds a
fourth source shows it without that file being edited.

Driven in Chromium against a live lab appliance, three roles at 390/820/1440: zero horizontal
overflow, zero console errors. `POST /api/labels` as **viewer** is refused `403 insufficient role`.

### What was refused, and why (#339, #343, #346)

- **No vendor rows.** Every one would have rested on an OID unverifiable against any reachable
  source, dressed in a citation nobody could open. A table of plausible-looking OIDs with
  real-looking references is worse than no table: it is *a severity asserted on a vendor's behalf*
  wearing the costume of the fix.
- **No renaming of alarm classes.** The maintainer asked for three verbs — rename, re-grade,
  override — and this delivers two. Stated plainly rather than implied by silence.
- **The ALARM-MIB column is used and not named.** A draft called `1.3.6.1.2.1.118.1.2.2.1.4`
  `alarmActiveResourceId`; RFC 3877 is unreachable from here, and a citation nobody checked is the
  defect this release exists to close.

### Citations, and a guard that found more than it was written for (#344, #347, F125)

Every bundled table in `known_oids.py` now carries a source in `BUNDLED_SOURCES`, and the guard
**derives its subject from the module**. Written as a list it would have covered the one table anyone
was thinking about; derived, its first run named four more. Writing those citations caught an error
in an existing comment: `STANDARD_TRAPS` was labelled "RFC 3418", which is wrong about three of its
six entries.

`tests/test_supply_chain.py` proves **no vendor MIB file is in this repository**, by what files
*contain* — an ASN.1 module signature plus an SMIv2 macro — rather than by what they are called. A
MIB renamed `notes.md` with no MIB extension fails it by name.

### Findings

- **F125** — four bundled tables shipped public data with no citation; only the fifth was noticed.
- **F126** — with the standard read in, the lab placed *everything* and `unplaced` read 0. True, and
  a claim about a corpus chosen to make it true. The lab now raises one rectifier fault that carries
  no severity at all and never clears, so both halves of the census are visible (#345).
- **F127** — `ui/app/format.js` had **228 bytes** of headroom under the module-graph ceiling and
  nothing said so. Routed around, not fixed: the vocabulary moved to its only consumer and
  `format.js` is byte-identical.
- **F116** is still open and still visible: the unplaced row reads *"1 alarms"*.

### Verification

2 004 tests. `make test` reports **96 %** over **8 923** statements — and that number **does not
cover `testbed/` at all**. Adding `--cov=testbed` gives **9 266** statements at 93 %: the lab
contributes **343** statements of which **36 %** are exercised, because `run_local.py` and
`ne/agent.py` are subprocess entry points the suite drives as processes rather than imports.

Four injections, each red, with a behaviourally-neutral control that stayed green: a fabricated
default severity; the precedence inverted so the appliance outranks the operator; a provenance the
build does not know silently dropped; an ungraded band printing `0` instead of `—`.

## [0.17.0] - 2026-09-14 — "the foundations"

Three movements, in the order that made each one safe: prove what the safety net can see, change
what measurement said was worth changing, and build the lab that was missing.

**The headline numbers.** **22 seconds** from a clean state to a correlated fibre cut visible in the
console — and **zero files moved** with the behaviour record unchanged across them, because
measurement said the package tree had no named cost to move.

That second number is the release arguing with its own brief, and it is the honest answer. The brief
asked whether `engine/` earns 59 files. Measured: its six domains form a near-DAG — `correlate` is a
pure sink at 28 import edges in and 0 out, `operate` and `report` pure sources, one 2-edge cycle
between `dataset` and `model`. `store/` is a data layer, not a second domain layer: 23 of 26 modules
hold SQL and **zero** import `engine` or `api`. Part VIII decides it — *no named cost, no move* — and
Part VII.7 forbids a rename whose only argument is taste. So nothing moved, and the effort went where
the measurements pointed instead.

### The safety net (#324, #325, #327)

`make eval-baseline REASON="…"` **refuses to run without a reason**, checks that before the
two-minute replay, and appends the digest it replaced beside the digest it wrote — plus every
aggregate metric that moved — to `eval/baselines/REBASELINE-LOG.md`. A pinned baseline exists to
answer *did this change behaviour when I did not mean to?*; it is not a reason the corpus may never
grow, and before this the only way to grow it was an edit no reviewer could tell from a behaviour
change that was papered over.

**Both instruments were measured rather than trusted, and both are narrower than their reputation.**

| Injection | `make eval` |
|---|---|
| every pair forced unlinked | **red**, `bb890b78…`, two gated regressions |
| class-affinity term halved | **identical** — no link crossed the threshold differently |
| the `W_T` constant changed | **identical** — live weights come from the seeded `scoring_config` row |
| the corpus directory moved | **identical** — so the restructure needed no re-baseline |
| one scenario added | **moved**, `28b77470…` |

So the corpus is now pinned by a path-and-contents digest with its scenario and event counts
(#327) — the instrument `make eval` is not, since a digest over bytes is insensitive to nothing.
And the behaviour record's blind spots are declared where the next release reads the instrument: it
drives **nine query parameters across four routes with no query string**, `q` — v0.16.1's
server-side search — among them. The live set is **derived** from `route.dependant.query_params`, so
a parameter added to a route goes red until someone drives it or declares it.

### Guards that derive their sets (#326, F119)

`tests/test_structure.py`'s `SUBMODULES` was a hand-written list of **84 names against a package of
128**. The 44 nobody checked were every module of `engine/dataset/`, `engine/model/`,
`engine/evaluation/` and `engine/report/` — **four of engine's six domains**, `engine.dataset.capture`
on the trap path among them. The rule was right and the list was a third short, which is F112 and
F113's shape at 34 entries. The set is read off disk now; `test_every_submodule_resolves` went from
84 parametrized cases to **128**.

**F119**: the guard whose stated job is *"the UI tree is enumerated"* compared the console's top
level as `top_level - {".well-known"} == {…}` and checked that directory's contents under an `if`.
Subtracting an absent member is a no-op, so it passed whether `ui/.well-known/` was there or gone —
and it holds RFC 9116's `security.txt`, a **served route**. Moving the directory away left the
pre-fix guard green and makes the repaired one red.

**F118** and **F120** are recorded and open: the 400-line module guard covers `src/` and `ui/` and
not `tests/`, where **31 of 90 files** are over it; and the release-claim guard reads markers, not
prose, so `docs/README.md` had disagreed with the release table for four releases on two of three
rows.

### `testbed/` — a two-host fibre cut you can trigger while watching it (#329-#334)

Two simulated GPON OLTs with **different addresses** send genuine SNMPv2c trap PDUs at an
unconfigured appliance. `python testbed/control.py cut` and the span goes down, the ONUs storm behind
it, the appliance collapses them into one situation and **names it itself**. `… repair` and it clears.

Measured from database queries, not log lines: `/healthz` in **1.0 s**; three cut/repair cycles in
**128 s**; `SELECT DISTINCT ip FROM device` → `127.0.0.2`, `127.0.0.3`; one situation of **24
members** across both devices, `derived_name = "Storm -> 127.0.0.2 and 1 more"`; **25 of 25 alarms
cleared**, all five situations `resolved`; mid-cut `severity_census` → `active: 25, unplaced: 25,
placed: {}`.

The scenario uses the **standard** `linkDown`/`linkUp` pair for the span and a **vendor** arc for the
ONUs, deliberately: the span clears on the first repair from `CLEAR_PAIR_SEEDS`, and the ONU pairing
has to be *learned* — `CLEAR_CYCLES_TO_LEARN = 2`, so from the third cut those clear too. That
progression is the product's thesis and `make eval` cannot show it, because the harness replays each
scenario once.

**A scenario cannot carry ground truth.** Not *does not* — the loader refuses a `truth` key at any
depth, so generated traffic has no label to leak. The walk is recursive because the corpus keeps
`truth` inside each event; a top-level check would accept a labelled corpus file copied in.

No new dependency (five, unchanged), no new route, no migration (`0016` still head), no `/api` change.

### CI: four jobs, and the four things it never ran (#335)

The 74 DOM tests **never ran** — collected and skipped, because the runner had no Node, and a skip is
not a failure. Coverage was measured and thrown away. The image was never built. The appliance was
never started. All four are in, in four parallel jobs; the console job **fails on the word
`skipped`**, so the exact state CI was in for five releases is now red.

### Not in this release

`v0.17.1`'s vendor severity defaults — the seam is left, and its three open questions are recorded
**as questions** in `docs/plans/releases.md` (principle 8). No vendor MIB file enters this
repository, in this release or the next.

    make eval          c2e8a0ce…8b9b6f26   unchanged since v0.7.0
    behaviour record   acd2763b…9f2d2bae   unchanged, byte for byte
    trap path          5 modules, byte-identical by hash
    suite              1984 passed (from 1891)
    make dom           74 executed
    coverage           95.52 %
    mypy --strict      clean, 248 files
    ruff / format      clean, 286 files
    migrations         0016, user_version 16 — no new migration

## [0.16.7] - 2026-09-13 — "severity, and the number it refuses to invent"

The Overview has eight charts and, until this release, **answered no question about how bad
anything is**. *"How many critical alarms are active right now"* was on no screen in this console.
It is now the first thing on the first one — and on the corpus this repository ships, what it
answers is **not measured**, which is the release.

```
                                              before              after
  screens counting alarms by severity              0                  1
  severity bands on the Overview                   -                  6
  .stat tiles on the Overview                      4                  2
  words of prose on the Overview (admin)         122                114
  charts on the Overview                           8                  9
  DOM tests executed                              69                 74
  new routes / route parameters / migrations       -            0 / 0 / 0
```

### Phase 0 measured what could be counted before anything was drawn

**Ten corpus scenarios, replayed separately over real UDP into ten fresh databases: 2 119 alarms,
2 119 with `severity IS NULL`.** No scenario this repository ships produces one confirmed severity.

**The cause is not the vocabulary.** `varbind_profile.role` never once holds `severity`, so the
learner does not reject a candidate — it never nominates one. Gate one (200 observations of a
varbind on an NE) *is* reachable. Gate two is `confirm_ordinality`, which validates a candidate
ranking against **observed alarm lifetimes**, and a lifetime needs a close: the corpus closes
**one alarm in ten scenarios**. Severity is unknowable here because nothing ends — a property of
the corpus, and v0.17.0's work (#314).

**A declaration does not fill the column.** Measured end to end against a booted appliance:
`POST /api/labels {kind: severity}` returns 200 and writes `label(kind='severity')`; `alarm.severity`
afterwards is **1 716 of 1 716 still NULL**. Precedence is a read-time decision (#284), so the
census resolves declared-then-learned in one join (#315).

### Added

* **Active alarms by severity, on the Overview, above the fold at 390 px** (#312, #318). Six rows
  in scale order: critical, major, minor, low, `indeterminate`, and **not placed**. Four encodings
  per row — glyph, position, bar width, printed count — so it reads in greyscale.
* **`GET /api/stats` and the `/api/events` stream carry a nested `severity` census** (#316):
  `{active, placed: {rank: n}, unplaced, vendor_scaled, declared}`. **No new route, no new route
  parameter, no migration.** Measured on 1 716 active alarms, 25 runs: **0.563 ms** median for the
  resolved query against **0.387 ms** for the learned-only one.
* **The estate map links to the Graph screen** (#317), which is decision 5's answer. Measured:
  `edge` holds one `kind='device'` row at weight 0.0 on the three-scenario estate, so a topology on
  the Overview would draw two unconnected circles.

### Changed

* **A band the appliance has not graded reads `—`, not `0`** — prime directive 1 at the place it
  is hardest to hold. `0 critical of 1 684 active alarms` rendered in display type over an estate
  whose every alarm had been refused, with every assertion green. Once something *is* placed, an
  empty band reads `0`, because that emptiness is measured. Both states are asserted, each as the
  other's control.
* **`views/parts/pulse.js` split at the subject** (#318): 17 095 → 7 517 bytes, with
  `views/parts/keeping.js` (11 100 B) taking the appliance's own half. `pulse.js` is about the
  network; `keeping.js` is about the appliance.
* **`format.js::band` is the one place a rank becomes a name**, so the census panel and an alarm's
  own pill cannot disagree about what rank 3 is called.

### Removed

* **"Your labelling" on the Overview** — a heading, a 24-word paragraph and two stat tiles counting
  situations an editor could judge, on a screen with nothing to do about them. The Labelling screen
  answers the same question with the situations in front of the operator.

### Fixed

* **F114** — `test_the_four_named_quantities_are_drawn_as_four_and_never_composed` passed while a
  fifth chart titled **"Gate score"**, plotting the mean of the four, rendered on the Judge screen.
  Two causes: the count was `== 4` over charts *already known by name*, so a fifth of any other name
  never entered the set; and the composite refusal was a **denylist** four words long. And its scope
  was one file, while `verdict.js` declares the same four. Both repaired by **derivation**, and the
  guard's scope is now demonstrated by two tests of its own.
* **F115** — `/api/stats` and the `/api/events` stream **assembled the same payload twice**. They
  agreed until this release added a key to one of them; the console reads the other. One
  `api/livestats.py` now serves both.

### Known

* **F116** — `unitText` prints `1 alarms`. Open: it is a grammar defect in the shared chart
  vocabulary and moves every chart in the console, so it belongs in a commit of its own.
* **Severity over time is not drawn**, and the column, the query, the route parameter and the
  precondition a later release needs are written down instead (#313). `alarm.first_seen` spans
  **1.14 seconds** across the whole estate and `cleared_at` is non-null on **none** of it.

## [0.16.6] - 2026-09-12 — "the evidence screens"

Four screens stopped describing and started showing. **And the release's most valuable output is
the list of what cannot be drawn**, which is four of the charts the brief asked for.

```
                                              before              after
  charts on the Overview                           0                  8
  chart captions naming a source                   0                  8
  .stat tiles on the Overview                     11                  4
  words of prose on the Overview                 172                122
  paragraphs a chart replaced                      -                  6
  projections of the estate                        1                  2
  timeline controls, and all of them in the URL    2                  5
  charts on the Judge screen                       0                  3
  DOM tests executed                              52                 69
  new routes                                       -                  0
  new route parameters                             -                  0
  migrations                                       -                  0
```

### Phase 0 measured what could be drawn before anything was drawn

Nine charts had data behind them; **four did not**, and each one now names the table and the
columns a later release would need (`docs/plans/releases.md`):

* **a loss curve** — `challenger_run` has 24 columns and not one holds a per-iteration loss, a
  residual or a convergence trace; `iterations` is a count.
* **a residual distribution** — the only label in the schema is in `feedback`, and
  `incumbent_linked` is a comparison basis and never a target. **No module under `src/` mentions
  `shadow_opinion` and an `/api/` path**: `0009`'s posture is *no read below admin, on any route, in
  any format, ever*, and v0.9.0 added no route. It is a security decision before it is a chart.
* **fold results** — `evaluation_fold` stores which incident went into which fold, not what each
  fold scored.
* **top elements over a chosen week** — the appliance counts alarms *active now*. Measured:
  `GET /api/timeline?limit=1000` came back **full, 1 000 marks spanning 15.6 seconds**, so a chart
  titled *"last 7 days"* would have shown fifteen seconds of one storm. The Overview draws
  *"busiest now"* instead, which is exact.

**Two numbers in the brief were wrong and execution said so.** `cpu_series` is **24 points, not
240** — `SAMPLES_KEPT = 240` is the ring and `SERIES_POINTS = 24` is what is served. And
`promotion.metrics` already holds the four named quantities with clustered intervals, **both arms,
per decision, with a timestamp**, so *"which model is winning over time"* is a render rather than a
migration; `0013`'s own column comment is where that was written down.

### Added

* **Three chart types, reused everywhere** (#305, #307): `Series` (line or column over time),
  `Bars`, `Map`. Hand-written SVG and HTML, no dependency, no charting library. The measurement
  that settled it: descendants of `<svg #graph>` = **0** and of `<svg #timeline>` = **0** in the
  harness's rendered DOM, while the same document carries 21 hand-written `<svg>` elements and 42
  `<path>`s from `icons.js`. A d3 chart is invisible to every assertion here; a hand-written one is
  not.
* **The Overview answers five questions in the order an operator asks them** (#304) — what is
  happening, where, which element is worst, is the appliance keeping up, what has it learned.
* **A second projection of the estate** (#310), on the Overview and the Graph screen. The force
  drawing cannot answer *is this one element or the whole estate*: the radius saturates at **47**
  alarms, so `127.0.0.1` at 1 458 and `127.0.0.4` at 501 both draw at exactly **24.0 px** — and its
  layout is not deterministic, so two glances disagree. The grid is a pure function of the payload,
  asserted order-independent.
* **Urgency animation on heavily-alarming nodes and cells** (#309), as a CSS animation — so the
  stylesheet's existing `prefers-reduced-motion` block turns it off **by construction**. Driven both
  ways in Chromium: the ring stays 3 px and the node stroke 2 px with motion off, so urgency is
  never carried by motion alone.
* **The timeline's five controls live in its address** (#311): element, window, depth, chart type
  and element split. Element, window and depth become `ne_id`, `since` and `limit` **in SQL**; the
  other two never reach the server. A configured screen is a permalink.
* **Evidence over time** (#308): the verdict's three states, the four named quantities
  **uncomposed**, the seal's query count, and the trigger census — plus the three absences above,
  stated on the screen where someone would look for them.

### Changed

* **`GET /api/stats.resources` gains `bucket_s`**, how much time one served point covers. The host
  charts had no time axis and their caption claimed *"last 2 hours"* over a series that, on a
  freshly started appliance, held two points — the exact failure #306 exists to prevent, reached
  from the one direction that decision did not look. The caption now reads *"10 min of a 2.0 h
  window"*, derived from the data.
* **The Overview's own `Health` component is gone** — seven tiles, two headings, two paragraphs.
  The receiver's five counters **did not leave**: they are one secondary line, which is the shape
  #300 chose for the health panel.
* **A `line` needs two readings.** One drew an axis, printed a number beside it and left the plot
  empty; it now says *"only one reading so far"*.

### Fixed

* **F112** — F110's element-to-element exemption rests on *"the container is a flex row whose `gap`
  separates them"*, and nothing checks that it is. Three sites, and **the first two repairs were
  both wrong**: a CSS margin and a `content: " · "` separator each fixed the pixels and left
  `textContent` glued, which is what a screen reader announces and what an operator pastes into a
  ticket. The guard half is open and recorded.
* **F113** — that guard asked *"am I inside a template literal?"* with a backtick parity count,
  which assumes one template is open; this console nests them constantly and **two open templates
  give even parity**. Closing the hole exposed three real sites, **two shipped since v0.13.0**: the
  admin scorer's refusal rendered `the project floor is1 s.Your value was not applied`. Parity is
  now a scanner over template and `${…}` contexts.

### Behaviour changes, one

1. **`GET /api/stats.resources` gains `bucket_s`** (`WINDOW_S / SERIES_POINTS`, 300.0 s). Additive,
   and absent exactly where the whole `resources` block already was.

**No new route, no new route parameter, no migration.** The `/api` surface is unchanged at 52 and
the served surface moves 111 → 117, all six additions static modules. `make eval` is byte-identical
at `c2e8a0ce…`. Findings: **F112** issued (guard half open), **F113** issued and closed.

## [0.16.5] - 2026-09-06 — "the shell, corrected"

Six things the maintainer found by using v0.16.4's console. One of them was a defect of mine that
no guard in this repository could see, and it is the reason this release exists.

```
                                            before        after
  notification panel width, every width      26 px        338 px
  its notice text box                         0 px        291 px
  scrollHeight inside a 388 px panel       7 732 px       no scrolling needed
  a visible way to dismiss it                 none        an X in the header
  distance from bell to account name        723 px          0 px (same group)
  health panel text                    320 chars/49 words  157 chars, 3 meters
  host metrics shown                            0          3, measured
  member checkbox drawn / hit area        28 / 28 px     18 / 28 px (mouse)
  clearing a 12-member situation        12 presses       1, with a confirmation
```

### Fixed

* **F111 — the disclosure panels rendered 26 px wide at every width.** v0.16.4 added
  `.topbar { position: relative }` to anchor them and left `.disclosure { position: relative }` two
  rules above; only the nearer ancestor can be the containing block, so `100%` resolved against the
  28 px opener. Every warning wrapped to about one character per line, 7 732 px of scrollHeight
  inside a 388 px box. **The comment beside the rule asserted the anchor was `.topbar`** — a claim
  written in the same commit and never checked against a rendered box. Neither guard nor live pass
  could see it: the harness has no layout engine, and a 26 px panel overflows nothing.

### Added

* **CPU, memory and storage in the health control**, each with a two-hour sparkline (#300).
  v0.16.4 refused these because reading them was believed to need `psutil`. **It does not**:
  `/proc/stat` differenced, the cgroup's `memory.max` or `/proc/meminfo`, and `os.statvfs` on the
  database's filesystem. The dependency count is still **five**. The cgroup is read first, because
  inside the 512 MiB container v0.16.4's compose file defines, `/proc/meminfo` reports the host's
  16 GiB. #289's rule survives intact: an unreadable metric renders `—` and says "not measured",
  never `0%`, and a gap in a series **breaks** the sparkline rather than being drawn through.
* **A bulk hand-clear** — `POST /api/alarms/clear` (#301). The largest corpus situation holds
  1 051 members and the gesture was one button per row. Its set is named by `situation_id` and
  **derived on the server** from the members the caller can already see; a list of alarm ids would
  have been an existence oracle. It stays in the alarm namespace because a clear is a fact about an
  alarm's lifecycle, which is the rule `annotate.clear_alarm` has always stated.
* **A visible dismiss on both disclosures.** Escape, a second press and a click outside all worked
  in v0.16.4 and not one of them was visible.
* **Hover on the health control** (#303), behind `(hover: hover) and (pointer: fine)` with a 120 ms
  open and a 260 ms close delay. The bell keeps click only: a glance is not the same gesture as
  acting on a warning.

### Changed

* **The bell and the health control moved to the right-hand group**, beside the account controls.
  At 1440 px they sat 723 px from the account name, in the strip where the appliance says what it
  is doing rather than where the operator's own controls live.
* **The checkbox tick is 18 px and its hit area is still 28** (#302). F103's repair fixed the
  target and overshot the glyph. `appearance: none` and a drawn box, because a native control at
  `appearance: auto` discards padding — measured, after the obvious `content-box` approach gave a
  hit area of 18×28.
* **The health panel's four correlation counters became one secondary line.** They did not leave.

### Behaviour changes, three

1. **`GET /api/stats` gains a `resources` block** when the process runner is present: current CPU,
   memory and storage plus three 24-point series. Additive; absent without the runner, and the
   panel says so rather than showing zeros.
2. **`POST /api/alarms/clear` is new.** The `/api` surface moves 51 → 52.
3. **`alarm.clear_all` is a new audit action**, one row per batch **in addition to** the unchanged
   `alarm.clear` row per alarm — so "who cleared this alarm" is answered by the same query it
   always was.

No migration. Findings: **F111** issued and closed.

## [0.16.4] - 2026-09-06 — "the console's shell"

The screens were built; what surrounds them was not. This release is about the chrome an operator
lives inside and the one table they work in most — and **four of its nine items are closed by
deleting something**.

```
at 390 px, as an editor                    before                    after
  chrome above the work area               360 px of 844  (43 %)      94 px  (11 %)
  top bar                                  126 px, 4 wrapped rows     46 px, 1 row
  member-table columns                     11                          8
  member table overflowing its box         602 px                     377 px
    …the same at 820 px                    172 px                       0 px
  controls under the 28 px touch floor     72                           0
  frozen cell, scrolled fully right        (empty)                    127.0.0.2
  screens naming a timezone, visibly       0 of 9                      9 of 9
  scenarios reachable through `make`       1 of 13                    13 of 13
```

### The navbar (#288, #289)

**The four counters are gone.** They were a strip of numbers nobody acts on from a chrome bar, and
at 390 px they cost four wrapped rows. Two moved to the Overview, two became **filters** on
Situations, and the p95 latency moved into a health control that is now on every screen.

**A bell** holds the operator warnings — a mechanism that already existed and already interrupted,
in a strip an operator could read and never return to. A warning naming a parameter this console
knows about links to Settings; one that does not renders as text with **no** affordance, because a
control that navigates somewhere unhelpful teaches an operator that the links are noise. Measured
across every producer `runner.py` composes: **3 of 10** resolve. The other seven are why the
no-link case had to be designed rather than assumed away.

**A health control** shows queue depth, p95 latency, the derived trap rate with its window, and the
two receiver counters that mean loss. **CPU, RAM and disk are not there and are not invented** —
there is no `psutil`, no `resource` and no `/proc` read anywhere in `src/`, so the alternative to
four true numbers is adding a source. The panel says which four it shows and which it cannot.

### The member table (#293)

Eleven columns became eight: the three declarations and the hand-clear share one actions cell.
Every one of them is still reachable — driven at 390 px, the expanded card offers **76** controls
and **not one** is under the touch floor.

The mark column's header is now the select-all. One corpus situation holds **1 051** members, and
neither marking nor unmarking them one at a time is a gesture anybody completes.

### What an operator may do, and when (#291)

A situation that has already been judged folds Confirm and Split behind one *Adjust the grouping*
button naming what was recorded. **Nothing is removed from any status.** The surface turns on
whether a judgement is on record, not on the status: `open` is reached by a bare promote or a
rename, and hiding Confirm there would break the ordinary path.

`resolved` is settled by measurement rather than preference. The server accepts a verdict there
(200) and refuses all three restructuring gestures (409), so the console offers exactly that — the
post-incident review keeps its evidence path, and reopening stays a decision nobody has made.

### Every timestamp says which clock (#294)

Nine surfaces printed a time and **none named a zone in visible text**; `TIMEZONE` was referenced in
one place, a `title=`, so even there it was hover-only. Every absolute stamp now reads
`2026-09-06 14:32:07 -03:00`, with the offset **of the instant**, and the top bar names the zone.

### Also

* **The sidebar collapses to icons**, remembered in a cookie exactly as the theme is (#290). Every
  label stays in the accessible tree, because a collapsed rail's accessible name is the whole of its
  usability for a screen-reader operator.
* **Docker resource limits** (#298), with what each costs when it is hit: memory is an OOM kill that
  loses traps and records no gap, CPU is a throttle the health control shows. Raise memory first.
* **`make replay SCENARIO=` and `make replay-list`** (#295). One of thirteen scenarios had a target.
* **`docs/operate.md` states** that a trap's timestamp is when the appliance received the datagram,
  which a post-incident narrative can get wrong with nothing to contradict it.
* **Bug 2** — the gesture history rendered `by admin` and `2m` as `admin2m`, which a maintainer read
  as a counter incrementing. Two halves: a missing flex context (`.age`'s `margin-left: auto` was
  inert), and a missing character (a gap is not a space in `textContent`).

### Findings

* **F103** closed — the tap floor's selector excluded checkboxes, so the control an operator ticks
  most measured **13 × 13 px**. The exclusion is gone and they are 28 × 28. The guard that *passed*
  over them for two releases is the more useful repair: it normalised away the exact substring that
  was the defect.
* **F105** closed by deletion — `device.vendor` and `ne.vendor` are `NULL` on every row ever written
  (25 elements, 0 vendors, 2 252 alarms) and were rendered on **three** surfaces, one of them
  printing *"unknown vendor"* on hover for every node. Columns kept, reads gone, no migration.
* **F107** issued, disclosure half fixed — `/api/stats` scopes every counter and then appends an
  unshaped warning list that named the trap allowlist verbatim to any **viewer**. It now names the
  entry count. The oracle half (a whole-estate stale count reaching a scoped reader) is open.
* **F108** closed — a permalink followed from *inside* Situations changed the address and opened
  nothing, which is the case that happens during an incident.
* **F109** closed — #237 froze the first column so a row keeps its identity, and for an editor the
  first column is a checkbox: scrolled right at 390 px, a viewer's frozen cell read `127.0.0.0/24`
  and an editor's read nothing.
* **F110** closed — Bug 2 is a family. Three more sites, two pre-existing and **one written by this
  release**, with a narrow guard.

### Behaviour changes, declared

1. `GET /api/stats` gains **`new_situations`** and **`working_situations`** (additive).
2. `GET /api/graph`, `GET /api/entities`, `GET /api/entities/{ne_id}` drop **`vendor`**, and
   `GET /api/situations/{sid}` drops **`device_vendor`** — a field nothing wrote and nothing
   rendered (F105).
3. The denied-trap warning names the allowlist's **entry count** instead of its entries (F107).
4. Three static modules join the served set — `app/notices.js`, `views/parts/judge.js`,
   `views/parts/finder.js`. **The `/api` surface is unchanged at 51 routes.**

## [0.16.3] - 2026-09-06 — "the operator's declaration"

The appliance learns everything by itself and had nowhere for an operator to say what they already
knew. Three complaints came from three screens — *"I renamed the host and nothing changed in
Entities"*, *"what is Alarm Classes for if it changes nothing?"*, *"where is the severity?"* — and
they are **one gap**. This release builds the place, once, and applies it three times.

```
the class column, on a real corpus       before                    after
  a bare OID and nothing else            46 / 48  (95.8 %)         0 / 48   (0 %)
  a vendor beside the OID                 0 / 48                  46 / 48   (95.8 %)
  a NAME                                  2 / 48   (4.2 %)         2 / 48   (4.2 %)
    the third row is the honest one: a vendor is a qualifier, not a name. What moved is that an
    unnamed class reads `Huawei · 1.3.6.1.4.1.2011.5.104.1` instead of the OID alone. The 46
    missing NAMES arrive when an operator declares them, and the release is that they now can.

the naming gap, both halves              before                    after
  a name on the Situations row           resolved                  resolved
  the same name on Entities              NEVER — no join at all    resolved
  the same name on the Network Graph     resolved                  resolved
    one POST, three screens, demonstrated. `list_ne` selected five columns and joined no label
    while `entities.js` rendered `${ne.label || ne.ip}`, so the fallback was permanent.

device.id == ne.id       25 / 25 addresses on a populated corpus database — and a COINCIDENCE:
                         no foreign key, no shared key, two AUTOINCREMENT sequences. `0016`
                         migrates every label BY ADDRESS, so the repair does not spend it (#281)
alarm_class.name         == trap_name(oid) for 48/48; .vendor == vendor_of(oid) for 48/48.
                         Two stored derivations, dropped: `0008`'s own rule settles which of two
                         class-name homes loses, by measurement rather than by age (#280)
severity, learned          0 of 2 252     unchanged, and expected: the gates are byte-identical
label.kind        device|class -> ne|class|severity, with `qualifier` in the primary key so that
                         class + varbind is a read rule later, not a second migration (#283)
capabilities             35 -> 35        no new capability; a declaration is `label.write` (#260)
migrations             0015 -> 0016      one, additive, forward-only; data intact, chain verifying
/api surface             50 -> 51        DELETE /api/labels/{kind}/{target_id} — the revert (#284)
runtime dependencies      5 -> 5         no npm, no build step, no MIB parser, CSP unchanged
make eval                byte-identical: c2e8a0ce…8b9b6f26
make qa                  1 786 passed (was 1 759); 44 DOM (was 35); mypy 237 files
```

### The three declarations

* **Which equipment this is.** `label.kind='ne'`, and `device` is **gone rather than aliased**: it
  named `device.id` while the screen built to describe that element read `ne`.
* **What this trap means.** One home for the declared name and one **call** for the derived one.
  Where nothing is declared, the row shows the vendor the appliance had already resolved — beside
  the OID, never in the name's slot, because a vendor is not a name (#282).
* **How serious it is.** Per alarm class, from the five bundled severity tokens. **The learned value
  is never overwritten**: precedence is decided at read time, the pill marks which value it is
  showing and names the other in its tooltip, and *Clear* puts the appliance's own back (#284).

All three are made from the **member row**, where the operator already is. The naming control
leaves the Network Graph, which is where it had ended up only because there was nowhere else.

### One interruption, and it is rare by construction

A confirmation appears only when the appliance's severity is **confirmed** — 200 observations and
50 closed alarms whose lifetimes bore out the ordering — **and** the declaration is two or more
steps away on the 0–4 scale. **A cancel writes nothing.** The brief read a declined disagreement as
*"kept, and recorded"*; a confirmation that saves regardless is a notification wearing a dialog's
clothes, and the second one an operator meets is dismissed unread (#285). The disagreement itself is
recorded server-side on every declaration that lands, and consumed by nothing: no declaration
produces a training row and `PREREGISTRATION-0.16.0.md` §2 is unamended (#286).

It is also an element on the page rather than `globalThis.confirm`. The first draft reached for the
native dialog and `test_security_ui.py` refused it — rightly: a native dialog is invisible to the
DOM harness, which is how eight consecutive releases shipped a console defect no test could see.

### Fixed

* **F99** — an integer severity rank outside the vocabulary rendered as one identical pill, so a
  vendor numbering severity 10/20/30 lost an ordering the appliance had validated against observed
  lifetimes. Placed by **order within the field's set**, never by magnitude: order is all
  `confirm_ordinality` established. *(F99 as issued says they render as `low`; v0.16.2's pill had
  already moved them to UNKNOWN. The entry is corrected — the defect survives either reading.)*
* **F100** — closed by the two halves above, and reported as two numbers rather than one.
* **F104** — a name an operator typed carried a raw address past the field-shaping axis. A viewer
  received `device_ip: "127.0.0.0/24"` and `device_label: "core-sw at 127.0.0.10"` in one body, on
  two endpoints; `operator_name` leaked identically. Commit `8609962`'s defect in the declared
  register, on a release that puts declared text on four screens. **And the half the repair itself
  creates**: once a declaration is coarsened on the way out, matching the stored column in the
  search would hand the address straight back, so the declared columns are gated on what the needle
  contains (#287).
* **F106**, found by this release's own probe — `/api/entities` handed a viewer
  `ip: "127.0.0.0/24"` and `entities[0].key: "127.0.0.2"` in the same object, because `0003` defines
  a level-0 entity as the NE itself with `key = its IP`.

### Issued and left open

* **F105** — `device.vendor` and `ne.vendor` are never written by anything (25 rows, 0 vendors,
  after 2 252 alarms) and two screens render them, one with a tooltip describing a different
  table's column. Deleting a rendered column belongs with v0.16.4's shell.

### Removed

`alarm_class.name` and `alarm_class.vendor`; `kind='device'` from the label domain and from every
reader; the rename control on the Network Graph; two copies of the class-name precedence that had
been written out as `COALESCE(cl.label, c.name, c.oid)`; and `read_models.py`'s situation cluster,
which is `store/situation_reads.py` — split at the seam the import graph shows, taking both
sibling-inheritance edges with it and leaving a plain `StoreBase` mixin behind.

**Deliberately not built:** MIB loading. A file parser, a validation surface and an attack surface,
against a manual declaration that delivers the same operational value at a hundredth of the risk.
It becomes the automation of a gesture that now exists, when someone asks for it.

## [0.16.2] - 2026-09-05 — "a situation with a live alarm stops disappearing"

The idle sweep closed a situation that was still burning, and because a repeating trap increments
an existing alarm rather than raising a new one, nothing put it back. **The symptom of the defect
was the absence of a symptom.**

```
the sweep, four arms at one clock       before                    after
  stale, 2 ACTIVE members               resolved / idle           NOT selected, still live
  fresh, 2 ACTIVE members  (control)    not selected              not selected
  stale, 2 cleared members (control)    resolved / self_cleared   resolved / self_cleared
  stale, EMPTY bag         (control)    resolved / idle           resolved / idle
  replay after the sweep                alarm active, count 1->2, and the situation is LIVE

census (--gestures)    10 / 10 / 2 222  ->  16 / 16 / 2 227
  attributed: the census was re-run AT the repair commit and reads 16 there already. The
  promotion split moved it by ZERO — §4.1, the branch the plan predicted. §4.3's three checks
  are each verified rather than asserted, in the commit that made the change.
capabilities             34 -> 35        `situation.promote`, and it ships switched off
migrations             0015 -> 0015      NONE; the idle-but-active situation is DERIVED
runtime dependencies      5 -> 5         no npm, no build step, no bundler, CSP unchanged
plans pinned              6 -> 7         PREREGISTRATION-0.16.2.md, ratified before any repair
make eval                byte-identical: c2e8a0ce…8b9b6f26
make qa                  1 759 passed (was 1 741); 35 DOM (was 34); mypy 235 files
coverage                 95.89 % TWICE, module table byte-identical — see #279
```

### The critical repair (#274, #275)

`open` → `resolved` now requires that no member is still active, and the invariant is on the
`UPDATE` itself, not only in the caller — so a call site added later cannot reach the transition
around it. It binds the **appliance's** close and not the operator's: forbidding a human to close a
burning situation would leave one way to do it, hand-clearing every member first, which
manufactures `manual_clear` facts about alarms nobody cleared.

The other half of the population — live, untouched, still burning — is **derived, never stored**,
because staleness is a function of `now` and a column would be a cached clock reading. One
expression feeds both readers: an operator warning through the channel that already carries seven
degradations, and a `stale` badge on the card. `engine.py` is byte-identical.

### Promotion and assertion are two actions (#273, `PREREGISTRATION-0.16.2.md`)

Promoting a situation is **not** a `confirm`. §2.1 rejects that on the failure mode rather than on
taste: an operator required to promote in order to work a situation will promote to get on with the
shift, and the appliance would record, at scale, agreement that means *"I needed this out of my
way"*. `POST …/promote` is the explicit action that asserts nothing; `Confirm` is unchanged and is
still the only way to say a grouping is right. Six of the seven implicit promotions survive; the
one that goes is the move's **destination**, whose id was typed and which nobody had read.

### The severity pill (#276, #277)

A filled badge, five bands, five distinct glyphs, and a luminosity ladder so the order survives
deuteranopia. `critical` and `major` shared the glyph `▲` while sitting two hue-steps apart, which
made two adjacent bands one encoding. **`indeterminate` stops rendering as `low`** — the
vocabulary's own word for *"I do not know how serious this is"* was being shown as a level. No
MEDIUM is invented: no token maps to one.

Measured, and it is why v0.16.3 exists: **0 of 2 252 corpus alarms resolve a severity at all**, and
the binding floor is `SEVERITY_MIN_CLOSED = 50` against a corpus that closes **one** alarm.

### `api/routes/` (#278), and six findings

Twelve route modules move, derived from the import graph — twelve of twelve import the machinery
and none imports another. The behaviour record is the gate and it holds: not one `/api` route
changed.

```
F98   apisource.py globbed the API package NON-recursively behind a floor its own machinery
      cleared alone (74 398 vs 60 000). The move would have emptied the corpus four guards read
      and left all four green. Fixed with the move.
F99   an integer severity rank above 4 has no place on the five bands.       open, v0.16.3
F100  48 alarm classes, 2 with a name, 46 with a vendor — an operator reads a raw OID 96 % of the
      time while the vendor sits one column away. (The brief said these columns are never
      written; measured, that is wrong.)                                     open, v0.16.3
F101  five of twenty test citations in `src/` named a test that does not exist, including the
      guard `LIVE` had claimed since v0.16.0. Written, repointed, and guarded.
F102  two runtime paths were a count of `.parent`s; moving one repointed the console at a
      directory that does not exist and every static route answered 500.      fixed, guarded
F103  the member checkbox is 13 x 13 px because `--tap`'s selector excludes checkboxes.
      Found in a browser.                                                    open, v0.16.4
```

## [0.16.1] - 2026-09-04 — "the judge reads what the operator asserted, and then the screens learn a verb"

v0.16.0 moved `asserting_bags` off zero for the first time since v0.9.1. This release opens by
proving that the number is being read correctly, because it was not.

```
F90  the judge's marked set     members[:n] of LIVE membership  ->  feedback_exclusion ∩ snapshot
     measured, bag of 8 marked [7,8]:  reconstructed [1,2]      ->  [7,8]
     pairs asserted / measured / overlap:  12 / 12 / 4          ->  12 / 12 / 12
F89  the second correction      event recorded, label lost      ->  its own label, keyed on the bag
migrations             0014 -> 0015      (one; bag_key, and the index it widens)
census (--gestures)    10 / 10 / 2 222 / 1 050   unchanged, exactly as §4.1 predicted
capabilities             34 -> 34        no gesture was invented to fill a screen
runtime dependencies      5 -> 5         no npm, no build step, no bundler, CSP unchanged
console                  41 -> 42 modules, 6 349 -> 6 719 lines, three directories
make eval                byte-identical: c2e8a0ce…8b9b6f26
```

**F90 first, and not as a courtesy to the schedule.** `_asserting_bags` rebuilt the operator's
marked set as a positional prefix of the situation's *live* membership while the ids they actually
marked sat unread in `feedback_exclusion` — so two thirds of the pairs feeding
`asserted_negative_respected_rate`, one of the four quantities the promotion gate reads, were
asserted by nobody. It did not read as an error. It read as a rate. Every day it stayed open, every
gesture an operator made was producing evidence the gate would misread.

**F89 is the same question from the other end**, and both are answered once, in
[`PREREGISTRATION-0.16.1.md`](docs/analysis/PREREGISTRATION-0.16.1.md), ratified in a commit that
changes nothing else and pinned beside the other five. A bag's identity is its member **set**, so
the second correction of one situation is a second assertion — and three identical posts about an
unchanged bag still record once, which is exactly where F36 measured its defect in v0.7.1.

**Then the four screens, and two of them were told "none, and here is why".** A raise and a clear
are facts about an *alarm*; `PREREGISTRATION-0.16.0.md` §1 forbids letting one do the work of a
measurement about a grouping, so the timeline gains no gesture. An assertion that two *elements* are
unrelated is not in that plan's registered map, so the graph gains none either — what it gains is
that the gesture it already had, renaming a device, stopped being double-click-only on a screen
whose own caption said it was not keyboard-operable.

- **The search box asks the server** — `GET /api/situations?q=`, a parameter on the route that
  already lists situations rather than a route of its own (#266). It finds a situation by the name
  an operator gave it, by the derived name, by the device, by the trap OID and by the instance —
  and **only the ones that principal is shown**: a scoped editor cannot find a situation by the
  address of a member the redaction hides, and a viewer cannot confirm an address the console
  coarsens for them. Both refusals are demonstrated red with controls, and both were re-confirmed
  in a browser.
- **The timeline filters by element and by window, in SQL** (#268). The element is an `ne_id` — the
  key the scope predicate uses — never the rendered `device` string, because two elements can share
  a label and v0.7.0 already proved what that costs (F35). Measured: with a busy neighbour and
  `limit=1`, a query filter answers and a render filter returns nothing, which on screen reads as
  *"this element is quiet"*.
- **The graph answers its two questions from numbers already on the wire** (#270). `active_alarms`,
  `weight` and `n` have been served since v0.13.0 and were encoded as a radius that saturates at
  24 px and an opacity. **No route was added**; the tables are ordinary DOM, so the harness executes
  them — part of the one screen with no behavioural coverage, closed.
- **Alarm classes gains the control its own caption promised since v0.13.0** (#271): it said a label
  set here is cosmetic and there was no way to set one. Entities is kept unchanged and the reason is
  not that it exists — it is the graph's only keyboard-operable form and the only home of the
  varbind profiler.
- **`by user:2` becomes `by alice`** where the server will say so (#269). A deleted account falls
  back to the reference and never to an invented name, and `FIELD_RULES` decides who is told.
- **The card an operator is working on stops leaving the default tab** (#267), and a permalink to a
  situation that tab excludes stops rendering nothing at all (F97).

**Guards, not features.** F91's behaviour record no longer drops a route it cannot address — three
lines, one per principal that cannot mint a token. F92's promotion-path guard listed four modules
and the path had five; it is now **derived** from the import graph and covers seven, bounded at
`engine/evaluation/` for a measured reason (the unrestricted closure is 112 modules, four of which
name `entity_key` legitimately). F95: a UI guard attributed a write by a one-level filename scan and
lost the five gestures when the card moved one directory deeper.

**Six findings issued** — F93 (the hidden members of a scoped label are a count, not a set),
F94 (`MIGRATION.md` had no row for v0.16.0), F95, F96 (`/favicon.ico`'s 404, whose one-line fix is
forbidden by this appliance's own CSP), F97 — and four closed: F89, F90, F91, F92.

**The verdict is still `INSUFFICIENT_EVIDENCE`.** No number this release touches moves a floor, and
§4.4 of the amendment says so in advance.

## [0.16.0] - 2026-09-03 — "a situation is something you can work, and every gesture is evidence"

`asserting_bags` has been **0** since v0.9.1, against a registered floor of 50, and six releases of
evidence machinery have had nothing to count. The reason was never the machinery: a console that
offers `Confirm` and `Split` collects judgements about groupings and nothing else, while the thing
an operator actually does — moving an alarm that is in the wrong situation — was not expressible.
This release makes it expressible, and records it.

```
asserting_bags           0  ->  10        (floor 50; tools/corpus_census.py --gestures)
asserting_incidents      0  ->  10        (floor 30)
asserted_negative_pairs  0  ->  2 222     (1 050 of them from one 1 051-alarm storm)
situation.status         open|closed|merged  ->  new|open|resolved + resolution
capabilities            30  ->  34
migrations             0013 ->  0014      (one, additive, forward-only)
runtime dependencies     5  ->  5         no npm, no build step, no bundler, CSP unchanged
make eval                byte-identical:  c2e8a0ce…8b9b6f26
make qa                  1 696 passed (was 1 643); 32 DOM; mypy 227 files; coverage 95.74 %
```

**The verdict is still `INSUFFICIENT_EVIDENCE`**, which `PREREGISTRATION-0.16.0.md` §7 registers in
advance as an outcome rather than a failure. What changed is that the quantity is no longer
structurally zero — and the reason it is 10 rather than 41 is stated in
`docs/plans/v0.16.1-visualisation.md` (at `168ac7c`) §4 rather than left for
someone to infer.

### Five operations, and a distinction that is the whole release

**move**, **merge** and **split** say something about a **grouping**. **rename** and **clear an
alarm by hand** say something else — a label, and an alarm's lifecycle — and they reach the link
scorer through nothing at all. A zombie clear becoming a grouping signal would be the
`incumbent_linked` mistake in a new register, and two tests fail if a training row ever appears for
one (#254, #256, #259, #260).

Every gesture records its **membership snapshot**, so a bag is judged against what the operator was
looking at rather than against what it became. Every restructuring gesture carries a **confidence**
the operator sets on the card: stored per gesture and per actor, exactly as given, shrinking that
gesture's weight by at most 20 % (`m(c) = 0.6 + 0.4c`), applied at derivation and **never folded
into a stored weight**. Below 0.50 the action happens and produces no training row — the card says
so before you commit.

### Three states instead of one word

`closed` meant five different things. It is now `resolved` plus a `resolution` — `operator`,
`self_cleared`, `idle`, `merged`, `manual_clear` — and a historical close that nobody recorded a
reason for becomes `unattributed` rather than being given one it did not earn (#253). Situations
start `new`; the first operator gesture makes them `open` (#254).

Names are **two columns**: one the appliance derives from membership and recomputes when membership
changes, one the operator writes. **No model proposes a name in this release**, and the guard is
that exactly one statement in the tree writes `operator_name`.

### The defect only a browser could find

`GET /api/events` — the stream every screen reads — still asked for situations with
`status = 'open'`. After `0014` the correlator creates them as `new`, so the stream published an
**empty list** while the header beside it said two. The behaviour record does not drive the stream,
the DOM harness feeds views from captured payloads rather than from it, and every API test asks
`/api/situations` directly and was right all along. Found in Chromium at three widths, in the live
pass, on the last day. **F91** is the same shape one layer up.

### The derived name was a protected field and was not treated as one

`derived_name` is built from device addresses. A viewer shown `127.0.0.0/24` for a device on the
graph was shown `Storm -> 127.0.0.2` beside it, `GET /api/situations` passed its body through no
shaping at all — correctly, until this release gave the row its first protected field — and a
**scoped** reader's list carried a name built partly from devices outside their scope. Caught by
`test_sse_stream_graph_is_shaped_for_viewer`, which asserts on the stream's raw text and is the only
guard that could see an address hiding inside a composite string. The name is now coarsened by the
field axis, dropped on the list and **recomputed from the visible members** on the detail.

### Four findings, none of them fixed here

**F89** a second move out of one situation loses its label to F36's unique index. **F90** the
promotion judge reconstructs an operator's marked set positionally, from live membership — measured
with a control, invisible since v0.9.1 because nothing reached it, and reachable now. **F91** the
behaviour record silently drops a route it cannot address: `DELETE /api/tokens/{tid}` is missing
from three of four principals. **F92** the promotion-path guard names four modules and the path has
five. A defect found inside a feature release is an entry, not a patch.

## [0.15.5] - 2026-08-30 — "three places the source and the screen disagreed"

**All three were reported by someone using the console, and all three were invisible to the
suite.** Nothing here is a server change: `src/netcorenoc/` moves only under `ui/`.

```
the login password field  ->  18 px wide (5 % of the row)      ->  298 px (90 %)
the reveal button         ->  330 px (100 % of the row)        ->  28 px, and to the LEFT
the two of them           ->  8 px out of vertical alignment   ->  0
the password input        ->  spellcheck="true" in the DOM     ->  "false", as the source said
the theme control         ->  1 click in 3 changed nothing     ->  every click changes it
its label                 ->  "Theme: system." through 6       ->  names the state, every click
                              clicks while the page flipped
make eval                 ->  byte-identical: c2e8a0ce…8b9b6f26
make qa                   ->  1643 passed (was 1640).  runtime deps: 5.  migrations: 0
```

### The reveal button took the whole row (F86)

`.login-card input` and `.login-card button` — element selectors, descendant combinator — were
written when the card held one input and one submit button, so *"every button in this card"* and
*"the card's submit button"* named the same thing. v0.15.3 composed a `PasswordInput` into the
card, and the selector reached its controls too. `width: 100%` on an item that is also `flex: none`
is a base size with shrink factor 0: the reveal button claimed the row and would not give any back,
and the field's `flex: 1` collapsed beside it. The 8 px was `margin-top` on one and `margin-bottom`
on the other, neither meant for a row.

**This is F85's shape in CSS** — a rule whose meaning silently widens every time the tree beneath
it grows — and it sat four lines below a comment claiming *"the input keeps the full width the
login card gives it"*, which the stylesheet had never delivered. `>` says what the rules always
meant.

The icon now sits to the **left** of the field, by `order: -1` rather than by reordering the
markup. The button stays after the input in the DOM on purpose: tabbing out of the username box
has to land in the password box, not on a toggle you did not ask for. Measured focus order is
unchanged — username → password → reveal → submit.

### The theme control had a dead click, and lied about its state (F87)

Two causes, and the second is what made the first unreadable.

**Three states, two appearances.** The ring was `dark → light → system → dark`. "system" is not an
appearance, it is a deferral, and it always resolves to one of the two beside it — so one
transition in three did nothing on screen. No ordering of three states over two appearances avoids
that, so the control is now a toggle: it switches to whichever appearance you are not looking at.

**And it never re-rendered.** `TopBar` read the theme from a cookie, which Preact cannot observe,
and leaned on a `forceRepaint()` that called `store.setConnection(store.get().connection)` — a
setter that returns early when the value is unchanged. It published nothing. Through six clicks the
label read `Theme: system.` while the page went dark, light, dark, light; the only thing moving was
`data-theme`, which is written straight to the document root and never goes through the framework.
The helper also stamped a `data-theme-tick` attribute that **nothing has ever read**. Both are
deleted, and the control is a class component holding its own state — Preact core is vendored
without hooks (ADR #174), so state means a class.

**One deliberate loss.** `system` is still what an absent cookie means, still the state a fresh
install boots in, and still draws its own icon until the first click — but it is no longer a stop
on the ring, so the control cannot return to it. Getting back to "follow the system" means clearing
`ncn_theme`. Three states need a menu, and a menu is a design decision rather than a bug fix.

### The appliance asked the browser to spell-check passwords (F88)

`spellcheck` is an IDL **boolean**. Preact assigns the property, and the non-empty string `"false"`
is truthy — so `spellcheck="false"` in every source file rendered `spellcheck="true"` in the DOM,
on both password fields and the username field. Some browser builds send spell-checked text to a
remote service. It was in the served HTML for two releases, and reading either the source or the
DOM alone could not have told you: they disagreed. `spellcheck=${false}` is the fix, and the guard
names `draggable` and `contenteditable` beside it because they carry the identical trap.

### What the guards do differently now

The existing theme test read only the **endpoint** state after a click, which can see neither
defect — a dead click and a frozen label both leave a perfectly reasonable endpoint. The DOM
harness now records a per-click **trail**, and the new assertion walks it. Each of the three new
guards was demonstrated red under injection with a passing control, including one injection that
re-freezes the label specifically.

## [0.15.4] - 2026-08-30 — "the wheel the container actually builds"

**A packaging fix, and a lesson about what the tests were measuring.** v0.15.3 shipped a console
that worked in every environment this project tests in and was missing five modules in the one it
ships as. If you ran v0.15.3 in Docker, `docker compose up --build` is the whole upgrade; if you
did not, nothing here changes behaviour.

```
a wheel built as the Dockerfile builds one  ->  console minus 5 modules, 5 RuntimeErrors on
                                                first page load  ->  50 of 50 UI files
package-data                                ->  one glob per directory level  ->  one recursive
                                                glob (+ one line for the dotted dir `**` skips)
the guard for exactly this (F12)            ->  matched with fnmatch, whose `*` crosses `/`
                                            ->  glob, the matcher setuptools uses
what verified a release                     ->  a wheel completed by MANIFEST.in's `graft src`,
                                                which the image build never sees  ->  a wheel
                                                built from a Docker-shaped context and read
the guard on the glob guard                 ->  green in the exact state that shipped F85
                                            ->  red; it drives the real expander now
make eval                                   ->  byte-identical: c2e8a0ce…8b9b6f26
make qa                                     ->  1640 passed (was 1637);  coverage 95.89 %
migrations: 0.  src/netcorenoc/: unchanged except the version string
```

### Five modules that never reached the container (F85, #251)

`[tool.setuptools.package-data]` listed `ui/*.js`, `ui/app/*.js`, `ui/app/views/*.js` — a line
added each time the console grew a level. v0.15.3 added `ui/app/views/parts/` (#239) and did not
add the fourth line, so the container's first page load raised five
`RuntimeError: File at path … does not exist`, for `why.js`, `verdict.js`, `facts.js`, `model.js`
and `retention.js`. A glob per level is a rule that must be re-obeyed every time the tree changes,
which is the same shape as the defect it was introduced to fix. `ui/**/*` cannot miss a level, so
adding a directory is no longer a packaging decision. (`**` does not match a path component
beginning with a dot, so the RFC 9116 `ui/.well-known/security.txt` keeps its own line — found by
building a wheel and looking for the file, not by reading the glob.)

**Why nothing caught it is the larger half of this entry**, and it is not really about globs.
`package-data` is not the only thing that decides a wheel's contents: setuptools runs `egg_info`
during every build, and `include_package_data` ships whatever `SOURCES.txt` names. **Two different
files each complete a wheel that `package-data` leaves incomplete, and the container has neither.**

1. **`MANIFEST.in`, whose `graft src` names every file under `src/`.** The Dockerfile copies
   `pyproject.toml README.md LICENSE` and `src/` and not this, so it is absent from the image build
   and present in every build done in this repository — a clean clone and CI's included.
2. **`src/netcorenoc.egg-info/SOURCES.txt`**, left by `pip install -e` and excluded by
   `.dockerignore`. Redundant with the first here; sufficient on its own.

So v0.15.3's own delivery check — install the wheel, boot it, fetch all 45 declared assets — was
green at 45/45 while measuring a wheel no container can build. And a third mask, independent of
those: **the F12 guard used a looser matcher than the tool it was speaking for.**
`fnmatch("ui/app/views/parts/why.js", "ui/*.js")` is `True`; setuptools expands package-data with
`glob`, whose `*` stops at a separator. The guard agreed with the packaging for the same reason a
spell-checker agrees with a misspelling it also holds.

Reproduced as a 2×2 over those two files with v0.15.3's globs held fixed. The last row is what
`docker build` gets; the first three are every machine anyone develops this on:

```
MANIFEST.in  src/*.egg-info | parts modules in the wheel   UI files
True         True           | 5/5                          50
True         False          | 5/5                          50
False        True           | 5/5                          50
False        False          | 0/5                          45   <- the container
```

The first attempt at that reproduction copied `MANIFEST.in` into the context and came out green —
the same mistake as the one under investigation, which is why the guard now **asserts** neither
file is present rather than merely leaving them out.

### Three guards, and only one of them reasons about globs

Package-data patterns are now expanded by one function using `glob.glob(..., recursive=True)`, and
the guard-on-the-guard drives **that function** with the F85 case rather than restating a property
of `fnmatch` — so reverting the matcher turns both red. It did not before: in the exact state that
shipped F85 (looser matcher, per-level globs) the guard-on-the-guard was green.

The third is the one that would have caught F85 without anyone knowing what to suspect.
`test_a_wheel_built_the_way_docker_builds_one_carries_every_declared_asset` builds a real wheel and
reads it. Its context is derived from the Dockerfile's own `COPY` lines instead of a hand-written
list, and it refuses to run if `MANIFEST.in` or an `.egg-info` is in it, because the one way this
guard goes quiet is somebody making its context "more realistic". Each guard was demonstrated red
against the per-level globs and green after.

`MANIFEST.in` keeps `graft src`. An sdist that could not rebuild the wheel would be the worse
defect; what had to change is that the guard builds without it.

Verification for this release was done the same way: the wheel from a Docker-shaped context,
installed into a clean virtualenv that has never seen `src/`, booted, and every declared asset
fetched over HTTP from the installed package. 50 of 50 UI files in the wheel, 45 of 45 assets
served 200, and the five F85 modules by name.

**Nothing else is in this release.** `src/netcorenoc/` is byte-identical to v0.15.3 apart from the
version string, and the behaviour record moves on exactly eight rows — `/healthz` and
`/openapi.json` for each of the four principals, which are the two responses that carry it.

## [0.15.3] - 2026-08-29 — "the console: identity, responsiveness, and the door that could lock you out"

**F79 first: a sole admin could demote itself and the appliance was gone.** Reproduced with a
control and a restart before anything was changed, then repaired at both of its two causes.
Everything else in this release is the console — an identity somebody chose, three widths instead
of one, and a screen that answers *"is this grouping sound?"* before it answers anything else.

```
the sole admin        ->  demote self: 200, then 0 enabled admins forever  ->  400, refused
a database with none  ->  bootstrap counted USERS, so never ran again      ->  counts admins, recovers
the forced first pw   ->  one field, no confirm, no meter, no reveal       ->  all three, mismatch caught
"other sessions"      ->  said unaffected; the route revokes them all      ->  says what it does
17 Unicode glyphs     ->  four Unicode blocks, the font stack's weight     ->  17 drawn, one family
the type scale        ->  ratios 1.09, 1.08, 1.23, 1.31                    ->  1.2, five steps
spacing               ->  4, 8, 12, 18, 28 (two off their own grid)        ->  4/8/12/16/24/32
Density               ->  a knob scaling one step of the type ramp         ->  removed, mechanism too
the wordmark          ->  a <div>; clicking it did nothing                 ->  a link to Overview
820 px                ->  byte-identical to 1440 px, no tablet at all      ->  its own layout
the account screen    ->  30 elements 2 443 px off a 390 px phone          ->  0, at all 3 widths
the timeline y axis   ->  every device label at x = -9, since v0.13.0      ->  0
"why these grouped"   ->  30 rows of thousands, chosen by insertion order  ->  summary + all links
the link threshold    ->  never served; the sentence printed without it    ->  served, margin shown
touch targets         ->  3-5 per view under 24 px, at every width         ->  0-1, in running text
console prose         ->  2 275 words rendered                             ->  2 004 (-12 %)
make eval             ->  byte-identical: c2e8a0ce…8b9b6f26
make qa               ->  1637 passed (was 1613);  coverage 95.89 %
DOM tests executed    ->  31 (was 29).  runtime deps: 5.  migrations: 0
```

### The appliance cannot be locked out of itself (F79)

Two independent defects composed into one lost environment. `POST /api/users/{uid}/role` checked
that the user existed and nothing else, so an admin could set its own role to `viewer` while it was
the only one — and the same route revokes the caller's sessions, so the operator was signed out
mid-gesture. Then `auth.bootstrap_admin` guarded on `count_users() > 0` — **users, not admins** — so
one second account stopped it ever running again. A restart did not help. There was no CLI recovery.
The only remedy was deleting the database.

One predicate now answers it for every transition that could cause the state, taking the transition
as a parameter rather than existing three times, and the bootstrap counts the quantity its own name
always implied. An operator locked out today restarts and reads the new password from the log.

Two things the repair taught that were not in the brief. A **session** admin can never reach the
deletion arm — self-deletion is refused and any other target leaves the caller — but an admin
**service token** has no `user_id`, so it can delete the last account that can sign in and leave the
appliance one revocation from having no administrator; that is why the count is over `user` rows.
And **there is no disable route in this product**: `user.disabled` is read by `perform_login` and
written by nothing, so rather than add a feature to make a guard testable, the predicate takes
`disabling` and a structural test fails the day any module writes that column.

### The password surface (F82, #240)

The forced first change had one field, so the two entries could not disagree — a typo was committed
rather than caught, with the bootstrap password already shown for the last time. It now has a
confirmation refused before anything is sent, a length meter, and a keyboard-reachable reveal, from
one module the account screen shares. The bounds are **served**: a `12` written into JavaScript
would be a second source of truth about what a valid password is, and the meter measures length
because length is the only rule the server has.

F82 turned up while wiring it: the account screen said *"Other sessions are unaffected."* The route
calls `revoke_user_sessions`, its own return says *"sign in again"*, and a test has asserted since
v0.2.0 that both sessions die. The suite knew; the caption said the opposite for three releases.

### Two-factor and recovery are declarations, not placeholders (#238)

Visible on the sign-in card and the account screen, naming **v0.17.0** and that 2FA will be
**required for admins**, with no control, no mechanism, and no region reserved on the other fifteen
screens — which is the specific failure #219 recorded.

### An identity somebody chose (#236, #243)

Seventeen Unicode glyphs from four Unicode blocks become seventeen drawn marks on one grid: 24x24,
1.5 stroke, `currentColor`, sized at 1em so an icon is the size of the text beside it. Drawn rather
than acquired because the build-step guard rules out a package and the supply-chain guard would want
a checksum and a licence for a vendored set. `tests/test_icons.py` fails in both directions, and it
caught two flaws in **itself** first: it read every `name="…"` in the tree, so `<input
name="username">` was reported as a missing icon, and it missed `name=${shown ? "eye-off" : "eye"}`,
so two live icons read as unused.

The type scale is 11/13/16/19/23 at a 1.2 ratio; spacing is a 4 px grid it actually sits on. Density
is gone **with its mechanism** (#235, #45) — it scaled four spacing tokens and one step of the type
ramp, so the two densities had different sets of relationships and one was chosen by nobody.

### Three widths, measured as geometry (#237)

    desktop 1440   sidebar 232x900 column, nav in 16 rows, work 1208 wide
    tablet   820   sidebar 820x48 strip,   nav in  1 row,  work  820 wide
    phone    390   sidebar 390x48 strip,   work 390, topbar wrapped to 126

Text comparison could never have seen the difference and did not — the earlier pass reported the
same words at 820 and 1440 while the layouts were identical, and again after they stopped being.
Dense tables scroll with the **first column frozen**: dropping columns by priority was refused
because an operator cannot tell a dropped column from an empty one, and cards everywhere was refused
because the vertical scan is what the density is for.

### "Why these were grouped", for a storm (#245, F84)

It rendered `links.slice(0, 30)` — in a 400-trap storm, thirty rows chosen by insertion order. It
now leads with a summary over **every** link: the weakest link and its margin over the threshold,
the strongest, the count, and which of the three named terms is carrying the grouping. The per-link
decomposition is one interaction away and **complete** when opened.

The completeness guard was **green under injection first**: driven against the corpus's own sixteen
links, reinstating the thirty-row cap changed nothing, so the assertion could not fail for the defect
it names. The fixture is now grown past thirty from the real captured links.

F84 was found by looking at the screen: the console has passed `detail.threshold` to this section
since v0.13.0 and the route never sent it, so the sentence degraded to something grammatical with
the only checkable number missing. `GET /api/situations/{sid}` now joins the configuration the
situation names — not the active one, because the threshold this grouping cleared is a fact about
when it was decided.

### What a browser found that no assertion could

F80, F83 and F84 were all found by opening the product, and none of them is visible to the DOM
harness — it has no layout, substitutes a recording double for d3, and cannot see whitespace. That
is now **seven** defects across two releases on screens the suite reports green. Two whitespace
collapses in this release's own new copy were caught the same way.

The same live pass found the F80 repair itself half-done, which is the last commit under this tag.
`.kv dd` is a grid item, and a grid item's default `min-width: auto` refuses to shrink below its
content's min-content width — so the column could not narrow and the capability chips never got the
chance to wrap. That, not the text, is what put the account screen 2 443 px off a phone. Reaching
for the text first was wrong twice: `overflow-wrap: anywhere` broke `classes.read` across two lines
as `classes.rea` / `d`, and softening it to `break-word` stopped the wrapping entirely, because the
chips carry no whitespace between them and the browser had no break opportunity in the whole run.
The list is now a wrapping flex row with `min-width: 0` on the column; `break-word` stays for the
case it is actually for, a 64-hex run id. That is where the `0, at all 3 widths` above comes from.

### Structure

`crosscutting/administration.py` splits out of `auth.py`, which reached 409 lines against a 400
guard with `DEBT_ALLOWLIST` empty and staying empty. Four modules under `views/` that were never
views move to `views/parts/` — `registry.js` imports seventeen and the directory held twenty-one.
**Nothing else moved**: a directory per tier would rename 15 static routes and rewrite 37 imports to
encode a fact the import graph already states (#239).

### Not in this release

The situation lifecycle — states, self-clear, manual clear, merge, split, move, semantic naming —
is v0.16.0, deliberately, because it is a schema and domain change. What was noticed while working
inside `situations.js` is in `docs/plans/v0.16.0-situation-lifecycle.md` (at `168ac7c`)
rather than half-built here.

## [0.15.2] - 2026-08-28 — "the fine-toothed comb"

**The product was installed six ways, booted, driven in a browser and fed real traps — and what
that found was fixed.** Thirteen findings, F66 to F78, every one reproduced by execution with a
control before anything was changed.

```
a failed startup       ->  hung, ignoring SIGTERM (32.0 s to SIGKILL)  ->  exits in ~1 s
5 env variables        ->  a bare ValueError naming the value          ->  named, exit 2
an unusable allowlist  ->  stored, 200 "saved", next boot cannot start ->  422, nothing written
the detail panel       ->  "Select something…" on 17 of 17 screens     ->  removed (#219)
a link row at 390 px   ->  51 px over, 30/30 pair labels clipped       ->  wraps, 0 clipped
queue_depth, receiver  ->  served on every poll, rendered nowhere      ->  on the Overview
a denied trap          ->  0 log lines, 0 warnings, 0 counters         ->  a banner naming it
a first boot           ->  13 migrations applied, silently             ->  says so, and where
the network graph      ->  1 of 4 nodes on canvas, r up to 80.7 px     ->  4 of 4, r <= 24
d3 (279 706 bytes)     ->  loaded on all 17 screens                    ->  on the 2 that draw
an operation test      ->  295 lines nothing ran                       ->  9 tests, 17 s, in qa
make eval              ->  byte-identical: c2e8a0ce…8b9b6f26
make qa                ->  1613 passed (was 1576);  coverage 95.94 %
runtime deps           ->  5, unchanged since v0.2.0.  migrations: 0
```

### The startup nobody could stop

`runner.run` opened the store and then did seventy lines of work outside any `try`; its cleanup
re-raised a failed task's exception before reaching the close; and uvicorn calls `sys.exit()` when
it cannot bind, which is a `BaseException` and leaves the event loop without resuming the
coroutine. Any of the three left an `aiosqlite` connection open on a **non-daemon** thread, and the
process then blocked in `threading._shutdown` after printing its traceback. Under
`Restart=on-failure` and `restart: unless-stopped`, a hung process is never restarted.

Measured with `timeout --signal=TERM --kill-after=20`, five ordinary misconfigurations — including
*the HTTP port is already in use* — needed `SIGKILL` after 32.0 s. Controls: the two settings the
design already refuses by name exited in 0.5 s. All five now exit (F66, #225).

Every setting that cannot be read now names itself and exits 2, including the ports' range, both
TLS variables, and `NETCORENOC_DB` (F69, #226). `POST /api/config` parses the allowlist **before**
the write, so an admin can no longer store a value that stops the next boot (F75).

### The console

The detail panel was populated by **no view of seventeen** — `situations.js` imported `setContext`
and never called it — so 320 px of every screen said *"Select something to see its detail here."*
It is removed rather than completed (#219). The per-term contributions turned out **not** to be
unreachable on a phone, as the brief predicted: they render in the work area. What was unreachable
is the pair each row is about, clipped 51 px past a non-wrapping row (F67, #220).

`queue_depth` and the five `receiver.*` counters are on the Overview, with a trap rate derived
between two polls and labelled with the window it covers (#222). A denied trap raises a warning
through the channel that already banners on every screen — a counter read, never a log line per
packet (F68, #227). A boot says which database it opened and which migrations it applied.

The Network graph had no centring force, an uncapped node radius and no `viewBox`: **one of four
nodes was on the canvas** and the largest circle covered 3.79 % of it. Now four of four, and 0.34 %
(F77). It is the screen the DOM harness substitutes a double for, so no test in this repository
could have seen it (#231).

### What was removed

`app/context.js`, `router.situationHref`, `registry.declaredCapabilities`, an `overview.js`
suppression for an import nobody used, and `eval/simulation/{drive_http,measure}.py` — 573 lines
imported by nothing (#232). Removal was chosen over completion in each case, and each decision says
so rather than calling a deletion a cleanup.

### The operation test

`tests/test_operation.py` boots `python -m netcorenoc.main`, sends sixteen real SNMPv2c PDUs from
four bindable sources over a real socket at their real 0.3 s gaps, and reads the outcome back over
HTTP as an admin and as a minted viewer token. Deterministic across two processes on a clock-free
projection of what the appliance decided (#224).

Driving it found **F76**: `dual_incident.json` says *"must stay separate"* and the two incidents
merge inside five seconds. Offline the same scenario scores `over_merge_rate 1.000, ari 0.000`
while `make eval` reports `pairwise_f1 1.0000` in aggregate and passes — a 16-event scenario is
0.2 % of a corpus a 1 051-event storm dominates. The test pins the failure deliberately and its
message says what to do when it goes red; repairing the correlator is F58/F61's disposition.

### Also

`flake.nix` had said `version = "0.1.0"` for fifteen releases and `tools/release_check.py` read
three of the four declarations (F73, #230). Three shipped files cited documents deleted in v0.15.0,
one of them **on screen** (F71). The timeline's caption described two encodings it does not have
(F72). F65's count was 50 and not 67 (F70), and it gets a reading rule rather than a guard (#229).
F63's intermittent test goes from 1 failure in 60 to 0 in 60, with a control proving the speed
check is still reachable. `MIGRATION.md` gains the two rows it owed — v0.15.1 shipped without one —
and the sentence above its table, which had said *"six of nineteen"* over twenty rows since
v0.15.0, is recomputed rather than nudged (F78).

## [0.15.1] - 2026-08-27 — "the package tree"

**The filesystem starts telling the truth about the architecture. No behaviour changes.**

```
src/netcorenoc/ root   ->  58 modules  ->  4   (__init__, __main__, main, runner: the entry surface)
layers                 ->  a dict of 62 module names in a test  ->  5 directories on disk
engine                 ->  46 modules in one bucket  ->  6 domains, ZERO cycles between them
imports rewritten      ->  666 statements across src/, tests/, eval/ and tools/
content census         ->  61 moved files, ZERO changed beyond their imports
make eval              ->  byte-identical: c2e8a0ce…8b9b6f26
make qa                ->  1576 passed (was 1558);  coverage 95.97 %
runtime deps           ->  5, unchanged since v0.2.0.  dev deps unchanged
migrations             ->  0.  routes, capabilities, audit actions, console: unchanged
```

The layer rule — *a layer may import downward and may import cross-cutting, never upward* — has
been tested since v0.7.3 against a dictionary of module names kept in `tests/test_layers.py`. The
disk was flat, so a module's layer was a **declaration**: a new module landed correctly only if its
author remembered to add a line. It is now an **observation** (#207): five top-level directories,
each one a layer, and a package root closed to everything but the four entry modules.

`engine` held 46 of the 62 mapped modules, which is a true description of all of them and a useful
description of none. It is six domains now — `correlate/`, `dataset/`, `model/`, `evaluation/`,
`report/`, `operate/` — derived from the import graph rather than from the names (#208). Measured
over the same 190 edges they form a **strict order with no cycles**; the grouping the plan sketched
has nine.

### The gate this release needed and did not have

`tests/behaviour_identity.py` seeds four databases from `eval/corpus/fiber_cut.json` through the
real ingest path at a fixed clock, drives every route the app registers as anonymous, viewer,
editor and admin, and pins the result at
`f2a74ae5bdde7c1bd615abc6516049b259c763e5887c917c53983c44ce47a9c7`. **That hash is unchanged from
before the first `git mv` to after the last one.** In a release that is entirely moves, *"the tests
pass"* is a weaker claim than *"the HTTP surface is unchanged"*, because the assertions were written
against the same code that produces the shape.

### Fixed

- **F64** — `test_documentation.py` filtered `COMMENT` and `STRING`, and PEP 701 moved f-strings out
  of `STRING` in Python 3.12, so every citation inside one has been invisible since. Exactly one
  existed, `#176` in `test_security_ui.py`, and v0.15.0 deleted that entry *on the measurement this
  blind spot corrupted*. The filter is widened and the entry restored (#215).
- **Three guards that had stopped checking anything**, each found by the move rather than by review:
  the seal-isolation guard read `node.module.split(".")[1]`, F24's receiver guard looked for
  `"netcorenoc.scoring"` as a substring, and five more read modules at literal paths with
  `if not path.exists(): continue`. All read `util.module_path` / `util.imported_modules` now, and
  a missing module raises instead of skipping.

### Changed

- The module-size guard measures a module's **body**, not its imports (#218). A longer import path
  wraps and had pushed `capture.py` from 398 lines to 402 — a package reorganisation consuming a
  module's budget. `COHESION_EXEMPT_CEILING` for `engine.py` **falls** 580 → 545.
- Two levels of package nesting where earned, never three (#210). It was one, never two, and the
  guard that said so exists — contrary to the plan for this release, which reports finding none.
- `from netcorenoc.correlate import …` is now `from netcorenoc.engine.correlate.correlate import …`,
  with **no compatibility re-exports** (#213). `netcorenoc`, `netcorenoc.main`, `netcorenoc.api` and
  `netcorenoc.store` are unchanged, so every documented entry point still resolves and
  `python -m netcorenoc.main` still starts the correlator.

### Known

- **F65** — 67 module paths written in prose still name the pre-move import path. None is an import;
  rewriting them inside a move release would forfeit the census that makes the move reviewable.

## [0.15.0] - 2026-08-27 — "the repository"

**`docs/` stops being a warehouse. `src/` does not change.**

```
docs/          ->  62 310 lines across 253 files  ->  5 206 across 24   (-91.65 %)
src/           ->  165 files, EXACTLY ONE differing by SHA-256: the version string
make eval      ->  byte-identical: c2e8a0ce…8b9b6f26
make qa        ->  1558 passed  (was 1554);  coverage ~96 %, not deterministic
runtime deps   ->  5, unchanged since v0.2.0.  dev deps unchanged
migrations     ->  0.  routes, capabilities, audit actions, console: unchanged
```

Coverage is quoted without a second decimal deliberately: five `make qa` runs on this tree gave
95.92, 95.94, 95.99, 96.01 and 96.01 %. The gate floor is 85 %, so the variation decides nothing —
but a figure that moves between runs should not be written down as though it did not.

### Removed

- **`docs/gates/`, `docs/scope/`, `docs/releases/` and `docs/security/`** — 242 files, 53 137
  lines: 173 phase-gate files, 22 scope documents, 24 build reports and 23 security reviews. One
  commit, because the four are a single strongly connected component of the internal link graph and
  no ordering deletes them separately and stays green.
- **`docs/architecture/`** — 21 files, 7 220 lines. Eighteen were drafts for releases that have
  since shipped; a draft for shipped code is a description written before the thing it describes.
- **291 lines of *"found while building vX"*** across eight sections of `ROADMAP.md`, which goes
  from 649 lines to 148 and is now open items only.
- **50 decision entries no code and no live document cites**, measured rather than judged.
  **Nothing was renumbered** — `src/` and `tests/` cite 130 distinct decision numbers in 295
  places, several as *"argued in #N rather than asserted"*.
- **The four duplicated test fixtures** (`tests/fixtures/{background_noise,fiber_cut,flapping_noise,olt_storm}.json`).

### Added

- **An eight-page manual** organised by what a reader is trying to do: `install`, `configure`,
  `operate`, `console`, `correlation`, `security`, `troubleshoot`, `architecture`. Written against a
  running appliance; every command in it was executed.
- **[`docs/findings.md`](docs/findings.md)** — every open finding, five bullets each, with a
  runnable reproduction and its measured output. Three are new: **F61**, **F62**, **F63**.
- **[`docs/record.md`](docs/record.md)** — where the deleted documentation went, the one rule for
  reading a `docs/gates/…` citation, and the new second home for the four pre-registration hashes
  and the simulated network's seed.
- **[`docs/plans/`](docs/plans/)** — specifications you cannot run, including briefs for v0.15.1
  (the package tree), v0.15.2 (the console, measured) and v0.15.3, stating measurements and open
  questions rather than designs.
- **A guard that every decision number cited in the tree resolves to an entry.** It found two
  dangling citations on its first run.
- **A guard that the loader's strip is exactly right**, with a control proving each half of it is
  load-bearing.

### Changed

- **A release now writes no gate document, no scope document, no build report and no security
  review** (#197). A finding is five bullets in `docs/findings.md`; a decision is six lines in
  `DECISIONS.md`; everything else is a commit message and a line here. Working notes are scratch
  files outside the repository. **This release practises the rule it institutes.**
- **Principle 8** was *"spec now, implement later — each version writes the next one's
  specification"* and is now **"the instrument precedes the change it measures"** (#200). The
  foresight was real and is kept; it never came from the documents, it came from the ordering.
- **The cartridge moves from v0.15.0 to v0.16.0** (#202). Nothing in its own argument moves.
- **`README.md`** 452 lines to 135; **`MIGRATION.md`** 1 410 to 123; this file 1 897 to 338.
- **`make replay`** replays `eval/corpus/fiber_cut.json`.

### The one number this release missed

The target was **under 5 000 lines of `docs/`** and the result is **5 206** — 206 over, a
91.65 % reduction rather than 92 %. Reported rather than closed by trimming something a reader
needs, because the arithmetic says where the remaining lines are and neither holder is free:

```
docs/analysis/   1 455   four hash-pinned pre-registrations, untouchable by directive
docs/adr/        1 513   156 entries at a measured mean of 6.1 content lines — the density
                         the format claims. 468 of those lines are one heading and two blank
                         separators per entry, and 130 numbers cited from code forbid renumbering
the rest         2 238   the eight-page manual, the roadmap, findings, record, and six plans
```

Two levers exist and both are the maintainer's, not this release's. Dropping the blank line above
and below every decision heading would save those 468 lines and put the tree at **4 738** — it
renders identically and makes the log materially harder to read, which is optimising the metric
against the thing the metric exists to protect. Trimming the manual would trade a stranger's first
hour for 200 lines. **The measurement stands as it is.**

### Fixed

- **Nothing.** No fix inside a move: no file under `src/` moves but the version string, and all
  five open findings are issued rather than repaired. **Intentional behaviour changes: zero.**

### Findings issued

- **F61 — F58's scope is stated backwards.** The `MIN_EDGE_N` guard is defeated by **6** ordinary
  alarms, not 52; and defeating it *in a storm* yields an entity affinity of exactly **0.0**,
  because `STORM_DAMPING` damps the pair mass while `observe_activation` leaves the marginals
  undamped. The branch documented as the hazard cannot move a grouping; the branch documented as
  safe produces 0.833.
- **F62 — the discrimination floor's decision half rests on one row.** Over the frozen 256-row
  background the champion links 255 probes and leaves one unlinked; of all 256 single-row deletions
  exactly **one** makes the incumbent fail the floor it is the reference for.
- **F63 — the admission speed check compares one order statistic against itself.** Over 250 paired
  runs of the *same* scorer class at the production budget the p99 ratio ranges **0.25 to 3.66** — a
  property of the machine, not the model, and nothing measures or pins the headroom.

## [0.14.0] - 2026-08-23 — "the model family"

**Three more scorer kinds this appliance trains and runs itself, and the first end-to-end walk of
the whole evidence chain.** Five kinds now exist — `additive`, `logistic`, `tree`, `forest`,
`gradient_boosting` — all in process, in pure Python, with **zero new dependencies** and **zero
migrations**: a kind is a `model_version` row and always was.

- **Exact attribution or the kind does not ship.** A tree predicts a leaf value, so contributions
  are exact marginal Shapley values over all 2³ = 8 coalitions; a model too large to tabulate is
  **refused rather than approximated**.
- **The admission band's lower bound became discrimination, not the clock** (#193): a scorer that
  links every probe or none is refused, which is a behavioural floor and the only form available
  to a model whose parameters cannot be read.
- **The chain walked end to end for the first time**, and ended in `INSUFFICIENT_EVIDENCE` — the
  outcome `PREREGISTRATION-0.14.0.md` registered in advance as a success.
- **Three findings.** F59 (the promotion gate measured one scorer and activated another) and F60
  (the console reported coded defaults as the active configuration) fixed; **F58 open**.
- The trap path stayed byte-identical, and is now pinned by a test rather than by a habit.

## [0.13.0] - 2026-08-15 — "the UI"

**The largest single change in the project's history, and the first whose deliverable is something a
human looks at.** `ui/app.js` — 52 738 bytes in one file — becomes an entry point plus 34 ES
modules. Sidebar navigation, per-role dashboards, the network graph, themes, the full admin surface.
Eight routes that had no screen got one.

Every screen was rendered and driven as every role while it was built, against the harness v0.12.0
built first. The 44 route/method pairs are order-byte-identical to the v0.7.1 baseline. **Still no
build step, no `package.json`, no npm** — and that is `tests/test_build_step.py`, not an intention.

## [0.12.0] - 2026-08-15 — "the instrument and the shape"

**Before rewriting 52 kilobytes that no test executes, build the thing that would notice. This
release changes no pixel.** That no test executed `app.js` was *demonstrated* rather than assumed:
with the file made unparseable by any JavaScript engine, the full suite still reported 1302 passed.

18 DOM tests now execute it, under `node:vm`, with no npm. The number was zero.

## [0.11.0] - 2026-08-14 — "champion/challenger"

**Promotion becomes possible, auditable and refusable — and on this corpus it refuses.** The slow
loop proposes a scorer swap with its evidence, an admin approves, and the swap is one more immutable
row. Against the real corpus the gate returns `INSUFFICIENT_EVIDENCE`, **the sealed holdout is not
read, and its query count remains 0.** `PREREGISTRATION-0.11.0.md` §6.1 predicted that before any of
this release's code existed. That is the expected result and a successful release.

## [0.10.1] - 2026-08-13 — "the corrections v0.10.0 earned"

A guard that was not merely untested but **wrong** (F50: `incidents.resolve` took the minimum over
the walk, not over the cycle), a conclusion about a statistic that ran backwards, and a reported
number that did not reproduce — all three fixed **without moving a line of the plan those numbers
were measured against**. No migration, no new route, one declared behaviour change.

## [0.10.0] - 2026-08-12 — "the honest judge"

**An evaluation whose verdict cannot be produced by the thing being evaluated, and a holdout built
and deliberately not spent.** Held-out evaluation split by time or by incident, **never at random**,
scored on over-merge and under-merge. It does not produce a better model; it produces the machinery
that could one day tell whether one is better. Verdict on this corpus: `INSUFFICIENT_EVIDENCE`,
holdout queries **0** — the pre-registered expected outcome.

## [0.9.2] - 2026-08-10 — "the evidence boundary"

A corrective release. `labels.py` recorded `excluded_count` as the raw length of a **client-supplied
list**, never intersected with the server's own bag, and three reports multiplied it. **A floor
computed from something the subject controls is not a floor.** A number describing the evidence is
now derived by the server; a number describing the client may be derived from the client; where they
meet is a named, stored, auditable act.

## [0.9.1] - 2026-08-08 — "the partial split"

The operator can say **which** members do not belong. A `split` verdict used to assert *"these are at
least two situations"* without saying which, so it supported no pairwise claim at all — the minority
class, the only source of negative evidence in the system, was also the least informative label it
knew how to collect. Existing labels are untouched.

## [0.9.0] - 2026-08-03 — "shadow mode"

**A challenger runs beside the champion and writes its opinion where nobody acts on it.** The
built-in scorer decides everything; nothing groups differently. The release's most valuable output
is not a model but two numbers — how well the champion already agrees with operators, and whether
there is enough signal to learn anything at all. **The second came back *no*,** which is the release
succeeding.

## [0.8.1] - 2026-08-02 — "the dataset has a governed lifecycle"

**F44 — the operational prune deleted human labels.** v0.8.0 designed a lifecycle for the rows it
created and did not check the one the repository already had: in a default deployment the release's
own deliverable evaporated after seven days, taking the least reconstructible asset in the system
with it. No schema change, no migration; `make eval` byte-identical.

## [0.8.0] - 2026-08-01 — "the scoreboard"

**Capture the operator feedback as a durable dataset, and measure its bias. Trains nothing.** Every
ML release from v0.9.0 on consumes what this one captures, and **capture is irreversible**: `A` and
`E` decay continuously, `alarm` is mutated on re-fire, situations merge and lose their membership. A
field not captured at the moment of decision is not captured late — it is captured never. Migration
`0008`: four tables, and capture on by default.

## [0.7.5] - 2026-07-31 — "the click means what the operator meant"

Makes the operator's click mean what the operator meant, and makes the two guards that protect
v0.8.0 actually guard. **Exactly four intentional behaviour changes**, three of them in the browser —
and the entry stated plainly that the suite did not prove those three, because there was no
JavaScript runtime in the repository yet. That admission is what v0.12.0 was built to end.

## [0.7.4] - 2026-07-31 — "no contradictions, no unowned debt"

Closes every loose end the v0.7.x series left, so v0.7.5 and v0.8.0 start from a repository that
agrees with itself. **F40 and F41**, both in the route-declaration gate, both found by adversarial
probing and **reproduced by execution** rather than by reading.

## [0.7.3] - 2026-07-30 — "the data and engine layers"

Internal structure only. `store.py` — 1 512 lines, 109 methods on one class — becomes eighteen
modules split along its own section comments, largest 213 lines, one level deep.
`from netcorenoc.store import Store, …` keeps working verbatim.

## [0.7.2] - 2026-07-30 — "the HTTP package"

Internal structure only. v0.7.1 closed six findings and four lived in `api.py` — one 1 752-line file
holding the CSRF gate, identity, the policy cache, capability and scope resolution, the audit
helper, the rate limiter, the transaction discipline **and** forty handlers. It becomes a package,
and the string-joined route/permission convention becomes **a declaration that fails before the
process can serve**.

## [0.7.1] - 2026-07-29 — "the write perimeter"

**A security patch.** Six confirmed defects (F34–F39) in which a v0.7.0 guarantee was enforced on
reads and not on writes — and one of the scope resolver's own inputs, the operator label, was
writable by the very role the scope constrains.

> **Authorization never reads data the constrained party can write, and a write is inside the
> perimeter or it is not inside it at all.**

## [0.7.0] - 2026-07-25 — "governance"

An admin can define what each role and principal may **do** and may **see** — stored, audited policy
read through the **existing** single decision points. No new authorization mechanism, no second
decision site, nothing on the ingest path. **With no stored policy, v0.7.0 is byte-identical to
v0.6.0**; migration `0006` seeds no rows, and that parity is a release gate rather than a claim.
Resolved permissions are `ceiling(role) ∩ granted(role) ∩ granted(principal)`.

## [0.6.0] - 2026-07-25 — "the scoring seam"

The correlation formula stops being a hard-coded expression and becomes the default implementation
of a **versioned, swappable, explainable interface**, with admin-tunable parameters, safe preview
and one-click rollback. **Grouping behaviour does not change** at the default parameters.

⚠ **Breaking:** the legacy `OPTICORR_*` environment aliases are removed and now refuse at startup
rather than being ignored — an ignored `OPTICORR_ALLOWLIST` would mean every trap source accepted
while the operator believed otherwise. See [`MIGRATION.md`](MIGRATION.md).

## [0.5.0] - 2026-07-24 — "legible, installable, contributable"

Structure only; the running correlator does not change. The PyPA `src/` layout, so tests run against
the **installed** package — the standing guard against the F12 class of bug.

## [0.4.0] - 2026-07-23 — "trustworthy by construction"

Security and reliability hardening under a new identity: renamed to **NetCoreNOC** (#34), import
package `netcorenoc`, env prefix `NETCORENOC_*`, session cookie `netcorenoc_session`. Legacy
`OPTICORR_*` honoured for one version with a warning. The cookie rename forces a one-time re-login.

## [0.3.0] - 2026-07-23

**Entity identity — learning *what* is alarmed, not merely who reported it.** A network element
starts as one entity and is subdivided only when the trap stream proves, statistically, which
varbind names the alarmed sub-object: `S = 0.35·R + 0.45·X + 0.20·D`, promoted only above
conservative floors. Cold start is byte-identical to v0.2.0 on every fixture.

⚠ **Breaking:** the shared `API_TOKEN` is removed. Issue a service token per client.

## [0.2.0] - 2026-07-20

Identity, role-based authorization and a **tamper-evident, hash-chained audit log**, plus
remediation of six findings from the independent v0.1.0 security review. `scrypt` at n=2¹⁷,
server-side sessions, per-username and per-IP exponential lockout with no user enumeration, a
bootstrap admin printed once, forced password change. **The ingestion path is unchanged and still
lossless**; every control lives on the HTTP side.

## [0.1.0] - 2026-07-19

First release: a zero-configuration SNMP trap correlator in one Python process, one SQLite file and
one web UI.

- SNMPv2c trap receiver on UDP 162 with a source allowlist, defensive parsing and raw quarantine —
  **nothing can crash or block ingestion**.
- Zero-config discovery: devices from source IPs, classes from trap OIDs, vendors from a bundled
  IANA table. No MIBs, no inventory, no topology file.
- Incremental learning of the class-affinity matrix `A` and the entity-affinity matrix `E` by
  evidence-discounted normalised PMI with exponential forgetting, an `n ≥ 5` trust threshold and
  10× damping during storms. **The learned graph is the living topology.**
- Correlation by the three-term link score over a 120 s window; situations as connected components;
  the three terms stored on every link, so a grouping can always be explained.
- Probable root from learned temporal precedence; raise/clear pairs learned from strict alternation.
- SQLite (WAL) with plain-SQL forward-only migrations; state survives restarts.

[0.15.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.15.0
[0.14.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.14.0
[0.13.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.13.0
[0.12.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.12.0
[0.11.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.11.0
[0.10.1]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.10.1
[0.10.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.10.0
[0.9.2]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.9.2
[0.9.1]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.9.1
[0.9.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.9.0
[0.8.1]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.8.1
[0.8.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.8.0
[0.7.5]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.7.5
[0.7.4]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.7.4
[0.7.3]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.7.3
[0.7.2]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.7.2
[0.7.1]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.7.1
[0.7.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.7.0
[0.6.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.6.0
[0.5.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.5.0
[0.4.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.4.0
[0.3.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.3.0
[0.2.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.2.0
[0.1.0]: https://github.com/leonardoSaaads/NetCoreNOC/releases/tag/v0.1.0
