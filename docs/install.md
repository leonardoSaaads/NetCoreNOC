# Installing NetCoreNOC

Every route gives you the same thing: **one appliance, one PostgreSQL schema, one static web
console**, with no build step. **Kubernetes is the default**: it is the route for production (two
appliance pods, a database in three zones, 99.9 %). Docker Compose is the route for one host — a
trial, a lab, development, or a small network where 99 % is enough.

The appliance runs on **Python 3.14** and **PostgreSQL 18** — the versions the image ships and CI
tests. PostgreSQL 17 is accepted, for a managed service a release behind. Docker Compose brings its
own PostgreSQL; every other route points `NETCORENOC_DATABASE_URL` at one — on the same host, on
your own cluster, or a managed one such as Supabase ([`configure.md`](configure.md#database)).

| Route | Use it when | Availability |
|---|---|---|
| [Kubernetes](#kubernetes) — **the default** | production: several nodes in three zones; managed from inside and outside the network it watches | 99.9 % (ADR #542) |
| [Docker Compose](#docker-compose) | one host; the shortest path to a running appliance, hardened, with backups | 99 % (ADR #540) |
| [Docker](#docker) | you bring the database and the orchestration | yours |
| [pip and systemd](#pip) | no containers; your own PostgreSQL | yours |

Then read [`operate.md`](operate.md) — the first-boot password is printed once and there is one
detail about signing in that will otherwise look like a bug.

## The installer: one command (ADR #547)

On a Linux host (amd64 or arm64), the installer asks how NetCoreNOC should run, prints the plan,
and changes nothing until it is confirmed:

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/install.sh | sh
```

| Mode | What it does |
|---|---|
| `compose` | the [Docker Compose](#docker-compose) route below, written as `.env` and `docker-compose.override.yml` beside the unchanged `docker-compose.yml`: HTTPS with a certificate made on the spot, your own, or a Cloudflare Tunnel; its own PostgreSQL or a managed one; backups on the host or copied to S3 |
| `k3s` | one server the Kubernetes way (a branch office, a VPS): k3s with Traefik and its Gateway API CRDs off, Envoy Gateway, cert-manager (Let's Encrypt over HTTP-01 or Cloudflare DNS-01), CloudNativePG, the chart with one instance of each, traps through a broker proxy |
| `kubernetes` | the [Kubernetes](#kubernetes) route on the cluster `kubectl` points at: the operators, the GatewayClass and issuer, the namespace with Pod Security `restricted`, the Secrets — made by the installer, never by the chart — then `helm upgrade --install` |
| `proxy` | a [broker proxy](runbook.md#5-a-proxy-in-front-of-every-broker) for a remote site, as a systemd service, downloaded from your appliance. [Only the proxy](#only-the-proxy) is shorter |

### Only the proxy

A site's host needs none of the rest: one script installs the proxy alone (ADR #562). **The
broker's page gives the command with the address and the token already in it**; copy it from there.
By hand, this one asks for both:

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/src/netcorenoc/proxy/install_proxy.sh | sh
```

It installs a systemd service, or a container where the host has no systemd or no Python 3.10
(`--docker` asks for one), tests every step to the appliance, and upgrades when it is run again.
The program itself always comes from your appliance. Everything else is in
[the proxy's guide](../src/netcorenoc/proxy/README.md).

**Root, once, and the host checked first** (ADR #552). Run it as yourself or with `| sudo sh` —
not `sudo curl … | sh`, which makes only curl root. Right after the mode is chosen, Compose, k3s and
the proxy start again as root through `sudo`, `doas` or `run0`; the `kubernetes` mode stays yours
(your kubeconfig). Then the host is checked for what the mode needs — Docker and Compose v2, cgroup
v2 and systemd or OpenRC for k3s, Python 3.10+ for the proxy, free ports, memory and disk, the
firewall, SELinux, a local Ollama — and each lack is said with the command for this distribution:

| Distribution | Its words |
|---|---|
| Debian, Ubuntu | `apt`: Ubuntu `docker.io docker-compose-v2`, Debian 13 `docker.io docker-compose`, Debian 12 Docker's own packages; ufw's rules for k3s |
| Fedora, RHEL, AlmaLinux, Rocky, Oracle | `dnf`, Docker's own repository, firewalld's rules for k3s, `kernel-modules-extra` on RHEL 10, SELinux labels set for the mounted files |
| openSUSE, SLES | `zypper` |
| Alpine | `apk` (`bash` first), OpenRC — k3s's installer takes it |
| Arch | `pacman` |
| NixOS | the configuration to add — `virtualisation.docker.enable`, `services.k3s` — never an imperative install; the proxy runs in Docker there (`/etc` is read-only): use [its own installer](#only-the-proxy) |

**k3s on one node** (ADR #553) asks for 2 CPUs and 4 GB of memory (3 GB at the least), and warns
under 15 GB free.
Under 4 CPUs or 7.5 GiB, the installer reads what the node allocates and sizes the appliance
(500m CPU, 768 MiB) and its database (500m, 1 GiB); the database has one instance and no
synchronous replica, and the Gateway one Envoy proxy. **Run it again after a failure**: what was
done is kept, and a release an earlier attempt left behind is settled first — rolled back to its
last good revision, or, if it never ran and made no database, removed so the run installs afresh.
Where it stops, it names the step's file and line, the command and its exit status, and what in
the namespace is not ready ([troubleshoot](troubleshoot.md#installing)).

### k3s on three servers

Three servers ride out the loss of any one (ADR #557): etcd keeps its majority, and the appliance's
standby and a database replica run on the others. They need one network between them (TCP 6443,
2379–2380, 10250 and 5001, UDP 8472), synchronised clocks and distinct hostnames; Debian, Ubuntu
and the RHEL family were tested together. On the **first server**, install with `--mode k3s` as
above, then:

```sh
sudo netcorenoc nodes add
```

It prints the one command to run on each other server, and the cluster's token (a secret: put it in
a file only root can read, or paste it when asked). On **each other server**:

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/install.sh | sudo sh -s -- --mode k3s --join FIRST-SERVER-ADDRESS --join-token-file /root/netcorenoc-join.token
```

A joining server asks nothing else: it opens its firewall (firewalld or ufw) to the others, joins,
and waits to be Ready. Back on the first server, `nodes add` sees three servers and spreads
NetCoreNOC over them: two appliances and three database instances, one per server. A release's image
is pulled by each; one built from the source is shared by k3s's own registry mirror;
`netcorenoc-mirror-check` on every server restarts k3s if that mirror stays down after a power loss (the pods keep running). `sudo netcorenoc
nodes` lists the servers on any of them. Point devices and the console at all three addresses (one
DNS name with three A records), and send traps through a [broker proxy](runbook.md#5-a-proxy-in-front-of-every-broker),
which keeps them while a server is lost.

**What you see** (ADR #554). By default, one line a step, as `docker compose up` shows its work:
a spinner and the step's time while it runs, a ✔ when it is done. Every command's own output goes
to a log, `/var/log/netcorenoc/install-YYYYmmdd-HHMMSS.log` (root only, the last ten kept). When a
step fails, the installer prints the **probable cause** and what to do — read from that step's
output against the causes installs have met (a full disk, DNS, a TLS-inspecting proxy, Docker Hub's
rate limit, a port taken, a node too small, a certificate that cannot be used, the appliance's own
last error…) — then the step's last lines and where the log is. When no known cause matches, it
says to run it again with **`--debug`** (or `NETCORENOC_DEBUG=1`): every command and its output as
it happens, the time of each step, and what the containers or the cluster report. Running it again
is safe: it keeps what it did.

**After Done**, the installer prints the first steps — the console's address, how to sign in, how
to trust its certificate, where traps go, how to keep the two key files — and leaves one command,
`netcorenoc`, for every day: `sudo netcorenoc status | logs | password | ca | keys | doctor |
restart`, each printing the `docker` or `kubectl` command it runs. [first-steps.md](first-steps.md)
explains each line for someone new to Docker and Kubernetes, and how the connections are protected.

**Settings at install time** (ADR #554): `--env NAME=VALUE`, repeatable, for the settings of
[configure.md](configure.md) the installer does not decide itself — `ALLOWLIST`,
`TRUSTED_PROXIES`, `RETENTION_DAYS`, `AUDIT_RETENTION_DAYS`, `REARM_S`, `KPI_TARGET_S`,
`KPI_LIMIT_S`, `NOC_CHECK_S`, `SPOOL_MAX_MB`, `DB_READERS`, `DB_STATEMENT_CACHE`,
`DB_CONNECT_TIMEOUT_S`, `DB_TCP_USER_TIMEOUT_S`, `LOG_JSON` — or the "advanced settings" step at the
terminal. Each is checked before anything is done; a secret, a port or a path is refused (those are
files, questions or the deployment's). They are kept in `/etc/netcorenoc/settings.env`, so a later
run keeps them; `--env NAME=` removes one. Compose gets them in `docker-compose.override.yml`, the
chart in its values (`appliance.*`, `extraEnv`). On k3s, `TRUSTED_PROXIES` is k3s's pod network
(10.42.0.0/16) unless given.

`--check` runs the checks alone and changes nothing:

```sh
bash deploy/install/netcorenoc-install --check --mode compose
```

Read it before running it (`curl -fsSLO …/install.sh && less install.sh && sh install.sh`).
`--dry-run` prints every command and file and changes nothing; every question has a flag, so it
runs unattended (`… | sh -s -- --mode compose --yes`); secrets are typed or read from files, never
from a flag. It installs the latest release, checked against the release's `SHA256SUMS`, and pulls
the images that release published, by digest (ADR #569): nothing is compiled on your server. A commit
that is not a release (`NETCORENOC_VERSION=main`), or `--build`, builds them from the source. Each
module and each choice: [`deploy/install`](../deploy/install/README.md).

## Sizing

The installer asks **how many devices will send traps** (`--devices N`, 100 by default) and sizes
the host for **two years** at that size. Below the advice it warns and goes on; it stops only below
what the install needs (k3s: 2 CPUs and 3 GB). Compose's containers get the step's limits; on
Kubernetes and k3s, the database's volumes grow with it.

| Devices | vCPU | Memory | SSD disk | Compose limits (appliance · database) |
|---|---|---|---|---|
| up to 50 | 2 | 4 GB | 40 GB | 2 CPUs, 512 MiB · 2 CPUs, 1 GiB (the file's own) |
| up to 500 | 4 | 8 GB | 100 GB | 2 CPUs, 1 GiB · 2 CPUs, 2 GiB |
| up to 2 000 | 8 | 16 GB | 200 GB | 4 CPUs, 2 GiB · 4 CPUs, 4 GiB; database volume 50 GiB on Kubernetes |
| up to 10 000 | 16 | 32 GB | 800 GB | 4 CPUs, 3 GiB · 8 CPUs, 8 GiB; database volume 200 GiB on Kubernetes |
| more | Kubernetes on three nodes and a managed database | | | |

It also measures **the disk's speed** — the time of one synchronous 8 KiB write where the data
goes, what a database commit waits for: up to 2 ms is an SSD, up to 10 ms is slow, beyond is too slow
(k3s asks under 10 ms of its datastore) — and whether **the clock** is kept by NTP (certificates and
the authenticator codes at sign-in depend on it). `sudo netcorenoc doctor` runs the same checks later.

**How the table is reckoned** — conservative on purpose:

- **Traps**: 200 a device a day on average. A storm is 20 traps/s from one device (the threshold
  Broadcom's Spectrum uses to call a device's traps a storm). Classification is one process: about
  **200 traps/s sustained**, measured worst case (every trap a distinct alarm; `tools/db_bench.py`,
  PostgreSQL 18, 4 vCPUs at 2.1 GHz: 203.6 traps/s, 4.2 CPU-seconds per 1 000 traps, console reads at
  p95 38 ms meanwhile). Above that rate the spool, on disk, holds the backlog until it is cleared:
  nothing is dropped while it has room (`NETCORENOC_SPOOL_MAX_MB`, 2 GB).
- **Disk**: 3 KB a trap kept (measured worst case: 52.7 MB for 20 000 distinct alarms and their
  samples), 7 days of traps (`RETENTION_DAYS`), the write-ahead log, 14 days of backups, 20 GB for
  the system and the images, 30 % spare: about **20 GB + 65 MB a device**. A year of audit log
  (`AUDIT_RETENTION_DAYS`) is small beside it.
- **Memory**: the database's working set (a week of traps) in its cache, the appliance's three
  processes, the console's readers and the agents.
- **CPUs**: the database, the console and the agents beside classification at a storm's peak.

Compared with a poller: Zabbix sizes by the metrics it collects — 1 000 metrics on 2 CPUs and 8 GB,
10 000 on 4 CPUs and 16 GB, 100 000 on 16 CPUs and 64 GB ([Zabbix requirements](https://www.zabbix.com/documentation/current/en/manual/installation/requirements)).
NetCoreNOC polls nothing: its load is the traps the devices send, which is why the same host holds
more devices here. Kernel buffers: the installer raises `net.core.rmem_max` to 32 MiB
(`/etc/sysctl.d/90-netcorenoc.conf`) so a burst of traps waits in the socket instead of being dropped
by the kernel. Containers' logs are rotated (Docker's `local` driver, 5 × 20 MB each).

## Kubernetes

The chart [`deploy/helm/netcorenoc`](../deploy/helm/netcorenoc/README.md) (Helm 4) runs two
appliance pods — a **leader** and a **standby** that takes over when it stops — a CloudNativePG
cluster of three instances with a synchronous replica and continuous backups, traps through a UDP
load balancer that keeps each device's address, and the console through Gateway API by an
**internal** and an **external** way in. Every value, with the situation it is for, is in its
[`values.yaml`](../deploy/helm/netcorenoc/values.yaml); `values.schema.json` refuses a misspelt one.

**What the cluster needs first** (a platform team's, usually):

| Need | Tested with (December 2026) | Why |
|---|---|---|
| Kubernetes 1.35+, nodes on **cgroup v2**, three zones | 1.37 | in-place resize of the pods (`pods/resize`, GA in 1.35); the kubelet refuses cgroup v1 by default (KEP-5573); a zone lost is not an outage |
| [CloudNativePG](https://cloudnative-pg.io/) and its **Barman Cloud plugin** | 1.31.0, plugin v0.16.0 | the database's failover, WAL archive and base backups; the operator's built-in Barman support is deprecated |
| Object storage | S3, GCS, Azure Blob; on your own servers any S3-compatible store (the lab: SeaweedFS) | backups and point-in-time recovery, **away from the cluster they protect** |
| cert-manager and a Gateway API controller | cert-manager v1.21.3, Gateway API v1.6.0, Envoy Gateway v1.9.0 | the console's certificates and both ways in; ingress-nginx was retired in March 2026 |
| A UDP load balancer that keeps the source address | the cloud's, or MetalLB v0.16.2 on own servers | `externalTrafficPolicy: Local`: the allowlist and each element's identity are the device's address |
| Secrets from the organization's vault | External Secrets Operator 2.x; or Secrets made with SOPS or Sealed Secrets | **the chart never generates a secret** |

**Managed from inside and from outside.** Run the cluster where an attack on the network the NOC
watches cannot also take the NOC away, and keep two ways in: `gateway.internal` for the operators'
network and `gateway.external` for the provider's way in from outside, each with its own address,
hostname, certificate and allowed networks (`allowedCIDRs`, required on the external one).

**Install** (the release's namespace labelled `pod-security.kubernetes.io/enforce=restricted`):

1. Put `secret.key` and `secrets.key` (32 random bytes each, base64) and the runtime role's
   password in the vault, and name them in `keys.externalSecret` and
   `database.cnpg.appRole.externalSecret` — or create the Secrets yourself (`keys.existingSecret`).
   **Keep a copy of both key files apart from the database**: without them a restored database's
   sealed values cannot be read.
2. Point `database.cnpg.backup` at the bucket (`destinationPath`, `endpointURL`, credentials, and
   `endpointCA` for a private CA).
3. Set `gateway.internal.hostname`, `gateway.external.hostname` and their
   networks, `traps.service.loadBalancerSourceRanges`, and `appliance.trustedProxies` (the
   Gateway's proxies' network).
4. Install the published chart, below. It holds its release's image, by digest.
   The migration Job runs as the schema's owner; the notes say where the bootstrap administrator's
   one-time password is printed, once.

```sh
helm install netcorenoc oci://ghcr.io/leonardosaaads/charts/netcorenoc --version 0.35.0 \
  -n noc -f your-values.yaml --wait --timeout 20m
```

**By digest, or from your own registry.** A tag can be moved, a digest cannot: `helm pull` prints the
chart's, and `oci://…/charts/netcorenoc@sha256:<digest>` installs exactly the one you reviewed
([how to check who built it](#verifying-a-release)). Where the cluster reaches only your
organization's registry (Harbor, zot, ECR, Artifact Registry, ACR), copy both there and say where
the image is; its digest is the same everywhere:

```sh
helm pull oci://ghcr.io/leonardosaaads/charts/netcorenoc --version 0.35.0     # netcorenoc-0.35.0.tgz
helm push netcorenoc-0.35.0.tgz oci://registry.example/charts
docker buildx imagetools create --tag registry.example/noc/netcorenoc:0.35.0 \
  ghcr.io/leonardosaaads/netcorenoc:0.35.0                                    # every processor's
helm install netcorenoc oci://registry.example/charts/netcorenoc@sha256:<digest> \
  -n noc -f your-values.yaml --set image.repository=registry.example/noc/netcorenoc --wait --timeout 20m
```

`helm upgrade` takes the same references. The lab installed and upgraded from a local registry this
way; a wrong digest is refused before anything is applied. From the source, the chart is
`deploy/helm/netcorenoc` and the image its release's tag.

**Port 80 answers a redirect, nothing else.** Each way in has an HTTPS listener and, with
`httpRedirect` (on by default for the internal one), a listener on port 80 whose only route sends
`301` to the same path over HTTPS — and that Let's Encrypt's HTTP-01 challenge needs. The
community Ingress NGINX controller was retired in March 2026; nothing in NetCoreNOC uses it, and any
Gateway API implementation (Envoy Gateway, Cilium, Istio, a cloud's) serves the chart's `Gateway`
and `HTTPRoute`s.

Then point the devices at the trap Service's address (`kubectl -n noc get svc netcorenoc-traps`) —
or, for a remote network, at a **broker proxy**: it resends what a switch between pods would lose.
Config → Availability shows both pods, the database cluster and the last backup.

### In production, on three nodes

One node in each zone holds one appliance pod at most and one database instance. Beyond the table
above, the platform gives every node four things (December 2026):

| Need | How | Why |
|---|---|---|
| etcd with mutual TLS | the default of kubeadm, k3s, RKE2 and Talos (`--client-cert-auth` and `--peer-client-cert-auth`, checked in the lab's kind); a managed cluster's provider runs etcd itself | etcd holds every Secret, the key files among them |
| Secrets encrypted at rest | an `EncryptionConfiguration` with a **KMS v2** provider (the default on EKS); `aescbc` or `secretbox` leave the key on the control plane's disk; KMS v1 is disabled since 1.29 | the key files open every sealed value; with External Secrets the vault keeps the original |
| A hardware watchdog | Talos `WatchdogTimerConfig` (`/dev/watchdog0`, 10 s at least); elsewhere systemd's `RuntimeWatchdogSec` | a hung kernel reboots instead of holding the leader's lock or the primary's volume |
| The kubelet's own watchdog | `WatchdogSec` in its systemd unit (beta, on by default since 1.32) | a hung kubelet is restarted |

CloudNativePG guards the database by itself: since 1.27 a primary that reaches neither the API
server nor another instance shuts down within its liveness timeout (30 s), and `failoverDelay`
stays 0, so a replica is promoted at once. The appliance's watchdog (`appliance.watchdogSeconds`,
60 s) is longer, so a partitioned leader stops after its database has. A node powered off for good
needs one command from an operator ([`runbook.md`](runbook.md#a-node-that-is-gone-for-good)).

Sources: Kubernetes, [Encrypting confidential data at rest](https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/)
and [Using a KMS provider](https://kubernetes.io/docs/tasks/administer-cluster/kms-provider/);
[AWS EKS envelope encryption](https://docs.aws.amazon.com/eks/latest/userguide/envelope-encryption.html);
[kubelet systemd watchdog](https://kubernetes.io/docs/reference/node/systemd-watchdog/);
[Talos WatchdogTimerConfig](https://www.talos.dev/v1.12/reference/configuration/runtime/watchdogtimerconfig);
CloudNativePG, [Failover](https://cloudnative-pg.io/docs/1.30/failover) and
[Instance manager](https://cloudnative-pg.io/docs/1.30/instance_manager).

### Two nodes

Two servers — a control plane that also runs workloads, and a worker — are the smallest cluster
that rides out the loss of a server, and only of one: the one **without** the control plane. The
installer reads the cluster and shapes the release for it (ADR #555):

| Nodes that take workloads | Appliance pods | Database instances | CloudNativePG's and Envoy Gateway's operators |
|---|---|---|---|
| 1 | 1 | 1 | one pod each |
| 2 | 2, one on each | 2, one on each, `dataDurability: preferred` | two pods each, one on each node |
| 3 or more | 2 | 3, `required` | two pods each |

Pods are sized by what the smallest node can still allocate — its allocatable less what is already
asked for there (a kubeadm control plane asks for about 1 CPU). With `preferred`, the database keeps
writing while one instance is away; `required` would stop every write until it returned.

What the platform does for two nodes (kubeadm sets both on its control plane):

```sh
kubectl taint nodes <control-plane> node-role.kubernetes.io/control-plane:NoSchedule-
kubectl label nodes <control-plane> node.kubernetes.io/exclude-from-external-load-balancers-
```

With the label left on, MetalLB never announces the trap address from that node, and **while the
leader runs there no trap arrives**; the installer names such a node and offers to remove the label.

**The cluster's DNS on both nodes.** kubeadm and the clouds run two CoreDNS; k3s, k3d and minikube run
one, and with its node goes every name in the cluster. The appliance keeps the address of a database it
already knew (ADR #577), but a pod that starts meanwhile finds nothing. The installer sees it and asks:

```sh
kubectl -n kube-system scale deployment/coredns --replicas=2
```

Measured on Ubuntu Server 24.04 (control plane) and Debian 13 (worker), kubeadm 1.37.0, Calico,
MetalLB 0.15.3, CloudNativePG 1.31.0 and Envoy Gateway 1.9.0, with 10 numbered traps a second
straight at the trap address and a server powered off holding the leader, the database's primary
and both operators' leaders:

| Lost | Database promoted | New leader | Console back | Traps lost |
|---|---|---|---|---|
| the worker, before ADR #555 (one operator pod each) | +399 s | +430 s | +431 s | 4 310 of 6 000 |
| the worker | +74 s | +83 s | +84 s | 813 of 4 800 |
| the control plane's node (leader and primary on the worker) | — | +329 s, after it returned | — | 2 396 of 4 800 |

**The control plane's node is the one two nodes cannot lose.** With no API server nothing is
rescheduled or relabelled, and CloudNativePG's primary — on the surviving node too — steps down
within seconds, its primary lease not renewed, rather than risk a second primary. The appliance
spools what arrives for its watchdog's 60 s, then steps down until the control plane returns. For
that, three control-plane nodes: etcd keeps a majority with one of three gone, never with one of
two.

### How soon a dead server is noticed

About 80 s is Kubernetes' own floor: the node controller marks a silent node's pods not Ready after
its grace (`node-monitor-grace-period`, 50 s), CloudNativePG promotes the replica then, and the
standby takes the lock at once. Nothing was lost when the node came back. **Broker proxies** at the
sites hold the traps through such a switch and send them after: none was lost through any server's
loss in the k3d drills ([the lab](../deploy/helm/lab/README.md#k3s-three-servers-on-k3d-adr-546-547)).

**Only a server with both the leader and the primary on it waits for that**: with the leader alone it takes 5 s (ADR
#623). Where 80 s is too long, the cluster's own grace can be shorter. On k3s, in `/etc/rancher/k3s/config.yaml` of each
server, then a restart of k3s one server at a time:

```yaml
kube-controller-manager-arg:
  - node-monitor-grace-period=20s
  - node-monitor-period=2s
kubelet-arg:
  - node-status-update-frequency=4s
```

Measured with it: 44 s instead of 80. The price: a server too busy to report for 20 s is called lost, and its pods are
taken out of every Service until it does. Leave it as it is where servers run hot, the network between them is long, or
other applications share the cluster.

Sources: Kubernetes, [Options for highly available topology](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/)
and [taint-based evictions](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/#taint-based-evictions);
CloudNativePG, [Replication](https://cloudnative-pg.io/docs/1.30/replication) (`dataDurability`),
[Failover](https://cloudnative-pg.io/docs/1.30/failover) and
[Installation](https://cloudnative-pg.io/documentation/preview/installation_upgrade) (the operator's
replicas); [Talos, workloads on the control plane](https://docs.siderolabs.com/talos/v1.14/deploy-and-manage-workloads/workloads-on-controlplane)
(the load-balancer label); [Testing CloudNativePG preferred data durability](https://ardentperf.com/2025/10/05/testing-cloudnativepg-preferred-data-durability/)
(two instances, third-party).

**A laptop rehearsal**, with every dependency and the failover drills measured:
[`deploy/helm/lab`](../deploy/helm/lab/README.md). Failover, restore and resizing:
[`runbook.md`](runbook.md#8-kubernetes).

## Docker Compose

From a release's source archive (`netcorenoc-<version>-src.tar.gz`, on its
[GitHub page](https://github.com/leonardoSaaads/NetCoreNOC/releases)), which names the images it
published, by digest:

```sh
docker compose --env-file deploy/images.env up -d --no-build     # and --env-file .env, once you have one
```

From a clone, the images are built from it:

```sh
docker compose up --build
```

That is the whole setup. Five services start, in order:

| Service | What it is |
|---|---|
| `db-secret` | Runs once and exits. On the first start it writes random passwords into the `netcorenoc-secrets` volume, each readable by the one container that needs it: never typed, never in `.env`, in no container's environment |
| `postgres` | PostgreSQL 18, built from `deploy/postgres/Dockerfile` (the official image, patched, without `gosu`), on an internal network with **no published port** and no route out. Read-only root filesystem, its own user (uid 70), **every capability dropped**, SCRAM-SHA-256, data checksums, tuned for many small transactions within 2.0 CPUs and 1 GiB |
| `db-migrate` | Runs once as the schema's owner: creates or migrates the schema, grants the appliance's role and the backup role what they need, and exits |
| `backup` | Streams WAL as it is written and takes a base backup and a logical dump each night, verified and recorded, kept 14 days: restore to any moment ([`runbook.md`](runbook.md)) |
| `netcorenoc` | The appliance, as a role that owns nothing: read-only root filesystem, every capability dropped except `CAP_NET_BIND_SERVICE` (to bind UDP 162), no privilege escalation |

Five named volumes survive `docker compose down`: `netcorenoc-pgdata` (the database),
`netcorenoc-data` (the trap spool and `secret.key`), `netcorenoc-vault` (`secrets.key`),
`netcorenoc-secrets` (the generated passwords) and `netcorenoc-backup` (copy it off the host).
`docker compose down --volumes` deletes them all, data included.

Optional configuration lives in `.env`:

```sh
cp .env.example .env    # then edit; .env is git-ignored and is the only place secrets belong
```

**Your situation is commented in `docker-compose.yml`.** Its header lists each one with a tag;
search the file for the tag and uncomment the lines that end with it:

| Tag | Situation |
|---|---|
| `[standard]` | nothing to change: the appliance, PostgreSQL and backups on this host |
| `[managed-db]` | a managed PostgreSQL (Supabase, RDS, Cloud SQL, Azure, Neon) instead of the bundled one ([`configure.md`](configure.md#a-managed-postgresql-supabase-and-others)) |
| `[tls]` | the appliance terminates TLS itself (`NETCORENOC_TLS_*`, [`configure.md`](configure.md#environment-variables)) |
| `[high-port]` | no privileged port: devices send to 1162 |
| `[brokers]` | brokers on their own UDP ports |
| `[ollama]` | a local Ollama on the host, for the AI agents |
| `[test]` | the test suite's database (developers, CI) |

Point your equipment's SNMP trap destination (v2c or v1; v3 once its user is added under the broker →
SNMP) at the host, open `http://<host>:8080/`, and go to [`operate.md`](operate.md).

### Resource limits, and what happens when one is hit

`docker-compose.yml` sets `deploy.resources`: **2.0 CPUs** and **512 MiB** for the appliance, with
0.25 CPU and 128 MiB reserved. Config → Environment shows the limits the container actually runs with,
and how much of each it uses. The appliance is three processes — the receiver (reads the trap
socket and appends each datagram to the spool), the decoder, and the main one (classification and
the console) — with the spool on its own volume. PostgreSQL is a separate container with limits of
its own (2.0 CPUs, 1 GiB). The two limits fail in **different ways**:

| limit | what happens when it is reached | what it costs you |
|---|---|---|
| **memory** | the kernel OOM-kills a process; `restart: unless-stopped` brings it back, and PostgreSQL keeps every committed batch | almost nothing since ADR #450: every accepted trap is in the spool on disk before it is classified, and the engine resumes after the last trap it classified. At most the few milliseconds the receiver held before its next write. |
| **cpus** | the processes are throttled, not killed | classification falls behind the wire and the backlog grows **in the spool**. The Overview's trap pipeline shows the backlog, its oldest wait and every trap past the KPI. Nothing is dropped while the spool has room (`NETCORENOC_SPOOL_MAX_MB`). |

So if a storm puts classification further behind than the KPI allows, **raise `cpus`**; the spool,
not memory, absorbs the backlog. Size the `netcorenoc-data` volume for it: about 200 bytes per
waiting trap.

`make storm` sends a storm of distinct alarms through the real path — receive, spool, decode,
classify — and reports every trap's decision latency against the KPI.

To change them, edit `deploy.resources` in `docker-compose.yml`. With plain `docker run`, the
equivalents are `--cpus 1.0 --memory 512m`.

## Docker

The image holds the appliance only. Give it a PostgreSQL and the password in a file:

```sh
docker run -d --name netcorenoc \
  --read-only --cap-drop ALL --cap-add CAP_NET_BIND_SERVICE \
  --security-opt no-new-privileges --tmpfs /tmp \
  --cpus 1.0 --memory 512m \
  -p 162:162/udp -p 8080:8080 \
  -v netcorenoc-data:/home/netcorenoc \
  -e NETCORENOC_DATABASE_URL=postgresql://netcorenoc@db.example:5432/netcorenoc \
  -e NETCORENOC_DATABASE_PASSWORD_FILE=/run/secrets/db_password \
  -v /etc/netcorenoc/db_password:/run/secrets/db_password:ro \
  ghcr.io/leonardosaaads/netcorenoc:0.35.0     # or yours: docker build -t netcorenoc .
docker logs netcorenoc     # the one-time bootstrap admin password is here
```

The password file is read inside the container by its user, uid 10001: make it readable by that
uid and nobody else (`sudo chown 10001 /etc/netcorenoc/db_password && sudo chmod 0400 …`). Never
pass the password with `-e`: `docker inspect` shows the environment to anyone who can run it.

**Do not drop the data volume.** It holds the trap spool: traps accepted and not yet classified
live there, and are lost with the container's writable layer.

If you would rather not grant `CAP_NET_BIND_SERVICE`, map a high port instead and tell the appliance
about it (with Compose, `NETCORENOC_TRAP_PORT=1162` in `.env` does both):

```sh
docker run -d --cap-drop ALL -e NETCORENOC_TRAP_PORT=1162 -p 1162:1162/udp ... netcorenoc
```

Your equipment then has to be configured to send to 1162, which most vendors support.

## pip

```sh
python3.14 -m venv .venv
.venv/bin/pip install "uv==0.14.0"
# The versions CI tested, each file checked against its hash (`uv.lock`), with the executor's SSH
# client (`noc`) and the AI providers' SDK (`agents`).
.venv/bin/uv sync --locked --inexact --no-dev --no-editable --extra noc --extra agents
.venv/bin/python -m netcorenoc.main
```

Binding UDP 162 needs privileges. Unprivileged, run on a high port:

```sh
NETCORENOC_TRAP_PORT=1162 .venv/bin/python -m netcorenoc.main
```

The defaults expect a role `netcorenoc` owning a database `netcorenoc` on `localhost:5432`
(`NETCORENOC_DATABASE_URL`); the appliance creates its schema, `netcorenoc`, and applies the
migrations on the first start. The spool is written under `NETCORENOC_DATA_DIR` (default: the
working directory).

### The database, on the same host

On Debian or Ubuntu, PostgreSQL 18 from the PostgreSQL project's repository (PGDG):

```sh
sudo apt install postgresql-common
sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh
sudo apt install postgresql-18
sudo -u postgres createuser --pwprompt netcorenoc         # choose the role's password
sudo -u postgres createdb --owner netcorenoc netcorenoc
sudo install -d -m 0750 /etc/netcorenoc
sudo sh -c 'umask 077; cat > /etc/netcorenoc/db_password'  # the same password, Enter, Ctrl-D
```

The role needs no superuser: it owns its database, so it may create the schema. Run the appliance
with `NETCORENOC_DATABASE_PASSWORD_FILE` naming a file readable by the user it runs as — the unit
below hands this one over by itself. [`configure.md`](configure.md#database) has every database
variable; [`security.md`](security.md#the-database) what the role should and should not hold.

**Better: a second role for the appliance, which owns nothing** (ADR #453), so neither an injection
nor a compromised process can alter a table or rewrite the audit log. Create `netcorenoc_app` beside
the owner, keep the owner's password for `db migrate`, and give the appliance the runtime role:
[`configure.md`](configure.md#two-roles-one-owns-the-schema-the-appliances-owns-nothing). The unit
file carries the lines to uncomment.

**The secret key** is created on the first start in the data directory (`secret.key`,
`/var/lib/netcorenoc` with the unit below). Back it up once, apart from the database: it seals
personal data and secrets and keys the password hashes ([`operate.md`](operate.md#8-backups-upgrades-and-checks)).

### As a systemd service

[`deploy/netcorenoc.service`](../deploy/netcorenoc.service) is a hardened unit file — a dedicated
user, `ProtectSystem=strict`, `NoNewPrivileges`, and `AmbientCapabilities=CAP_NET_BIND_SERVICE` so
the process can bind 162 without running as root. It expects the database above (or set
`NETCORENOC_DATABASE_URL` in a drop-in for another server), and passes the password as a
**systemd credential**: `LoadCredential=` copies `/etc/netcorenoc/db_password` into a directory only
the service can read, and `NETCORENOC_DATABASE_PASSWORD_FILE` names it there (`%d`). The password
is in neither the unit nor the environment. The spool is `/var/lib/netcorenoc` (`StateDirectory=`).

**The unit's `ExecStart` is `/opt/netcorenoc/.venv/bin/python`**, so install there rather than in
the working directory the [pip](#pip) section uses — a unit pointing at a venv that does not exist
fails to start, and `systemd-analyze verify` is what says so:

```sh
sudo python3.14 -m venv /opt/netcorenoc/.venv
sudo /opt/netcorenoc/.venv/bin/pip install "uv==0.14.0"
sudo UV_PROJECT_ENVIRONMENT=/opt/netcorenoc/.venv /opt/netcorenoc/.venv/bin/uv sync \
  --locked --inexact --no-dev --no-editable --extra noc --extra agents
sudo cp deploy/netcorenoc.service /etc/systemd/system/
systemd-analyze verify /etc/systemd/system/netcorenoc.service   # silence means it will start
sudo systemctl daemon-reload && sudo systemctl enable --now netcorenoc
journalctl -u netcorenoc | grep -i bootstrap     # the one-time admin password
```

Environment variables go in a drop-in (`systemctl edit netcorenoc`), not in the unit file, so an
upgrade does not overwrite them.

## Trying it without any hardware

See [`simulate.md`](simulate.md) (Linux and Windows): the bundled scenarios are sent as **real SNMP
PDUs over UDP**, not loaded into the database, so the correlation you see afterwards is the
appliance's own work.

## Upgrading

Take a backup, then install the new version and start it again. Schema migrations are
**forward-only, idempotent, and applied at startup** — `python -m netcorenoc db migrate`
(`make migrate`) applies them beforehand if you prefer, and is a no-op otherwise. There is no
downgrade path, so the backup is the rollback.

**With Kubernetes**, take an on-demand `Backup` of the database cluster
([`runbook.md`](runbook.md#kubernetes-the-backup-archive)), then:

```sh
helm upgrade netcorenoc oci://ghcr.io/leonardosaaads/charts/netcorenoc --version <new> \
  -n noc -f your-values.yaml --wait --timeout 20m
```

The migration Job runs first, as the schema's owner; then the standby is replaced, and the leader
hands over to it before it is replaced in turn. Measured in the lab under 5 traps a second through
a broker proxy, three times: nothing lost (ADR #543).

With Compose
([`operate.md`](operate.md#8-backups-upgrades-and-checks) explains the command):

```sh
docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_password)" \
  exec pg_dump --format=custom --schema=netcorenoc -U netcorenoc netcorenoc' > before-upgrade.dump
```

then run [the installer](#the-installer-one-command-adr-547) again: it keeps your settings, pulls the
new release's images and removes the old ones. From a clone: `git pull && docker compose up -d --build`.

Elsewhere, `python -m netcorenoc backup <file>` does the same with the PostgreSQL client tools
(`pg_dump`, `pg_restore`) on the host. `pg_dump` reads one consistent snapshot while the appliance
runs; a copy of PostgreSQL's data directory taken while the server runs is not a backup.

**A new major version of PostgreSQL** (the Compose file moved from 17 to 18 in #532) cannot read
the old one's data directory: dump on the old, restore on the new.
[`MIGRATION.md`](../MIGRATION.md#v0310--postgresql-18-and-python-314-532) has the commands. If
the step is skipped, PostgreSQL refuses to start and says why; it never starts empty over your data.

**Upgrading from v0.30.0 or earlier**, which kept everything in a SQLite file: the importer was
removed in December 2026; run it from the commit that still has it ([`record.md`](record.md)).

[`MIGRATION.md`](../MIGRATION.md) records what each version changed and the two or three upgrades
that need you to know something.

## Verifying a release

Every image, the chart and every file of a release is signed by the workflow that built it (ADR
#569), with a certificate that names this repository, that workflow and the commit. With the
[GitHub CLI](https://cli.github.com/), signed in to any account:

```sh
gh attestation verify oci://ghcr.io/leonardosaaads/netcorenoc:0.35.0 --repo leonardoSaaads/NetCoreNOC
gh attestation verify oci://ghcr.io/leonardosaaads/netcorenoc-postgres:0.35.0 --repo leonardoSaaads/NetCoreNOC
gh attestation verify oci://ghcr.io/leonardosaaads/charts/netcorenoc:0.35.0 --repo leonardoSaaads/NetCoreNOC
gh attestation verify netcorenoc-0.35.0-src.tar.gz --repo leonardoSaaads/NetCoreNOC   # any file of it
```

It prints the workflow and the commit; anything built or changed elsewhere fails. Add
`--signer-workflow leonardoSaaads/NetCoreNOC/.github/workflows/release.yml` in a pipeline of yours.
Where `gh` is signed in, `install.sh` checks its download so by itself. The images' and the chart's
signatures are in `ghcr.io` too: `--bundle-from-oci` reads them there. A network that blocks the
check: [`troubleshoot.md`](troubleshoot.md#the-downloads-signature-is-not-confirmed).

**What is inside** (SBOM, SPDX 2.3): `netcorenoc-0.35.0-amd64.spdx.json` and its like for arm64 and
for PostgreSQL's image are files of the release, for your scanner; the same is in the registry, with
BuildKit's own provenance: `docker buildx imagetools inspect ghcr.io/leonardosaaads/netcorenoc:0.35.0
--format '{{json .SBOM}}'`. Which releases get security fixes: [`SECURITY.md`](../SECURITY.md).

## Verifying what you installed

```sh
python -m netcorenoc db status        # the server, the schema's version and its size
python -m netcorenoc audit verify     # walks the audit chain, reports the first broken link
make checksums                        # the vendored asset bytes against their pinned SHA-256
```
