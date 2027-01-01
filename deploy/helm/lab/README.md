# The chart's lab: kind, three zones, every dependency

The production shape of [`deploy/helm/netcorenoc`](../netcorenoc/README.md) on one machine: a
control plane and three workers, each in a zone of its own (`kind.yaml`), so the chart's
anti-affinity and zone spread are real and a node can be lost. It is where ADR #542's failover
measurements were taken (below). Nothing here is for production: the CA is self-signed, the
"vault" is External Secrets' `fake` provider, and the object store runs on the cluster it backs up.

| File | What it is |
|---|---|
| `kind.yaml` | the cluster: 1 control plane, 3 workers in zones `zone-a`..`zone-c`, cgroup v2 |
| `platform.yaml` | what a platform team provides: an internal CA (`ClusterIssuer internal-ca`), the Envoy Gateway class, MetalLB addresses `172.21.255.200-250` |
| `seaweedfs.yaml` | S3-compatible object storage on your own servers (SeaweedFS, TLS from the internal CA) |
| `values-kind.yaml` | the chart's values for this lab: smallest sizes, External Secrets, backups to SeaweedFS |
| `ci.sh`, `values-ci.yaml` | CI's smaller lab (ADR #543): kind, Calico, CloudNativePG and the chart with Secrets made on the spot, then the policies checked both ways and the leader's pod deleted — `deploy/helm/lab/ci.sh` on any machine with kind, kubectl, helm and docker |
| `k3d.yaml`, `values-k3d.yaml` | the same chart on **k3s** (k3d: three k3s servers, embedded etcd, zones `zone-a`..`zone-c`): Traefik and k3s's Gateway API CRDs off, Envoy Gateway in, NetworkPolicy enforced by k3s itself (ADR #546, #547; results below) |

## Versions it was tested with (December 2026)

| Component | Version | From |
|---|---|---|
| Kubernetes (kind node image) | 1.37.0 | kind |
| Gateway API CRDs | v1.6.0 | `kubernetes-sigs/gateway-api` release `standard-install.yaml` |
| Envoy Gateway | v1.9.0 | `envoyproxy/gateway` release `install.yaml` |
| cert-manager | v1.21.3 | `cert-manager/cert-manager` release `cert-manager.yaml` |
| CloudNativePG | 1.31.0 (PostgreSQL 18.7) | `cloudnative-pg/cloudnative-pg` release `cnpg-1.31.0.yaml` |
| Barman Cloud plugin | v0.16.0 | `cloudnative-pg/plugin-barman-cloud` release `manifest.yaml` |
| External Secrets Operator | chart 2.15.0 | `external-secrets` Helm chart |
| MetalLB | v0.16.2 | `metallb/metallb` `config/manifests/metallb-native.yaml` |
| Prometheus Operator CRDs | v0.95.2 | `prometheus-operator` release `stripped-down-crds.yaml` |
| SeaweedFS | 4.57 | `chrislusf/seaweedfs` image |
| Calico (NetworkPolicy only; kindnet keeps the routes) | v3.33.1 | `projectcalico/calico` `manifests/calico-policy-only.yaml` |

## Install, in order

Each step needs the one before it. Run from the repository's root; `$D` is a directory only you can
read (`umask 077`) that holds the lab's generated secrets.

1. **The cluster**: `kind create cluster --config deploy/helm/lab/kind.yaml`; then **something that
   enforces NetworkPolicy** (below): `kubectl apply --server-side -f calico-policy-only.yaml`, and
   let its CNI plugin read the cluster's information, which that manifest leaves out:
   `kubectl patch clusterrole calico-cni-plugin --type=json -p '[{"op":"add","path":"/rules/-","value":{"apiGroups":["projectcalico.org","crd.projectcalico.org"],"resources":["clusterinformations"],"verbs":["get","list"]}}]'`.
