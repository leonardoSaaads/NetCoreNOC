# Troubleshooting

Symptom first, then what to check. Commands assume Docker Compose. Elsewhere, replace the
`docker compose exec netcorenoc` prefix and point the command at the database — with the bundled
systemd unit, whose database URL is the default:
`sudo NETCORENOC_DATABASE_PASSWORD_FILE=/etc/netcorenoc/db_password /opt/netcorenoc/.venv/bin/python -m netcorenoc …`.

## Installing

The installer ([`deploy/install`](../deploy/install/README.md)) keeps what it did when it stops:
fix the cause and run it again. It says where it stopped — the step's file and line, the command
and its exit status — and, for a chart that did not come up, the pods, the database, this attempt's
warnings and the migrations' last lines. Since ADR #554 it also prints the **probable cause** and
what to do, read from the failed step's output, and the log's path
(`/var/log/netcorenoc/install-*.log`); when no cause matches, run it again with `--debug`. On an
installed host, `sudo netcorenoc doctor` runs the host's checks and reads the containers' or the
pods' reports the same way ([first-steps.md](first-steps.md#when-something-is-wrong)).

### A release's images cannot be pulled from ghcr.io

A release's images come from `ghcr.io`, whose layers are on `pkg-containers.githubusercontent.com`:
the host, and with Kubernetes every node, must reach both over HTTPS. Behind a proxy, Docker needs it
too: `Environment=HTTPS_PROXY=…` in a drop-in of `docker.service` (`systemctl edit docker`), then
`systemctl restart docker`. A cluster that reaches only your own registry: copy the images there
([`install.md`](install.md#kubernetes)). Or build them on the server: `--build`.

### The download's signature is not confirmed

Where the GitHub CLI is signed in, `install.sh` has it check who built the release, and stops when the
answer is not yes. `gh`'s message, just above the error, says which case it is:

- **`HTTP 404`, or `verifying with issuer`**: the file was not built by this repository's release
  workflow. Do not use it; report it as [`SECURITY.md`](../SECURITY.md) says.
- **A host name with `Forbidden`, a timeout, or `no valid Sigstore verifiers`**: this host's network
  does not let it check. It must reach `api.github.com`, `tuf-repo.github.com`,
  `tuf-repo-cdn.sigstore.dev` and `*.blob.core.windows.net` over HTTPS. Where it cannot, check the
  release on a computer that can ([`install.md`](install.md#verifying-a-release)), then install with
  `gh` signed out: the archive is still checked against its `SHA256SUMS`.

### Behind a proxy, the image's build cannot download

The build runs in its own container, which does not see the host's `HTTPS_PROXY`. Give the proxy
to Docker's client, which passes it to builds, in `~/.docker/config.json` (root's, as the installer
runs as root):

```json
{"proxies": {"default": {"httpProxy": "http://proxy:3128", "httpsProxy": "http://proxy:3128", "noProxy": "localhost,127.0.0.1"}}}
```

The build reaches `deb.debian.org` (over plain HTTP, through the proxy), `pypi.org`,
`files.pythonhosted.org`, `dl-cdn.alpinelinux.org` and Docker Hub (or the mirror in
`/etc/docker/daemon.json`'s `registry-mirrors`). A proxy that inspects TLS breaks the build's
downloads unless its CA is in the images: build them where that proxy is not in the way, push them
to a registry, and run the installer with `--no-build` (Compose) or `--image` (k3s, Kubernetes).

### "429 Too Many Requests" from registry-1.docker.io

Docker Hub limits anonymous pulls by address. `docker login` (a free account has a higher limit),
wait, or give Docker a mirror: `{"registry-mirrors": ["https://mirror.gcr.io"]}` in
`/etc/docker/daemon.json`, then `sudo systemctl restart docker`, and run the installer again.

### "[SSL] PEM lib" in the appliance's log

Its certificate or key cannot be used. On the LAN, run the installer again: it makes a new one when
the one in `tls/` is not a certificate, is not its key's, or expires within 30 days, and recreates
the appliance's container (browsers must then trust the new one: `sudo netcorenoc ca`). With your
own files, the installer refuses them before anything until they are a PEM certificate and its key.

### "admission webhook vcluster.cnpg.io denied … the number of synchronous replicas must be less than the total number of instances"

An installer before ADR #553 asked a one-instance database (k3s) to wait for a synchronous replica
it does not have. Fetch the installer again and rerun it: the chart writes no synchronous replica
with one instance. On Kubernetes, keep `database.cnpg.synchronous.number` below
`database.cnpg.instances`; the chart refuses otherwise.

### "UPGRADE FAILED: pre-upgrade hooks failed: resource Job/…/netcorenoc-migrate-N not ready"

A rerun after a first install that failed: the release exists, so Helm upgrades, and the
migrations run before the database the first install never made. The installer now settles such
a release first (removes it if it never ran and has no database; the namespace and its Secrets
stay). By hand: `helm -n netcorenoc uninstall netcorenoc`, then run the installer again.

### `netcorenoc-0` stays Pending: "Insufficient cpu" or "Insufficient memory"

The node allocates less than the pods ask for. On k3s the installer sizes them below 4 CPUs or
7.5 GiB, and needs 2 CPUs and 4 GB; elsewhere set `resources` and
`database.cnpg.resources` (and `gateway.envoy.proxyResources`) in your values.
`kubectl describe node` shows what is allocatable and what is already requested.

### The appliance stops at "key 1 is not a base64 secret key"

The Secret `netcorenoc-keys` holds a key that is not 32 bytes in base64. An installer before ADR
#553 wrote such keys; a rerun of the current one replaces them (the appliance never started on
them, so nothing was sealed with them) and restarts the pod. A Secret you made yourself:
`head -c 32 /dev/urandom | base64` for each of `secret.key` and `secrets.key`.

### "error: no matching resources found" right after k3s starts

`kubectl wait … node --all` ran before the node registered. The installer now waits up to three
minutes for a node to appear first; if none does, `journalctl -u k3s` says why.

## Signing in

### I missed the first-run password

```sh
docker compose logs netcorenoc | grep -A4 "bootstrap admin"
```

It is printed as a block; the line you need reads `password: …`. If the logs were rotated away, use
the reset below.

### I forgot my password

If an admin has set up email (**Settings → Email**) and your account has a recovery address, use
**Forgot your password?** on the sign-in screen: the link works once, for 30 minutes, and signs the
account out everywhere when used. Otherwise another admin resets it on **People & access**. If you
are the only admin:

```sh
docker compose exec netcorenoc python -m netcorenoc admin reset-password <username>
```

It prints a one-time password, signs that account out everywhere, and writes an audit row.

An admin gives their **own** recovery email at the first sign-in (ADR #551) — not the address
Settings → Email sends from: that one only sends, and a reset link goes to the person. An admin
without one sees it in the bell; add it under Your account.

### The recovery email does not arrive

The sign-in screen answers the same sentence whether or not an account matched, so check here
instead: the account needs a recovery address (People & access, or Your account), the request is
an audit row (`password.reset.request`, `denied` when nothing matched), and one link per account is
sent every two minutes. **Settings → Email → Send test** shows exactly what the mail server said;
Gmail, Microsoft 365, Yahoo and iCloud refuse the account password and need an app password. A
failed send is a warning line in the log naming the account, never the link.

### No admin account is left

Restart the appliance and read the log: whenever no **enabled** admin exists, the start prints a new
bootstrap password, as on first run. It uses the name `admin`, or `recovery-admin` if `admin`
exists but is not an admin. A disabled admin does not count — check `role` and `disabled`. The
appliance refuses to demote, disable or delete the last enabled admin, so this is rare.

### `POST /api/login` returns 200 and sets no cookie

That is the first of two steps (ADR #482): the answer carries a `challenge`, and
`POST /api/login/code` with the authenticator's code sets the cookie. If the answer says
`must_change_password`, the new password has to be in the **same** first request
(`new_password`), with the admin's own `email` when the account has none (ADR #551).
[`operate.md`](operate.md#1-first-sign-in) shows both requests.

### The authenticator code is refused

- **The phone's clock is off.** Codes change every 30 seconds and one step either side is
  accepted; a phone more than a minute off is refused. Turn on automatic time on the phone.
- **The code was already used.** A code works once — to sign in or to confirm a vault action — so
  wait for the next one the app shows.
- **Five wrong codes** end the sign-in ("This sign-in has expired"): enter the password again.
  More wrong codes lock the second step for a while, even with a right password.
- **The phone is gone**: use a recovery code, or ask an admin to reset your two-factor
  (People & access → the person → Reset two-factor). The only admin:
  `python -m netcorenoc admin reset-two-factor <username>`.

### Sign-in works with `curl` but not in the browser, behind a proxy

The console checks `Origin` against `Host`. A reverse proxy that rewrites `Host` or drops `Origin`
makes a correct password look rejected. Make the proxy preserve both.

### Single sign-on refuses someone

The reason is in **Audit log** (`login.fail`, its details) and in the appliance's log
(`single sign-on refused`). [`sso.md`](sso.md) has the steps each one goes back to.

| The log says | What to do |
|---|---|
| `no group gives a role: the sign-in carries no 'groups' claim` | The provider sends no groups: add its groups claim or mapper, or correct the claim's name under Details |
| `no group gives a role: the sign-in carries N, and none is in the rules` | Add one of their groups under *What each group gives*. Entra ID sends object IDs, not names |
| `… whose members the provider provisions here, and this person is not among them` | The group is provisioned over SCIM: assign the person there |
| `the sign-in does not say a second factor was used` | They used none, or the provider does not say. In Keycloak check the AMR mapper and the reference's **Max Age**: with none, the first sign-in passes and the next ones do not |
| `… is an account with a password here` | Move it: People & access → the person → Security |
| `the provider calls itself …: write the issuer exactly so` | Copy that text into Issuer, final `/` included |
| `…'s certificate is not trusted here` | Paste your certificate authority under Details |
| `the provider refused the code: unauthorized_client` or `invalid_client` | The client secret is wrong or expired |

**Nobody can sign in, the provider is down**: *Emergency access*, or *Sign in with a password*, on the
sign-in screen, as the super admin.

### A password is refused

Where passwords are for emergencies only, one that is right is refused with that sentence: sign in through
your organization.

The only rule is length: 12 to 128 characters.

## Traps

### `devices` and `classes` stay at zero

```sh
curl -b cookies http://localhost:8080/api/stats | python3 -m json.tool
```

* **`receiver.received` is 0** — nothing reaches the appliance. Check the device's trap destination
  and port, and that firewalls pass **UDP**. The start-up log line `listening for traps on …`
  shows the port in use. In Docker the port must be published as `/udp`; with Compose, set
  `NETCORENOC_TRAP_PORT` in `.env` and both the mapping and the process follow it.
* **`received` climbs but `devices` does not** — the traps are refused: check `denied` (allowlist)
  and `quarantined` (not a valid trap).

### Every device shows the same address

Something between the devices and the appliance rewrites the source address. **Settings → System →
Availability → Trap sources** says so when the addresses are the platform's own — the container's
gateway, the pods' network — and names the fix (ADR #546):

* **Docker on the same machine.** Traps sent from the host itself (for example `make replay`) go
  through Docker's port proxy and arrive from the bridge gateway. Replay without Docker, or from
  another machine.
* **Docker Desktop (macOS, Windows)** rewrites every source. Run the appliance on a Linux host.
* **k3s's ServiceLB, k3d's load balancer** (an nginx), and any load balancer without
  `externalTrafficPolicy: Local` rewrite a trap's source to a pod's or a node's address. On k3s
  send the traps through a **broker proxy**, which records each device's address before any NAT;
  on a cluster, see [Every trap carries a node's address](#every-trap-carries-a-nodes-address).
* **A NAT or trap relay** in the path. Send traps directly, or relay without rewriting the source.
  A relay that sends from its own address but names the device in `snmpTrapAddress.0` (net-snmp's
  `snmptrapd` forwarding, most trap concentrators) is read correctly once its address is listed
  under **Trap forwarders**, on the Default broker's **SNMP** screen (it holds for every broker).
  List only relays you run: the device is then whatever the trap says it is.

### `denied` keeps climbing

The sender is outside `NETCORENOC_ALLOWLIST` (comma-separated CIDRs). The source is the datagram's
real source address, which behind NAT is not the device's.

### `quarantined` keeps climbing

Open **Quarantine**: each entry says why it was refused, and **Settings → SNMP** counts the
refusals by reason since the start. Common causes:

| Reason | What to check |
|---|---|
| `v3-unknown-user` | the SNMPv3 user is not configured on Settings → SNMP, or its name differs |
| `v3-authentication-failed` | the authentication passphrase or protocol differs from the device's |
| `v3-decryption-failed` | the privacy passphrase or protocol differs (AES-256 vs Cisco's AES-256-C) |
| `v3-not-in-time-window` | a replay, or a device whose engine boots counter resets on reboot — fix it, or switch replay protection off |
| `community-not-accepted` | Settings → SNMP accepts only listed communities, and this is not one |
| `snmp-v1-not-accepted` / `v2c` / `v3` | that version is switched off on Settings → SNMP |

Truncated packets and oversized values are the other usual causes. Reading this list is audited.

### The process will not start and names a variable

Every unreadable setting stops the start with one sentence naming it, for example:

```
NETCORENOC_TRAP_PORT='' is not a whole number of a UDP port. Unset it to use the default (162), …
NETCORENOC_TLS_CERT is set and NETCORENOC_TLS_KEY is not. Built-in TLS needs both; …
```

A blank line in `.env` is the usual cause. The database's own refusals are under [The database](#the-database).

### Permission denied binding UDP 162

Port 162 needs `CAP_NET_BIND_SERVICE` (the Compose file and the systemd unit grant it). Or set
`NETCORENOC_TRAP_PORT=1162` and point the equipment at 1162.

## Situations

### The same alarm opened a new situation

Expected when the alarm comes back after **more than an hour of silence** with no clear, or after
an operator **closed** its situation. The old situation's history says *"its alarm went quiet
without a clear and was raised again"*. To keep repeats in one situation regardless of silence,
set `NETCORENOC_REARM_S=0`. The rules: [`operate.md`](operate.md#4-how-alarms-repeat-clear-and-come-back).

### An alarm stays active after its clear arrived

The clear is matched to its raise by a value that says which: the X.733 *cleared* severity, a
standard pair (`linkDown`/`linkUp`), or a state varbind that changes. A state named in words —
`ACTIVE` then `RESOLVED`, `raised`/`cleared`, `problem`/`ok` — is understood on the first cycle
(ADR #546); any other pair is learned once the device has alternated it. The clear must also name
the same instance as the raise (the same `ifIndex`, the same event ID).

### A situation never resolves

One of its alarms is still active: its device never sent a clear (common for dying-gasp and some
vendor alarms). Clear that alarm by hand on the card, or close the situation. Reboot and
authentication-failure traps end by themselves after 5 minutes.

### A cleared port's situation stays on the board

The port bounced at least twice within the hour, so its situation is kept until the port has been
quiet for an hour — the next bounce would join it instead of opening another situation.

### Alarms that belong together are not grouped

Check which model decides (**Settings → Correlation**, or the start-up log line `grouping decided
by …`) and read *Why these were grouped* on the card. If grouping is consistently wrong for your
network, **Move**, **Merge** and **Split** teach it, and an admin can pin another model. Without a
model (the built-in formula), two alarms on different devices group only once the appliance has
learned they co-occur: [`correlation.md`](correlation.md#cold-start-honestly).

### Everything joined one huge situation

Usually a real storm — during a mass outage everything does co-occur. **Split** it; that is the
signal that teaches the appliance.

## Load and storage

### `queue_depth` grows and does not come back down

Classification is behind the trap rate; the backlog waits **in the spool on disk** and nothing is
lost while it has room (`NETCORENOC_SPOOL_MAX_MB`). The Overview's **Trap pipeline** shows the
oldest wait and how many traps passed the KPI. Give the container more CPU; `make storm` measures
what a host sustains. With a database across a network it is the distance rather than the CPU: a new
alarm takes about nine round trips ([figures](configure.md#a-managed-postgresql-supabase-and-others)).
If the spool fills or the disk refuses writes, new traps are counted as
dropped, a warning names the cause and `/readyz` turns not-ready.

### "trap record(s) could not be classified and were set aside"

A trap crashed the engine, or a spool record was not a valid event: it is kept in
`<spool>/dead-letter.jsonl` (exact bytes, base64) with the reason, and every other trap was
classified. The log names each one. Once the cause is fixed, the record can be appended to a spool
again.

### `ingest_gaps` is not empty

The appliance knows it missed traffic, and when. Investigate the network path and the load.

### "batch(es) failed to persist due to a storage error"

The database could not be written: the server is down, restarting or failing over, the connection
dropped, or the server's disk or connection slots are full. The appliance keeps running,
reconnects, retries the same batch with backoff, and resumes by itself. No trap is dropped: they
wait in the spool (ADR #450). Check the server — `db status`, and its own log
(`docker compose logs postgres`).

## Kubernetes

The chart's shape and its drills: [install](install.md#kubernetes),
[runbook](runbook.md#8-kubernetes), [the lab](../deploy/helm/lab/README.md).

### The console answers 503, or no trap arrives, and both pods are Running

The Services send to the pod labelled `netcorenoc-role=leader`; a standby answers 503 on purpose.
`kubectl -n noc get pods -L netcorenoc-role` should show one leader. None labelled, and the leader's
log says *could not label this pod the leader yet*: its token may not patch the pods (the chart's
Role and RoleBinding) or cannot reach the API server — with `networkPolicy.egress.restrict`, ports
443 and 6443 must stay open.

### The leader restarts every minute or so

Its log says *the database has not been reached for … s (NETCORENOC_WATCHDOG_S=…): stepping down*.
The leader could not write for `appliance.watchdogSeconds` and stopped, so that a pod cut off from
the database does not go on receiving traps nobody classifies. Look at the database
(`kubectl -n noc get cluster`) and at what lies between: a NetworkPolicy that leaves out port 5432,
a DNS name that no longer resolves. *another NetCoreNOC took the schema's instance lock* means the
standby took over while this pod was frozen; it comes back as the standby, which is right.

### Settings → Availability says the archive is failing, or *Expected empty archive*

Alert `NetCoreNOCWALArchiveFailing`, or the cluster's `ContinuousArchiving` condition is `False`:
[runbook, the backup archive](runbook.md#kubernetes-the-backup-archive). *Expected empty archive*:
the folder already holds another cluster's WAL; give `database.cnpg.backup.serverName` a new name.
If only the instances on one node fail to reach the object store, look at that node's network
before the store's keys.

### "… cannot get the image from the other servers (k3s's mirror there has lost its peers)"

A k3s server whose k3s started while the server it bootstraps from was down keeps a registry mirror
with no peers (TCP 5001 closed; `journalctl -u k3s` repeats *image state tracker exited: provider
manager closed*). `netcorenoc-mirror-check` restarts k3s there within ten minutes, and the installer
waits that long; if it still fails, run `sudo systemctl restart k3s` on the server it names (its
pods keep running), then the same command again. `journalctl -u netcorenoc-mirror-check` says when
the check restarted k3s.

### A site search ends *failed*: "the search's Job failed (DeadlineExceeded)" or "(BackoffLimitExceeded)"

On Kubernetes each search runs as a Job, `<release>-search-<run>` (ADR #558): `kubectl -n noc get
jobs,pods -l app.kubernetes.io/component=search` and `kubectl -n noc logs job/<name>`. A deadline
is the budget plus 15 minutes; a pod that could not start (`ErrImagePull`, `Pending` for lack of CPU
or memory: `search.job.resources`) or was lost with its node fails the run with Kubernetes' reason,
and starting the search again makes a new Job. *Kubernetes stopped the search's pod* is a drain or a
deleted Job. A Job the appliance asks for and the cluster refuses names the admission policy
(`<release>-search.<namespace>`): the template and the policy come from the same chart, so an
upgrade of one without the other is the usual cause.

### Every trap carries a node's address

The load balancer replaced the device's address with a node's or a pod's: the trap Service needs
`externalTrafficPolicy: Local` (the chart sets it) and a load balancer that keeps it (MetalLB in L2
or BGP mode does; check your cloud's for UDP). k3s's built-in ServiceLB (klipper-lb) does not: its
pods forward the datagram from their own address (`10.42.x.x`). The allowlist and each element's
identity are the source address, so this has to be right before anything else; Settings →
Availability → *Trap sources* warns while it is wrong.

### nginx logs "connect() failed (111: Connection refused) while connecting to upstream"

No NetCoreNOC component runs nginx (the console is served through Gateway API by Envoy Gateway).
On **k3d** the line comes from k3d's own load balancer, the `k3d-<cluster>-serverlb` container,
forwarding a port — usually 80 — that no node serves. The chart's Gateway answers port 80 with a
redirect to HTTPS (`gateway.<way>.httpRedirect`, on by default for the internal way in); with it off,
map only 443. A cloud or MetalLB load balancer does the same with no log line: the port is closed.

### A NetworkPolicy blocks nothing

Nothing enforces it: some network plugins ignore NetworkPolicy (flannel), and kind's kindnet cannot
on a kernel without `CONFIG_NFT_QUEUE` (it logs `netlink receive: no such file or directory` every
second). Test a policy by what it must refuse — from a database pod, the appliance's console port
must time out. Pods started before an enforcing plugin was installed are covered only once
re-created.

### No trap arrives while the leader runs on the control plane

kubeadm labels its control plane `node.kubernetes.io/exclude-from-external-load-balancers`, and
MetalLB (and the clouds' load balancers) honour it. The trap Service keeps the devices' addresses
(`externalTrafficPolicy: Local`), so only the leader's own node may announce it: with the leader on
that node, nobody does. Where the control plane takes workloads (two nodes), remove the label —
`kubectl label nodes <node> node.kubernetes.io/exclude-from-external-load-balancers-` — as kubeadm
and Talos document beside removing its taint; the installer names such a node
([install, two nodes](install.md#two-nodes)).

### Pods on one node stay ContainerCreating: *failed to find plugin "calico" in path [/usr/lib/cni]*

That node's containerd looks for the network add-on's plugins where its distribution keeps them —
Debian's package says `/usr/lib/cni` — while Calico, Cilium and Flannel install theirs in
`/opt/cni/bin`. In `/etc/containerd/config.toml` set `bin_dir = "/opt/cni/bin"` (the CRI plugin's
`cni` section), then `sudo systemctl restart containerd`. The operators the installer waits for
stay unready meanwhile, and their pods' events name the plugin.

### *failed calling webhook "webhook.cert-manager.io" … connect: connection refused*

The API server could not reach an operator's webhook: just started (run the installer again in a
minute), or the pod network does not cross the nodes — the API server runs on the control plane,
the webhook's pod may be on another node. `kubectl -n kube-system get pods -o wide` shows the
network add-on's pods; Calico's log names the cause (IP-in-IP needs the `ipip` kernel module where
nodes share no layer 2; VXLAN or direct routing otherwise).

## The database

### The appliance will not start: "NETCORENOC_DATABASE_URL=… could not be opened"

The message carries the driver's reason after the URL, with the password shown as `***`:

| The reason says | What to check |
|---|---|
| `Connect call failed`, `Connection refused`, a name that does not resolve | The server is not running, or the host or port is wrong. With Compose the appliance waits for PostgreSQL's health check and reaches it as `postgres` on the internal network; from the host the database is deliberately unreachable |
| `password authentication failed` | The password file and the role disagree. With Compose: the `netcorenoc-secrets` volume was recreated while `netcorenoc-pgdata` kept the old password — PostgreSQL applies its password file only when it creates the database. Restore that volume; without a copy, the role's password has to be reset inside the database container to the new file's content |
| `database "…" does not exist`, `role "…" does not exist` | Create them ([`install.md`](install.md#the-database-on-the-same-host)), or fix the URL |
| `permission denied for database` | The schema is missing and the role may not create one. Make the role the database's owner, grant it `CREATE` on the database, or create the schema for it (`CREATE SCHEMA netcorenoc AUTHORIZATION <role>`) |
| `SSL`, `certificate` | `sslmode` in the URL: `require` to encrypt, `verify-full` with `sslrootcert` to verify the server ([`configure.md`](configure.md#database)) |

`PostgreSQL 16 is too old: NetCoreNOC needs 17 or newer (18 is tested)` means what it says: upgrade the server.

### "the DNS does not answer for …: using the address it last gave"

The appliance goes on with the database's last known address (ADR #577) and says when the DNS is back.
Look at the DNS meanwhile: a pod that starts now knows no address. On k3s it is usually the one CoreDNS,
gone with its node: `kubectl -n kube-system get pods -l k8s-app=kube-dns -o wide`, and
[two of them](install.md#two-nodes).

### "another NetCoreNOC is already using schema … of this database"

**One appliance per schema**: the first holds an instance lock (a session advisory lock) on it for
as long as it runs, and a second one stops at start rather than write the same history twice. To
run two appliances on one database, give each its own `NETCORENOC_DB_SCHEMA`.

If no other appliance is running, the server is still holding the session of one that vanished
without closing it — a host that lost power, a cut network — and lets the lock go when it notices.
To end that session at once, as a role allowed to:

```sql
SELECT pid, client_addr, backend_start FROM pg_stat_activity WHERE application_name = 'netcorenoc';
SELECT pg_terminate_backend(<pid>);
```

The maintenance CLI never takes the lock, so it runs beside the appliance.

### "pending migrations … run python -m netcorenoc db migrate"

The appliance's role does not own its schema (ADR #453) and so may not migrate it. With Compose,
`db-migrate` runs first and does it — check its log (`docker compose logs db-migrate`). Elsewhere,
run `db migrate` with the owner's URL and `NETCORENOC_DB_RUNTIME_ROLE` set to the appliance's role,
or give the appliance `NETCORENOC_DATABASE_OWNER_URL`
([`configure.md`](configure.md#two-roles-one-owns-the-schema-the-appliances-owns-nothing)).

### The secrets key (the credential vault)

**"a credential sealed with another secrets key"** on a reveal or a change — the appliance was given
another `secrets.key` than the one the vault was written with (a new `netcorenoc-vault` volume, a
restore onto a new host, a changed `NETCORENOC_SECRETS_KEY_FILE`). Restore the original file (your
backup, `operate.md` §8) and restart. Nothing else is affected: the broker never reads the vault.

**"a sealed credential failed authentication"** — the row no longer matches what it was sealed for:
its host, port, kind, protocol version or access level was changed in the database rather than
through the console. That is the seal doing its job; restore the row from a backup, or store the
credential again.

**The secrets key is lost for good.** The stored credentials cannot be recovered. As the schema owner,
`DELETE FROM netcorenoc.noc_secret` (their checks and leases go with them), start with a new key, and
store the credentials again; the audit history of the old ones stays.

### The secret key

**"this database was sealed with secret key … and the key file holds key …"** — the appliance was
given another key file than the one that sealed the database: a new data volume, a restore onto a
new host, a changed `NETCORENOC_SECRET_KEY_FILE`. Restore the original `secret.key` (your backup,
`operate.md` §8) and start again. Nothing was changed by the refused start.

**"… may be read by other users; chmod 600"** — the key file's mode lets anyone on the host read
it. `chmod 600` it (or `440` for a secret mounted with a group).

**During a rotation** (ADR #544, `runbook.md` §7). *"the appliance has not started with these key
files yet"* from `admin rekey`: some appliance process still runs with the old file — restart them
all, then run it again. *"STILL under a previous key"* after a run: a value under a key the file no
longer holds, or one that changed while the command ran; run it again, and if the count stays,
the previous key that sealed it was removed too early — put its line back. *A person cannot sign
in after the old line was removed*: their password was made with it and they had not signed in
since; issue `admin reset-password`. *A recovery code is refused*: it was made under the removed
key; the person signs in with the authenticator and makes a new set, or an admin uses
`admin reset-two-factor`. *"holds N keys; at most 4"*: remove retired lines.

**The key is lost for good.** Personal data and secrets in the database cannot be recovered, and no
password signs in. Recover the appliance, not the values: stop it; move `meta` rows `vault.kid` and
`audit.sealed_from` aside as the schema owner (`DELETE FROM netcorenoc.meta WHERE key IN
('vault.kid', 'vault.rotation', 'audit.sealed_from', 'config.email', 'config.snmp',
'community_hmac_key')`); clear the
sealed columns (`UPDATE netcorenoc.app_user SET email=NULL, email_index=NULL, display_name=NULL`;
`DELETE FROM netcorenoc.user_avatar`); start it with a new key; then set each password with
`python -m netcorenoc admin reset-password <user>`, and re-enter Settings → Email and SNMP. The
seals the lost key wrote cannot be checked any more: `audit verify` stops at the first of them —
keep that report with the incident's record; the hash chain itself is unchanged.

### The CLI says "no NetCoreNOC database at … has no NetCoreNOC tables"

The CLI **refuses a schema that is not there** instead of creating it, so a command pointed at the
wrong database fails instead of answering about an empty one. Usually the variables are not the
appliance's: run it where they are set (`docker compose exec netcorenoc python -m netcorenoc …`),
or set `NETCORENOC_DATABASE_URL`, `NETCORENOC_DATABASE_PASSWORD_FILE` and `NETCORENOC_DB_SCHEMA` as
the appliance has them. On a new installation, start the appliance once or run
`python -m netcorenoc db migrate`.

### A warning: "Migration … changed after it was applied to this database"

Each applied migration is recorded with its SHA-256 in `schema_migrations`. This warning — in the
console, not a stop, so traps keep flowing — means the file installed now differs from the one
applied: a modified installation or a pre-release build. Reinstall the release. Its sibling, *"The
database is at schema N, newer than this release's M"*, means a newer release migrated this
database: run that release, or restore the backup taken before it.

### PostgreSQL logs "page verification failed, calculated checksum … but expected …"

The bundled server keeps **data checksums**, so a page the disk corrupted is refused when it is read
(`invalid page in block …`) rather than returned as data, and the statement that read it fails.
Stop both containers, check the disk under the `netcorenoc-pgdata` volume, and restore the last
dump ([`operate.md`](operate.md#8-backups-upgrades-and-checks)) onto healthy storage.

## The console

### `make dom` says "skipped"

Node 22 or newer is not on `PATH`. The console tests skip rather than fail; install Node.

## The NOC's agents

### A case waits in the queue and no agent takes it

The NOC's **Overview** lists what is missing, each item a link: a model under **Agents → AI
providers**, a hired agent under **Agents**. A case opens only when someone presses **Start working
this** on an open situation (ADR #480): a confirmed situation alone has no case. An agent that reached its monthly budget is paused,
with the reason, until a person resumes it (ADR #472). Each agent's **Runs** tab shows every step
it took and the error that ended a run.

### An agent on a local Ollama answers but never acts

Before ADR #487 an Ollama turn went through its OpenAI-compatible endpoint, which cannot set the
context window: Ollama cut the start of the prompt — the agent's instructions and tools — and the
model only chatted. Now the turn uses Ollama's own API with a window of 16k tokens; raise it to 32k
in the agent's settings (*Context window*) for long cases. Then, in **Agents → AI providers →
Ollama**, press **Try** beside the model: "Answered without the tool" means that model cannot work
a case — pull one that calls tools (`ollama pull qwen3:8b`).

### An agent on a local Ollama never answers

**Connect Ollama** looks for it by itself (ADR #487) at `127.0.0.1`, `host.docker.internal`, a
compose service named `ollama`, `172.17.0.1` and the container's gateway, port 11434, lists what
answered and, when nothing did, **says why** (ADR #550):

* **The host dropped the connection** (a timeout): Ollama may well run, but the host's firewall lets
  only some networks reach 11434. An app started with `docker run` (AnythingLLM, Open WebUI) comes
  in through `docker0`; NetCoreNOC's Compose network comes in through its own bridge,
  **`netcorenoc0`** — so a rule for `docker0` alone lets the one through and not the other. Let the
  bridge in:
  * NixOS: `networking.firewall.interfaces.netcorenoc0.allowedTCPPorts = [ 11434 ];`
  * ufw (Ubuntu, Debian): `sudo ufw allow in on netcorenoc0 to any port 11434 proto tcp`
  * firewalld (Fedora, RHEL): `sudo firewall-cmd --permanent --zone=docker --add-interface=netcorenoc0`
    and `sudo firewall-cmd --reload`
* **The host refused it**: nothing listens where a container reaches. Ollama listens on `127.0.0.1`
  by default: `sudo systemctl edit ollama`, add `[Service]` and `Environment="OLLAMA_HOST=0.0.0.0"`,
  then `sudo systemctl restart ollama`; on NixOS, `services.ollama.host = "0.0.0.0";`. Ollama has
  no password: keep 11434 closed to the rest of the network.

On Kubernetes (k3s included) a pod has no `host.docker.internal`: set the chart's `ollama.address`
to the machine Ollama runs on (the k3s installer does when it finds one) and the Service `ollama`
leads there. To test from the Compose container:

```sh
docker compose exec netcorenoc python -c \
  "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags').read()[:200])"
```

An Ollama that answers but whose agent never acts is the section above: the model must call tools.

### An agent says it has no access, and the case is *Pending connectivity*

No credential the agents may lease covers that device. In the customer's **Access** (Customers → the
customer), store one for the device's address and choose **Let agents use it**; the case goes back
to its agent at once. The agent never sees the password: it leases a short-lived token and the
appliance runs the read-only command. A credential stored before it belonged to a customer is under
**Vault access → Not assigned**.

### The customer update is not emailed, or the customer's reply never reaches the case

The customer's **Communications** tab says why, message by message: *Not sent* (with what the mail server
answered: a wrong app password, a refused sender), *Refused* (an address the customer did not
register — add it to its recipients or its workbook — or an automatic reply), *No case* (the reply
names no open case of this customer: keep `[NetCoreNOC #N]` in the subject). Replies are read every
minute from the IMAP credential chosen there; *Send a test message* checks the sending side. Gmail
and Microsoft 365 need an app password.

**A customer with no mailbox of its own** writes through Settings → Email, and its replies are read
only if Settings → Email names an IMAP server (ADR #549): Settings → Email → *Read replies* — the
card then says when the inbox was last read and what went wrong. A reply is read whether or not
someone opened it in the mailbox first (since ADR #549; before, an opened reply was skipped), and
the appliance never marks messages read or moves them. From that inbox only messages naming a case
(`[NetCoreNOC #N]`, or answering one of its messages) from a registered address are taken; the rest
is left alone and recorded nowhere.

## When you are stuck

```sh
docker compose exec netcorenoc python -m netcorenoc db status      # which database, which schema
docker compose exec netcorenoc python -m netcorenoc audit verify   # is the audit log intact?
docker compose logs --tail 200 netcorenoc                          # what the appliance said
docker compose logs --tail 200 postgres                            # what the database said
make checksums                                                     # are the console files intact?
```

Then open an issue with the output and the steps that led there.
