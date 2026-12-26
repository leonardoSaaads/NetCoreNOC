# 553. One k3s node installs at the first try, and a failed attempt is picked up by the next

Release: v0.31.0

- **Context**: the owner's k3s install on Ubuntu 24.04 (2 vCPUs, 4 GiB) stopped twice. Reproduced
  on a host of that size, six causes: CloudNativePG refused the Cluster (one instance with one
  synchronous replica); the rerun's `pre-upgrade` migrations waited for a database the first try
  never made; the appliance (2 CPUs), the database (1 CPU, 2 GiB) and two Envoy proxies (512 MiB
  each) did not fit the node ("Insufficient cpu"); `kubectl wait … node --all` ran before the node
  registered; the key files were letters and digits, which the vault refuses ("key 1 is not a
  base64 secret key"); and the trap said "stopped at line 13 (exit 0)", sys::run's own line.
- **Decision**: the chart writes `synchronous` only with more than one instance and refuses a
  `number` not less than `instances`. On k3s the installer reads the node's allocatable and, below
  4 CPUs or 7.5 GiB, sizes the appliance (500m, 768 MiB) and the database (500m, 1 GiB); one Envoy
  proxy (`gateway.envoy.proxyResources`, no PDB). Before `helm upgrade`, a release left behind is
  settled: mid-operation with a revision that ran, rolled back to it; never ran and no database,
  uninstalled (the namespace and its Secrets stay), its migrations' Job with it; never ran with its
  database, upgraded (the hook finds it). Keys are `sys::key` (32 bytes, base64); a Secret holding
  the earlier installer's refused keys is made again, anything else kept. The trap names the
  caller's file and line, the command and its status (`sys::stopped`); a chart that does not come
  up shows its pods, database, this attempt's warnings and the migrations' last lines. The host
  check says when Docker has no buildx (Ubuntu's `docker.io`), with the package; the image's apt
  step runs with `DEBIAN_FRONTEND=noninteractive`.
- **Consequences**: k3s asks for 2 CPUs and 4 GB (3 at the least), warns under 15 GB free. On a lab
  host of the owner's size (Ubuntu 24.04, 2 CPUs, 4 GiB), the previous installer stopped three
  times — the node race, the webhook, the hook — and this one, run once over what they left,
  installed (the console answering through the Gateway); on a fresh host, once and clean; a rerun
  changes nothing. Tests: `tests/repo/test_installer.py`, the CI chart job (renders, refusal).
