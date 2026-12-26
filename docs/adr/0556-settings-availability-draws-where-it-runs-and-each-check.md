# 556. Settings → Availability draws where it runs, and each check carries the button that fixes it

Release: v0.31.0

- **Context**: the owner found the Availability screen hard to read for the person it is for, who is
  not an operator: cards of text (*Database failover*, *Outside monitors*, *Brokers*), half the
  screen empty, and an *Act now* that said what was wrong but offered nothing to press. Docker
  Compose, k3s and Kubernetes were all drawn the same way, so none of them showed what runs where.
  Headlamp's Map view (2025) and the owner's reference — the cluster, its nodes, the pods on each
  and their containers, nested — showed the shape a reader recognises.
- **Decision**:
  - **A picture first** (`ui/…/availtopo.js`): on Kubernetes the cluster (`k3s` named when the
    kubelets say so), a box per node (its OS shortened, *control plane* when it is one), the
    release's pods on each node and their containers; on Compose the containers in two columns, the
    appliances and then the database with what streams from it. On the left what feeds it: the
    brokers' traps and an outside monitor. Lines are the relations the server reports: the leader
    *writes* to the primary, the primary *streams* to each replica and to the backup service
    (*waits* when synchronous). Every box is a button whose name says its state in words; colour is
    never alone. The first thing shown is what needs attention.
  - **Details beside it** (`availdetail.js`): a click on a box shows what was a card — the
    database's failover and replicas, the monitors' calls and the address to give one, each broker's
    silence, a container's image, restarts and why it last stopped, a node's size and pressure, and
    the leader's hand-over and pod size (#542). No card of its own any more.
  - **One button per check that is not OK** (`engine/operate/availfix.py`, `availfixes.js`): *act*
    (the appliance does it now), *go* (the screen where it is set), *copy* (a server command, one
    click) or *monitor* (the address an uptime monitor should call). *Back up now*: on Kubernetes a
    CloudNativePG `Backup` (the chart's Role may `create` backups only); on Compose a request the
    backup service takes within 30 s (`backup_request`, migration 0062, taken once through
    `take_backup_request()`, SECURITY DEFINER, the backup role's only new grant). *Rehearse a
    restore* on Compose: the backup service restores the newest chain into a scratch folder, starts
    a server on it with no listener, reads the schema back, records the drill and removes the copy.
    Where the appliance must not act itself (it holds no Docker socket and no cluster-admin token),
    the button copies `sudo netcorenoc restore-drill`, `restart backup` or `reconfigure --backup s3`
    — new everyday commands. `POST /api/availability/act` is `config.write`, admin, audited
    (`backup.request`); asking twice while one waits is asking once.
  - **What the picture reads**: the appliance lists the release's pods by label and reads the nodes
    through a read-only `ClusterRole` (`rbac.nodes`, on by default; off, the nodes are named from
    the pods and their health is *unknown*, never drawn as healthy). A pod's environment, volumes and
    annotations are never read into it.
  - The screen spans the width the settings column leaves; the System → Availability note is one
    line.
  - Found by the round and fixed: the database detail showed the reader pool's
    `synchronous_commit` (off, for its side writes); it now shows the writer's, what the traps are
    committed with (#555). Compose names the appliance's container `netcorenoc`, not its random id.
- **Consequences**: in the Compose lab, *Back up now* ran an incremental base backup and a logical dump in 9 s and *Rehearse a
  restore* restored and read back 92 tables in 2 s; both turned their checks *OK*. The first drill
  found a real fault: a scratch server started with `max_connections=10` is refused recovery
  ("insufficient parameter settings") — the limits recovery checks now stay the primary's. Tests:
  `tests/ops/test_topology.py`, `tests/api/settings/test_availability_act.py`, the DOM tests in
  `tests/ui/test_settings_dom.py` (Compose and a three-node k3s cluster), `tests/store/
  test_privileges.py` (the backup role takes a request, once, and updates nothing) and the chart's
  render in CI (`rbac.nodes`).