2. **The operators and their CRDs**, each with `kubectl apply --server-side`: the CRDs are larger
   than the 256 KiB a client-side apply's `last-applied` annotation may hold. Order: Gateway API,
   then Envoy Gateway **with `--force-conflicts`** (its `install.yaml` carries its own copy of the
   Gateway API CRDs, under another field manager), cert-manager, CloudNativePG, the Barman Cloud
   plugin (it needs cert-manager), MetalLB, the Prometheus Operator CRDs; then
   `helm upgrade --install external-secrets … -n external-secrets --create-namespace`.
3. **The platform**: `kubectl apply -f deploy/helm/lab/platform.yaml`, then
   `kubectl apply -f deploy/helm/lab/seaweedfs.yaml`.
4. **The object store's key**, made here and never committed: an access key and a secret key from
   `/dev/urandom`, an identities file `s3.json` allowing `Read`, `Write`, `List` and `Tagging` on
   bucket `netcorenoc-backups` only, as Secret `seaweedfs-s3` in namespace `storage`. The Barman
   Cloud plugin creates the bucket on its first backup.
5. **The namespace and its secrets**: namespace `noc` labelled
   `pod-security.kubernetes.io/enforce=restricted`; `secret.key` and `secrets.key` (32 random bytes,
   base64) and the runtime role's password (24 random bytes) into a `SecretStore` named `vault`;
   the same S3 key pair as Secret `netcorenoc-backup-s3` (`ACCESS_KEY_ID`, `ACCESS_SECRET_KEY`); the
   internal CA's `ca.crt` as Secret `lab-internal-ca`. **Keep `$D`**: `secret.key` and
   `secrets.key` are what make a restored database readable (docs/runbook.md).
6. **The image**: build it from this tree and import it into every node (below).
7. **The chart**:
   `helm install netcorenoc deploy/helm/netcorenoc -n noc -f deploy/helm/lab/values-kind.yaml --wait --timeout 20m`.
   The notes print where the bootstrap administrator's one-time password is.
8. **The names**: `noc.lab.internal` → the internal Gateway's address (`kubectl -n noc get gateway`),
   in `/etc/hosts`. Traps go to `kubectl -n noc get svc netcorenoc-traps` (UDP 162).
9. **Prometheus**, if you run one: a viewer service token (People & access → Service tokens) as
   Secret `netcorenoc-metrics-token`, key `token`; the ServiceMonitor scrapes with it.

## Things the lab taught

- **Loading the image into kind.** `kind load docker-image` imports every platform of a multi-arch
  manifest list and fails when Docker saved only one. Import it per node instead:
  `docker save --platform linux/amd64 IMAGE | docker exec -i NODE ctr -n k8s.io images import --platform linux/amd64 --digests --snapshotter=overlayfs -`.
- **CloudNativePG's operand image** (`ghcr.io/cloudnative-pg/postgresql:18.7-standard-trixie`) is
  pulled by each node. Behind a proxy or offline, import it into the nodes the same way; the
  Cluster pulls `IfNotPresent`.
- **local-path volumes are not sized.** kind's provisioner puts every volume on the host's disk, so
  Settings → Availability's *Data disk* reports the host's filesystem, not the 1 GiB asked for.
- **A new archive needs a new `serverName`.** The plugin refuses to archive into a folder that
  already holds another cluster's WAL ("Expected empty archive"). After re-creating the database,
  set `database.cnpg.backup.serverName` to a new name and take a backup at once.
- **The Availability page needs the operator's view.** The chart's Role lets the pod `get` the
  `Cluster` and the `ObjectStore`; without it the page says it could not read them, never "ok".
- **A NetworkPolicy nobody enforces looks like one that works.** kind's own network (kindnet)
  enforces policies through nftables' `queue`, which a kernel built without `CONFIG_NFT_QUEUE`
  lacks; kindnet then logs `netlink receive: no such file or directory` each second and lets
  everything through. Test a policy by what it must refuse, never only by what still works. Calico
  in policy-only mode enforces it on such a kernel (iptables and ipset); pods started before it
  keep their old interface and are not covered until re-created.
