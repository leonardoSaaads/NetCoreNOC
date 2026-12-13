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
