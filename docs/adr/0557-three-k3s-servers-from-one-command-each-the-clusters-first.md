# 557. Three k3s servers from one command each; the cluster's first server says what to run on the others

Release: v0.31.0

- **Context**: one k3s node is one point of failure, and the owner's NOC will run on three hosts of
  different families (Debian 13, Ubuntu Server, RHEL) on an internal network, set up by someone who
  is not a Kubernetes operator. k3s's own guidance for high availability with embedded etcd: an odd
  number of servers, the first started with `--cluster-init`, the others with `--server` and the
  cluster's token; flags such as `--disable` the same on all; TCP 6443 and 2379-2380 between the
  servers, 10250 and VXLAN (UDP 8472) between all nodes, never from outside (k3s docs, *High
  Availability Embedded etcd*, *Requirements*, *Networking services*, *Embedded registry mirror*).
- **Decision**:
  - **The first server** (`--mode k3s`) writes its k3s settings as a drop-in,
    `/etc/rancher/k3s/config.yaml.d/50-netcorenoc.yaml`: `cluster-init: true`, the components it
    disables, `embedded-registry: true`, and `node-ip` when given. A single node is therefore
    already a one-member etcd cluster that can grow; an older single node is converted by
    `reconfigure` (k3s moves SQLite to etcd on the restart).
  - **`sudo netcorenoc nodes add`** on the first server prints the one command to run on each other
    server (the installer fetched at the same version, `--mode k3s --join ADDRESS
    --join-token-file FILE`) and the cluster's token, marked secret, to put in that file. It then
    waits for three Ready servers and spreads the release over them (`reconfigure`: replicas,
    database instances and the anti-affinity follow the nodes, #555).
  - **A joining server** is asked for the token file and nothing else: no release, no database, no
    console settings — those live in the cluster. It checks it reaches the first server's 6443
    before installing, writes the token at 0600, the same drop-in with `server:` and `token-file:`,
    and waits for its own node to be Ready. `netcorenoc status` and `nodes` work on it;
    `reconfigure` refuses and names the first server.
  - **Images without a registry**: the appliance's image is tagged `netcorenoc.invalid/netcorenoc:…`
    and pinned in containerd; k3s's embedded mirror (Spegel) serves it to the other servers.
    `.invalid` never resolves (RFC 6761) and `disable-default-registry-endpoint` keeps k3s from
    trying it: the lab caught nodes asking the network for the first name, `netcorenoc.local`
    (mDNS's, which any machine could answer). A `registries.yaml` of the host's own is kept.
  - **The firewall**: firewalld (RHEL) gets the servers' subnet and the pod and service networks as
    trusted sources and 80/443/tcp, 162/udp open; ufw (Ubuntu, Debian when present) the same
    allowances. Asked once, shown in the plan.
  - **The host checks** warn of an unsynchronised clock (etcd and every certificate need the
    servers to agree), a hostname of `localhost` (two nodes of the same name are refused), RHEL 10
    without `kernel-modules-extra`, and SELinux enforcing (k3s's installer adds `k3s-selinux` from
    rpm.rancher.io; only then — elsewhere it is skipped). Diagnose names a duplicate hostname, a
    token from another cluster and an etcd peer port that is closed.
  - A secret the cluster already holds is created again only when its file is given again
    (`k8s::_fresh`): a rerun asks for none.
  - Kubernetes mode is unchanged: an existing cluster's nodes are its administrator's; `nodes add`
    prints the kubeadm guidance.
  - **The mirror heals itself**: k3s's embedded mirror (Spegel) does not recover from a start
    while the server it bootstraps from is unreachable — after the lab's power loss it stayed
    closed (TCP 5001, "image state tracker exited: provider manager closed" every second) on the
    two servers that came up first, until their k3s restarted; no upstream report was found. Every
    server gets `netcorenoc-mirror-check` (a systemd timer, every five minutes, a random delay of
    up to two): on a k3s up five minutes with 5001 closed it restarts k3s — the pods keep running —
    at most once an hour. The image's spread waits up to twelve minutes for a mirror that does so,
    remaking its pull pod every 30 s, before it names the server and the command.
- **Consequences**: the lab — three servers on one internal network (Debian 13 with firewalld,
  Ubuntu 24.04 with ufw, RHEL 10 from UBI with SELinux off), 4 GiB and 2 CPUs each:
  - the first server installed in about 4 minutes; the joins took 30 s (token file) and 28 s
    (token typed at the prompt); `nodes add` spread two appliances and three database instances,
    one per server; RHEL got the image through the mirror (284 MB in 2.4 s);
  - the leader's server lost for 3 minutes under traps: 3 600 of 3 600 stored, the standby leading
    in 5 s. The first server (leader, primary and the cluster's DNS) lost for 4 minutes, a second
    server's k3s restarted meanwhile: 4 200 of 4 200 stored; the replica promoted at +99 s, the
    standby leading at +107 s, the console away 0–110 s and 162–192 s (etcd lost its majority
    while two servers were down);
  - the same drill before two fixes lost 2 700 traps: a broker proxy's backlog went in one batch
    over the server's 2 000-record limit and was set aside whole (it is now split until the server
    takes it, and only a record the server cannot read is set aside), and the cluster's only CoreDNS
    was on the lost server (now one per server, three at most);
  - a power loss of the whole lab came back with no hand on it, apart from the mirror above;
  - CloudNativePG shows "Cluster is unrecoverable and needs manual intervention" for about 10 s while
    a replica rejoins, and "Failing over" until the old primary is back while the new one already
    serves: the console reads the instances, not that phrase; ServiceLB's status listed two of the
    three addresses while all three served 443.
