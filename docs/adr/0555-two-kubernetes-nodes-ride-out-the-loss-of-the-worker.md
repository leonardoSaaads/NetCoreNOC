# 555. Two Kubernetes nodes ride out the loss of the worker; the installer shapes the release to the cluster it finds

Release: v0.31.0

- **Context**: the owner asked, before approving #554, for a critical scenario on real Kubernetes
  rather than k3s: two servers, Ubuntu Server 24.04 and Debian 13, a node powered off under load.
  The lab built it with kubeadm 1.37.0 (the Ubuntu node the control plane, untainted, the Debian
  node a worker), Calico 3.33, MetalLB 0.15.3 in L2 mode and local-path storage, and ran the
  installer's `--mode kubernetes` on it, unchanged, with 10 numbered traps a second straight at the
  trap address. What it found, in order:
  - **The install failed after 20 minutes**: the chart's three database instances need three nodes
    (one stayed Pending), and its sizes — 2 CPUs for the appliance, 1 for the database — did not fit
    beside a kubeadm control plane on a 4-CPU node ("Insufficient cpu"). The probable cause was
    named right; the shape was the chart's, not the cluster's.
  - **No trap arrived while the leader ran on the control plane**: kubeadm labels it
    `node.kubernetes.io/exclude-from-external-load-balancers`, MetalLB honours the label, and the
    trap Service keeps the devices' addresses (`externalTrafficPolicy: Local`), so only the
    leader's node may announce it. kubeadm and Talos document removing the label with the taint.
  - **The worker's loss cost 431 s and 4 310 of 6 000 traps**: the operators ran one pod each,
    all on the worker. Kubernetes evicts a pod from a silent node after 300 s; until CloudNativePG's
    operator ran again nothing promoted the replica, and the standby had no database to lead.
  - After the database's promotion the standby waited its grace (30 s, #542) for a leader that was
    gone with its node.
  - The control plane's loss stops everything: no API server, nothing is rescheduled or relabelled,
    and CloudNativePG's primary on the surviving node steps down within seconds because its primary
    lease cannot be renewed (it will not risk two primaries). The appliance spooled what it
    received for its watchdog's 60 s, then stepped down.
  - On the way, two causes the catalog did not know: Debian's containerd looks for CNI plugins in
    `/usr/lib/cni` (add-ons install to `/opt/cni/bin`), and "failed calling webhook … connection
    refused" (a pod network that does not cross nodes). And `kubectl rollout status` gives up at
    once on a Deployment past its progress deadline, so a rerun failed on an operator that had since
    started.
- **Decision**:
  - **The installer reads the cluster** (`k8s::_shape`): the nodes that take workloads (Ready, not
    cordoned, no NoSchedule or NoExecute taint) and what the smallest of them can still allocate —
    its allocatable less what its pods already ask for, this release's own aside, so a rerun
    measures as the first run did. One node: one of each (as k3s). Two: two appliance pods and two
    database instances, one of each on each node, with `dataDurability: preferred` — `required`
    would stop every write while the replica's node is down, and after a failover until the old
    primary returns (CloudNativePG documents `preferred` as the self-healing choice; a failover may
    then lose the last commits, which the spool replays). Three or more: the chart's. Below what the
    chart asks of one node (about 3.2 CPUs and 4 GiB) the pods are sized down, as #553 did for k3s.
    A two-node cluster is warned about the control plane.
  - **The operators survive a node**: with two nodes or more, CloudNativePG's operator and Envoy
    Gateway's controller run two replicas each, on two nodes where they can, through kubectl's own
    kustomize over the projects' manifests (a rerun applies the same). Both elect their leader
    through a Lease; CloudNativePG documents more replicas as its operator's high availability.
  - **The label is said, and offered**: a node that takes workloads but is excluded from load
    balancers is named, with the command; asked interactively whether to remove it (default no —
    the cluster's decision), never assumed.
  - **The standby's grace ends when the leader is gone** (`Standby.leader_gone`, which
    `store/standby.may_try` asks only during the grace): when no other appliance pod is Ready —
    its node stopped reporting, or it was deleted — there is nobody to leave the lock to. A leader
    that only lost the database stays Ready (`/healthz` answers while its process runs) and keeps
    its grace; not known is not gone.
  - Operators are waited for with `kubectl wait --for=condition=Available`, and a timeout prints the
    namespace's pods and latest warnings for the probable cause; the chart's failure is reported
    under its own step.
  - Not changed: the appliance's watchdog (60 s). Raising it would spool longer through a control
    plane's loss, and also leave a frozen leader holding the lock longer (#542's fence); that is a
    choice for the owner.
- **Consequences**: on two nodes the installer runs to Done in about a minute (operators on both
  nodes, one appliance pod and one database instance each). Powered off with the leader, the
  primary and both operators' leaders on it, the worker cost 110 s and 1 100 of 4 800 traps with the
  operators on both nodes, then **84 s and 813 of 4 800** with the grace ended: the floor is
  Kubernetes' own (the node controller's grace, 50 s) plus CloudNativePG's promotion (18 s). It came
  back with nothing lost. The control plane's node is the one two nodes cannot lose (2 396 of
  4 800, until 29 s after it returned): three control-plane nodes for that, and broker proxies at
  the sites, which lost no trap through any switch in the k3d drills (#546). In the lab, a container
  stood for each server: IP-in-IP was not available in its kernel (Calico routed directly), mounts
  were made shared and disk eviction thresholds lowered, and the control-plane images were loaded
  from a local copy (registry.k8s.io was not reachable). Found and left for the NOC QA round:
  Settings → Availability shows the reader pool's `synchronous_commit` (off, by design for its side
  writes), not what the spool's checkpoint commits with (on). Tests:
  `tests/repo/test_installer.py` (shapes, free capacity in every unit, the label, the operators'
  replicas, the causes), `tests/store/test_standby.py` and `tests/ops/test_takeover.py` (the grace).
  `takeover.py` stood at the 400-line guard, so the leader's watch (`Leader`) moved, unchanged, to
  `engine/operate/watchdog.py` in a commit of its own.