- **After the host restarts, the nodes may swap addresses.** Docker hands the kind nodes their
  addresses again, in another order; a kindnet pod keeps the old one and routes as if it were
  another node (one node's pods then cannot reach another's). Delete that node's kindnet pod and
  the route that points at the node itself.

## The failover drills, measured

Traffic: a linkDown and, 0.5 s later, its linkUp, 10 pairs a second, each pair on its own `ifIndex`,
straight at the trap Service (direct UDP) or through a broker proxy outside the cluster. Counted
after each drill: pairs sent, alarms stored, alarms left active (an up lost), raises missing.

| Drill | Path | Pairs | Missing | Active | Switch |
|---|---|---|---|---|---|
| leader pod deleted | direct UDP | 400 | 4 | 3 | lock at +1.4 s; one gap of 0.3 s while MetalLB moved the address (+1.9 to +2.2 s) |
| leader pod deleted | broker proxy | 400 | 0 | 0 | the proxy retried through the switch |
| leader's node killed (`docker kill`) | direct UDP | 700 | 25 | 6 | lock at +2.0 s (the kernel closed the sessions) |
| leader's node frozen (`docker pause`) | direct UDP | 1000 | 612 | 6 | lock at +60.7 s: the server ended the silent leader's session (`watchdogSeconds`) |
| database primary deleted | direct UDP | 600 | 0 | 0 | the leader stayed; its writer was back at +8.3 s, the spool kept the rest |
| leader pod deleted, policies enforced (Calico) | direct UDP | 400 | 11 | 5 | lost between +0.1 and +2.2 s, as above |
| leader pod deleted, egress restricted too | direct UDP | 400 | 6 | 6 | lost between +1.7 and +2.2 s; the new leader relabelled itself through the API |
| point-in-time restore into a new cluster | — | — | — | — | healthy in 61 s; alarms, audit chain and schema matched the target |
| restore through the chart (`database.cnpg.restore`) | — | — | — | — | healthy in 70 s with its replica and its own archive; the owner and the runtime role signed in over TLS only |

The policies, tested by what they refuse (Calico enforcing, `networkPolicy.egress.restrict: true`):

| From | To | Expected | Seen |
|---|---|---|---|
| the Gateway's proxies | the appliance's console port | open | open (`/readyz` 200 through the Gateway) |
| the devices (outside) | the trap port, UDP | open | open (the drills) |
| a database pod | the appliance's console port | refused | refused |
| the standby appliance pod | the leader's console port | refused | refused |
| the object store's namespace | the database | refused | refused (DNS from there: open) |
| the appliance | DNS, the database, the API server | open | open |
| the appliance | the object store, the Gateway's control plane | refused | refused |

What the drills found and ADR #542 fixed: the standby's hand-over drained through the proxy's
path and was refused; a clear that arrived before its raise left the alarm active; a varbind
profiler reloaded whole after a takeover blocked the new leader's event loop 2.2 s in every 7.9; and
a frozen node kept the instance lock for good, because its kernel still answered TCP keepalives.
Direct UDP loses the seconds of a switch and nothing else; a broker proxy loses nothing.

### The signal flow through failures (ADR #543)

A fibre cut at a customer — four devices, 36 raises (links and BGP sessions), then their clears —
through a broker proxy; the situation confirmed and escalated to the NOC in the console; the NOC's
agent on Gemini 3.5 Flash-Lite through the lab's egress proxy. Then each failure, while it ran:

| Failure | While | Seen |
|---|---|---|
| `helm upgrade` to a new image, three times | 1200 traps over 240 s, 750 over 150 s, 1500 over 300 s, through the proxy | none dropped: the proxy held what each restarting pod refused (HTTP 503) and resent it |
| leader pod deleted | the agent answering a mention | the new leader ended the run `interrupted` at its takeover (+7.6 s) and resumed it |
| leader pod deleted, three more times | the agent answering a mention | no error in the stopping pod's log; each run cut was ended and resumed, the third not: three resumptions that hour (ADR #520). Before ADR #543's fix one run met the store already closed, recorded `AssertionError` as its failure and was never resumed |
| leader pod deleted | the agent working an escalated case (8 tool calls made) | ended at the takeover, resumed 5 s later; the resumed run finished the case (10 calls) |
| database primary deleted | the agent working an escalated case (6 calls made) | the run failed with the server's shutdown, was recorded, and resumed 10 s later; the resumed run finished the case (7 calls) |
| database primary deleted | the console open on that case | each poll answered 503 for the seconds of the switch (a 500 and a traceback before ADR #543) |
| both key files rotated (runbook §7) | the appliance running, the agent's Gemini key sealed | `admin rekey` re-sealed 5 values; the audit chain verified; sign-in, the agent and the console worked before and after the old line was removed. The keys Secret is immutable: External Secrets wrote the new one once it was deleted |
| a worker node powered off (`docker kill`), then the `out-of-service` taint | the standby and a database replica on it | both pods deleted 10 s after the taint, `Pending` (local volumes) until the node came back; both ready 20 s after |
| each zone drained, its node restarted, uncordoned, in turn (a node upgrade) | 5 traps a second for 25 min, through the proxy | the zones took 42 s, 150 s and 47 s; the leader moved twice, the primary once. The primary's zone hung until uncordoned by hand: see below. 7 498 of 7 500 traps counted: the proxy delivered all 7 500 and the leader's spool held every one from the 344th on, so two consecutive traps were lost inside the appliance in the first minute, while the first zone drained. Ruled out since: neither pod's spool held a record past its cursor (nothing was handed over), no dead letter, no rollback left unretried. Not explained then (the old pods' logs went with them; the host's disk was also nearly full); a stop that lost traps was fixed since (ADR #563), and the drill repeated below lost none |
| soak: an hour, the leader deleted every 10 minutes (5 hand-overs), the database primary deleted once at 35 min | 5 traps a second through the proxy, 18 000 in all | **18 000 of 18 000 counted**; the leader's memory 276–302 MiB with no growth, the standby's about 100 MiB; each spool pruned after its hand-over; during the switch the ingest answered 503 and the proxy sent again. Pod logs kept across restarts (`kubectl logs -f` per pod, reattached) |
| the chart pushed to a registry and installed by digest | — | `helm upgrade` from `oci://…@sha256:…` rendered what the local chart renders; a wrong digest was refused |

**The archive deadlock.** The object store (SeaweedFS, one pod, a local volume) sat on the primary's
node. Draining it evicted the store, which could not start elsewhere; CloudNativePG's switchover
waits for the old primary's last WAL to reach the archive, so it waited for a store that could not
come back, and the drain for the switchover. Uncordoning the node let the store return, and the
drain finished. In production the store is outside the cluster or on nodes never drained with the
database's ([runbook §8](../../../docs/runbook.md#upgrading-the-nodes-one-zone-at-a-time)).

The run numbers jump after a database failover (CloudNativePG's promoted replica starts each
sequence past what the old primary had cached); nothing reads them as consecutive.

### k3s: three servers on k3d (ADR #546, #547)

The owner's own test on k3d found two things this lab then reproduced: nginx log lines on port 80,
and traps stored under the wrong addresses. Both came from the path in front of the cluster, not
from the appliance; what changed for them is in ADR #546 and #547.

| Seen | Why | Now |
|---|---|---|
| `connect() failed (111: Connection refused) while connecting to upstream`, `server: 0.0.0.0:80` | k3d's load balancer (`k3d-<name>-serverlb`) **is an nginx**; it forwarded port 80 to nodes where nothing listened, because the chart's Gateway had an HTTPS listener only | the Gateway answers port 80 with a redirect to HTTPS (`gateway.internal.httpRedirect`); `http://…:8080/settings` → 301 `https://noc.lab.internal/settings`, then 200 on every node |
| traps from `10.42.0.6`, `10.42.1.4` (pods) and `172.30.0.5` | k3s's ServiceLB (klipper-lb) and k3d's nginx both rewrite a UDP datagram's source, so the devices became the platform's own addresses | Settings → Availability → *Trap sources* warns about it, naming the address and the fix. Through the broker proxy each device keeps its address; a relay that sends from its own names the device in `snmpTrapAddress.0`, and with the relay's address listed as a **trap forwarder** the devices were `10.10.10.101` and `.102`, as sent |
| k3s's Gateway API CRDs (v1.7.0, standard channel) refused by Envoy Gateway's install (v1.6.1, experimental) | k3s v1.37 ships its own copy of the CRDs | `--disable=gateway-api-crd` (and `--disable=traefik`): Envoy Gateway installs the CRDs it was built for |

A 15-minute run, 5 traps a second through the broker proxy, while the servers went:

| Failure | Console | Traps |
|---|---|---|
| the leader's server killed (`docker kill`) | about 10 s away, then blips of about 1 s | none lost |
| the database primary's server killed | 28 s away (CloudNativePG promoted a replica) | none lost |
| **all three servers killed for 61 s** (a site's power) | 109 s in all: back about 50 s after they started | none lost: the proxy held 283 traps and sent them when the appliance answered |
| the run | — | **4 500 sent, 4 500 counted** (225 for each of 20 `ifIndex`), 0 dropped |

**The zones again, after ADR #563.** Three k3s servers, one per zone; every trap its own `ifIndex`, so
what is missing is known by number, not by a count; through the broker proxy, with no policies and a
NodePort in place of the Gateway. CoreDNS ran one pod per zone: with k3s's single one, the zone that
held it also took the database's name away.

| Failure | Traps | Console away |
|---|---|---|
| each zone drained, its server restarted, uncordoned, in turn; each back in 33 to 39 s | 1 262 of 1 262 at 10 a second | 4 s, 10 s and 10 s |
| the same at 40 a second | 5 105 of 5 105 | 21 s and 10 s; none in the zone with neither the leader nor the primary |
| the leader's zone killed, then the primary's | 2 081 of 2 081 | 26 s, then 92 s |
| the zone with **both the leader and the primary** killed, and kept away until the console answered | 1 268 of 1 268 | 81 s: Kubernetes takes about 50 s to call the node lost, then CloudNativePG promotes |

The proxy held what the appliance could not take, and sent it when it answered. Straight UDP has no
such buffer: with no leader there is nobody to receive it.

**Straight UDP, one fault at a time (ADR #623).** Three k3s servers, every pod on two of them, ten numbered traps a
second to each server's address, no proxy:

| Failure | Traps stored | Console away |
|---|---|---|
| the leader's pod deleted | 133 of 133 | 4.5 s |
| an upgrade of the appliance | 139 of 139 | 5 s |
| the leader's server drained | 251 of 251 | 8 s |
| the database primary's pod deleted | 113 of 113 | 2.5 s |
| the database primary's server off | 475 of 475 | 30 s |
| the leader's server off | 227 of 240 (before: 115 of 389) | 5 s (before: 20 s) |
| the leader's server cut from the network | 193 of 339 | 17 s |
| one server with the leader and the primary | 108 of 959 | 87 s, and 44 s with a node grace of 20 s |

The owner's `send-test-trap-v2.sh` (a DWDM incident: 17 events raised, then cleared with
`status` `ACTIVE`/`RESOLVED`) left its 17 alarms active before ADR #546; they clear now, on a
broker by range (Docker Compose) and through the proxy on k3d.


### k3s and Supabase (ADR #575 to #578)

Two nodes of k3s on k3d, the installer's `--mode kubernetes --db managed`, numbered traps through a broker
proxy, the console in a browser. First beside Supabase's own PostgreSQL and Supavisor in containers, then
twice from a GitHub runner to a real free project in us-east-1 (PostgreSQL 17.12, the session pooler,
`verify-full` with Supabase's certificate).

| On the real project | First run | Second run, after #577 and #578 |
|---|---|---|
| a round trip, median | 4.7 ms | 8.4 ms |
| the install, to two ready pods | 34 s | 40 s |
| signed in with an authenticator; the first alarm on the screen | 2.4 s | 3.0 s |
| leader pod deleted | 13 s away | 18 and 19 s away, with a storm's backlog in hand |
| every session of the appliance ended at once | none away | none away |
| **the leader's node frozen, the cluster's only CoreDNS on it** | **nothing led until it came back** (287 s) | a new leader **65 s** after, the console 69 s away |
| traps | 1 022 of 6 318 stored when the run ended, the rest still in the proxy | **2 712 of 2 712** |
| 600 new alarms at once | — | stored at about 9 a second: the round trip is the limit |

| Seen | Now |
|---|---|
| the pooler dropped the time limits asked for at the start of a session, so a frozen leader kept its lock for good | set on the session: a new leader after 58 and 61 s (#575) |
| on the transaction pooler (6543) six clients of six held the lock | refused before anything is installed or written |
| the installer had never installed with a managed database | the runtime role, its password and the certificate are made and passed (#576) |
| one CoreDNS, gone with its node | the database's last address is kept (#577); the installer offers a second CoreDNS |
| 11.75 trips to the database for a new alarm | 8.78 (#578), and [the figures by distance](../../../docs/configure.md#a-managed-postgresql-supabase-and-others) |

What the project itself showed: the Data API's roles (`anon`, `authenticated`, `service_role`) read none of
the tables; Supabase's advisors have no exposure to report, and warn of five functions without a fixed
`search_path`, all of which run with the caller's rights and are called by the appliance with its own.

### Two nodes on kubeadm: Ubuntu Server 24.04 and Debian 13 (ADR #555)

The owner's critical case on real Kubernetes rather than k3s: kubeadm 1.37.0, the Ubuntu node the
control plane (untainted, so it runs workloads too) and the Debian node a worker, 4 CPUs each;
Calico 3.33.1, MetalLB 0.15.3 (L2), local-path storage; the installer's `--mode kubernetes`,
traps through a LoadBalancer. 10 numbered linkDown traps a second straight at the trap address;
counted after each run by the alarms stored, `ifIndex` by `ifIndex`. A server powered off with
`docker kill`, then started again five to seven minutes later:

| Run | Database promoted | New leader | Console back | Traps lost | Found, and what changed |
|---|---|---|---|---|---|
| installer before #555 | — | — | — | — | Failed after 20 min: the third instance Pending, 2 CPUs for the appliance beside the control plane ("Insufficient cpu"). Now shaped to two nodes |
| leader on the control plane | — | — | — | all | kubeadm's `exclude-from-external-load-balancers` label: MetalLB never announced the trap address. Now named and offered |
| the worker (leader, primary and both operators' leaders on it) | +399 s | +430 s | +431 s | 4 310 of 6 000 | the operators' one pod each waited 300 s to be evicted. Now two each |
| the same | +73 s | +111 s | +110 s | 1 100 of 4 800 | the standby left the lock to a leader gone with its node for 30 s. Now ended |
| the same | +74 s | +83 s | +84 s | **813 of 4 800** | the floor: the node controller's grace (50 s) and the promotion (18 s) |
| the control plane's node (leader and primary on the worker) | — | +329 s | — | 2 396 of 4 800 | no API server: the primary stepped down at +10 s (its lease), the appliance at +90 s (watchdog), back 29 s after the node |

No trap was lost when a node came back. What a container standing for a server lacked, and the lab
gave it: IP-in-IP (Calico routed directly instead), shared mount propagation (`mount
--make-rshared /`, as kind does), disk eviction thresholds for a sandbox disk 88 % full, and the
control-plane images, loaded from a local copy because registry.k8s.io was not reachable. Debian's
own containerd looked for the CNI plugins in `/usr/lib/cni`
([troubleshoot](../../../docs/troubleshoot.md#pods-on-one-node-stay-containercreating-failed-to-find-plugin-calico-in-path-usrlibcni)).
