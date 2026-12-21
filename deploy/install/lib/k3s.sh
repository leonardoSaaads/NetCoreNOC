# shellcheck shell=bash
# k3s on this host (ADR #547): the smallest Kubernetes. One node for a lab, a branch office or a
# VPS; three servers for a NOC that rides out the loss of one (ADR #557, docs.k3s.io → High
# Availability Embedded etcd): the first server starts the cluster (`cluster-init`), and
# `netcorenoc nodes add` prints the one command each other server runs (`--join ADDRESS`, the
# token typed or from a file). k3s's own Traefik and Gateway API CRDs are switched off on every
# server (k3s requires the same `disable` on all): Envoy Gateway serves Gateway API here, with the
# CRDs it was built for. ServiceLB stays for the console; traps take the broker proxy on this host,
# because ServiceLB rewrites a trap's source address and the device would be lost.

# What the host needs (cgroup v2, systemd or OpenRC — k3s's installer supports both —, NixOS's
# declarative k3s) is checked by `host::preflight` before any question (ADR #552).

#: The servers' flags, as a drop-in after any config.yaml of the host's own (k3s reads
#: config.yaml.d/*.yaml in order; `disable+` appends to the host's list instead of replacing it).
K3S_CONFIG=/etc/rancher/k3s/config.yaml.d/50-netcorenoc.yaml
K3S_REGISTRIES=/etc/rancher/k3s/registries.yaml
#: A joining server's copy of the cluster's token (the first server's own is k3s's, under
#: /var/lib/rancher/k3s/server/token).
K3S_JOIN_TOKEN=/etc/rancher/k3s/netcorenoc-join.token
#: The image built on the first server is named for a registry that does not exist: the embedded
#: registry mirror (Spegel) then serves it, from the server that has it, to every other node — no
#: registry to run, no Docker on the others (docs.k3s.io → Embedded Registry Mirror). `.invalid`
#: never resolves (RFC 6761), and k3s is told not to try it (disable-default-registry-endpoint):
#: `.local` was mDNS's, which another machine on the network could answer.
K3S_REGISTRY=netcorenoc.invalid
#: What k3s gives pods and Services, trusted on a firewall beside the nodes' own network.
K3S_POD_CIDR=10.42.0.0/16
K3S_SERVICE_CIDR=10.43.0.0/16

# A joining server asks for the cluster's token, and nothing else: the release is the first
# server's, and spreads over this one once it is Ready.
k3s::ask() {
  [ -n "${CFG[join]:-}" ] || return 0
  [[ ${CFG[join]} =~ ^[A-Za-z0-9.:-]+$ ]] || ui::die "--join ${CFG[join]}: an address or a name"
  # Kept outside /etc until the plan is accepted: nothing on the host changes before "Go ahead?".
  K3S_ASKED=$(mktemp -d)
  trap 'rm -rf "$K3S_ASKED"' EXIT
  # Run again on a server that joined, it keeps the token it has: given again only to change it.
  if [ -z "${CFG[join_token_file]:-}" ] && [ -r "$K3S_JOIN_TOKEN" ] && [ -s "$K3S_JOIN_TOKEN" ]; then
    cp "$K3S_JOIN_TOKEN" "$K3S_ASKED/token"
    return 0
  fi
  [ -n "${CFG[join_token_file]:-}" ] || ui::hint "The join token is shown by \`sudo netcorenoc nodes add\` on the first server."
  ui::secret join_token_file "The cluster's join token" "$K3S_ASKED/token"
}

k3s::apply() {
  sys::root "k3s"
  local work changed=0
  work=$(mktemp -d)
  [ -z "${CFG[join]:-}" ] || k3s::_reach
  k3s::_firewall
  ui::step "k3s's configuration: $([ -n "${CFG[join]:-}" ] && echo "joining ${CFG[join]}" || echo "the first server of a cluster")"
  if [ -n "${CFG[join]:-}" ]; then
    local token=/dev/null  # --dry-run asked nothing into a file
    [ -r "${K3S_ASKED:-}/token" ] && token=$K3S_ASKED/token
    sys::write "$K3S_JOIN_TOKEN" 0600 secret <"$token"
  fi
  k3s::_config >"$work/config.yaml"
  if [ "${DRY_RUN:-0}" = 1 ] || ! cmp -s "$work/config.yaml" "$K3S_CONFIG"; then
    sys::write "$K3S_CONFIG" 0600 <"$work/config.yaml"
    changed=1
  fi
  # A registries.yaml of the host's own (a private registry, its credentials) is never replaced.
  if [ -s "$K3S_REGISTRIES" ] && ! grep -qs 'Written by the NetCoreNOC installer' "$K3S_REGISTRIES"; then
    grep -qs "^  $K3S_REGISTRY:" "$K3S_REGISTRIES" \
      || ui::warn "$K3S_REGISTRIES is this host's own: add \`  $K3S_REGISTRY:\` under its \`mirrors:\` (on every server), or the other servers cannot get the appliance's image"
  else
    k3s::_registries | sys::write "$K3S_REGISTRIES" 0644
  fi
  if ! sys::has k3s || [ "${DRY_RUN:-0}" = 1 ]; then
    ui::step "k3s ${K3S_VERSION} (its installer checks the binary's SHA-256 itself)"
    sys::fetch "$K3S_SCRIPT_URL" "$work/k3s-install.sh"
    # k3s's SELinux policy (k3s-selinux, from rpm.rancher.io) only where SELinux enforces: a host
    # without it has nothing to label, and would fetch packages for nothing.
    local skip=true
    host::selinux_enforcing && skip=false
    sys::run env INSTALL_K3S_VERSION="$K3S_VERSION" INSTALL_K3S_EXEC="server" \
      INSTALL_K3S_SKIP_SELINUX_RPM="$skip" sh "$work/k3s-install.sh"
  elif [ "$changed" = 1 ]; then
    # A single server becomes the first of a cluster here: k3s moves its SQLite to etcd when it
    # starts with cluster-init (docs.k3s.io). Pods keep running while k3s restarts.
    ui::step "Restarting k3s with its new configuration"
    sys::run systemctl restart k3s
  fi
  export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
  # NixOS's k3s (and an install without its symlinks) has `k3s kubectl`, not always `kubectl`.
  sys::has kubectl || kubectl() { k3s kubectl "$@"; }
  if [ -n "${CFG[join]:-}" ]; then
    k3s::_node
    k3s::_mirror_watch
    sys::udp_buffer
    [ "${DRY_RUN:-0}" = 1 ] || rm -rf "$work"
    k3s::_joined
    return 0
  fi
  if { ! sys::has helm && [ "$OS_FAMILY" != nixos ]; } || [ "${DRY_RUN:-0}" = 1 ]; then
    ui::step "Helm ${HELM_VERSION}"
    local url=${HELM_URL/ARCH/$ARCH}
    sys::fetch "$url" "$work/helm.tgz"
    sys::fetch "$url.sha256sum" "$work/helm.sha256"
    [ "${DRY_RUN:-0}" = 1 ] || sys::verify "$work/helm.tgz" "$(cut -d' ' -f1 "$work/helm.sha256")"
    sys::run tar -xzf "$work/helm.tgz" -C "$work"
    sys::run install -m 0755 "$work/linux-$ARCH/helm" /usr/local/bin/helm
  fi
  k3s::_node
  k3s::_mirror_watch
  k3s::_dns
  sys::udp_buffer
  k3s::_image
  [ "${DRY_RUN:-0}" = 1 ] || rm -rf "$work"
}

# The cluster's DNS on more than one server (ADR #557). k3s runs one CoreDNS: the lab lost every
# name in the cluster with the server it ran on, and the standby appliance could not find the
# database that had already failed over. One per Ready node, three at most; k3s's manifest spreads
# them over the nodes and sets no count of its own, so the count kept here stays.
k3s::_dns() {
  local nodes want have
  nodes=$(kubectl get nodes --no-headers 2>/dev/null | awk '$2 == "Ready"' | grep -c . || true)
  want=$((nodes < 3 ? nodes : 3))
  [ "$want" -gt 1 ] || return 0
  have=$(kubectl -n kube-system get deployment coredns -o jsonpath='{.spec.replicas}' 2>/dev/null || true)
  [ "${have:-0}" -lt "$want" ] || return 0
  ui::step "The cluster's DNS on $want servers"
  sys::run kubectl -n kube-system scale deployment/coredns --replicas="$want"
}

k3s::_config() {
  printf '# Written by the NetCoreNOC installer (ADR #557): the same on every server. Run it again to\n'
  printf '# change; edits here are lost. A config.yaml beside it stays the host'"'"'s own.\n'
  printf 'write-kubeconfig-mode: "0600"\n'
  printf 'disable+:\n  - traefik\n  - gateway-api-crd\n'
  printf 'embedded-registry: true\n'
  # Only the registries registries.yaml lists (this one): docker.io and ghcr.io pull as before.
  printf 'disable-default-registry-endpoint: true\n'
  if [ -n "${CFG[join]:-}" ]; then
    printf 'server: https://%s:6443\n' "${CFG[join]}"
    printf 'token-file: %s\n' "$K3S_JOIN_TOKEN"
  else
    printf 'cluster-init: true\n'
  fi
  [ -z "${CFG[node_ip]:-}" ] || printf 'node-ip: %s\n' "${CFG[node_ip]}"
  return 0
}

k3s::_registries() {
  printf '# Written by the NetCoreNOC installer (ADR #557): images named %s/… are shared between\n' "$K3S_REGISTRY"
  printf '# the nodes by the embedded registry mirror; that registry does not exist anywhere else.\n'
  printf 'mirrors:\n  %s:\n' "$K3S_REGISTRY"
}

# The first server answers on 6443 before anything is installed here: what stops a join most often
# (a firewall there, another network) is said before k3s waits for it.
k3s::_reach() {
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  local code
  code=$(curl -sk -o /dev/null -w '%{http_code}' --noproxy '*' --max-time 10 "https://${CFG[join]}:6443/ping" 2>/dev/null || true)
  case $code in
    2?? | 401 | 403) ui::ok "the first server answers at ${CFG[join]}:6443" ;;
    *) ui::die "${CFG[join]}:6443 does not answer from this host (HTTP ${code:-none}): both must be on the same network, and its firewall must let TCP 6443, 2379-2380, 10250, 5001 and UDP 8472 in from here (its installer opens them; \`sudo netcorenoc doctor\` there)" ;;
  esac
}

# The subnet this host reaches the others on (its address's own network, e.g. 10.0.0.0/24): what a
# firewall trusts, beside k3s's pods and Services. Never the whole world: VXLAN (UDP 8472) opens a
# node's pod network to whoever reaches it (docs.k3s.io → Inbound Rules).
k3s::_subnet() {
  local ip=${CFG[node_ip]:-} cidr
  [ -n "$ip" ] || ip=$(if [ -n "${CFG[join]:-}" ] && sys::has ip; then
    ip -4 route get "${CFG[join]}" 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1
  else sys::primary_ip; fi)
  [ -n "$ip" ] && sys::has ip || return 1
  cidr=$(ip -o -4 addr show 2>/dev/null | awk -v ip="$ip" '{split($4, a, "/"); if (a[1] == ip) print $4}' | head -1)
  [ -n "$cidr" ] || return 1
  sys::network "$cidr"
}

k3s::_firewall() {
  local kind subnet
  kind=$(host::_firewall)
  case $kind in firewalld | ufw) ;; *) return 0 ;; esac
  subnet=$(k3s::_subnet) || subnet=""
  if [ -z "$subnet" ]; then
    ui::warn "$kind is on and this host's network was not found: open TCP 6443, 2379-2380, 10250, 5001 and UDP 8472 to the other servers by hand (docs/install.md#three-servers)"
    return 0
  fi
  ui::say "  $kind is on: the other servers ($subnet), k3s's pods and Services are let in, and the"
  ui::say "  console (TCP 80, 443) and traps (UDP 162) from anywhere."
  ui::confirm "Open those on this host's firewall?" || { ui::warn "not opened: the other servers cannot join until they are"; return 0; }
  ui::step "The firewall ($kind)"
  if [ "$kind" = firewalld ]; then
    sys::run firewall-cmd --permanent --zone=trusted --add-source="$subnet" \
      --add-source="$K3S_POD_CIDR" --add-source="$K3S_SERVICE_CIDR"
    sys::run firewall-cmd --permanent --add-port=80/tcp --add-port=443/tcp --add-port=162/udp
    sys::run firewall-cmd --reload
  else
    local from
    for from in "$subnet" "$K3S_POD_CIDR" "$K3S_SERVICE_CIDR"; do sys::run ufw allow from "$from"; done
    sys::run ufw allow 80,443/tcp
    sys::run ufw allow 162/udp
  fi
}

# k3s answers before its node has registered, and `kubectl wait` on no node fails at once ("no
# matching resources found"): first wait for the node to appear, then for it to be Ready (ADR #553).
k3s::_node() {
  local me
  me=$(cat /proc/sys/kernel/hostname 2>/dev/null || uname -n)
  if [ "${DRY_RUN:-0}" != 1 ]; then
    local i
    for i in $(seq 1 150); do
      kubectl get node "$me" -o name >/dev/null 2>&1 && break
      [ "$i" -lt 150 ] || ui::die "k3s started, but this node did not register in 5 minutes: see \`journalctl -u k3s\`"
      sleep 2
    done
  fi
  sys::run kubectl wait --for=condition=Ready "node/$me" --timeout=5m
}

# A joining server has nothing of the release to install: it says what it joined, and what next.
k3s::_joined() {
  local servers=0
  [ "${DRY_RUN:-0}" = 1 ] || servers=$(kubectl get nodes -l node-role.kubernetes.io/control-plane -o name 2>/dev/null | grep -c . || true)
  ui::section "Joined in $(ui::_took $((SECONDS - UI_START)))"
  finish::line "Cluster" "this server and $((servers - 1)) other(s), at ${CFG[join]}"
  if [ "$servers" -lt 3 ]; then
    finish::line "Next" "join a third server: two cannot lose either (etcd needs a majority)"
  else
    finish::line "Next" "on the first server, \`sudo netcorenoc nodes add\` spreads NetCoreNOC over them"
  fi
  finish::line "Nodes" "sudo netcorenoc nodes    (the cluster's servers, on any of them)"
  [ -n "$UI_LOG" ] && finish::line "This log" "$UI_LOG"
  finish::record_joined
}

# The appliance's image, built here from the source and handed to k3s's containerd, when the
# chosen image is a local name (no registry in it) or the embedded mirror's (K3S_REGISTRY).
k3s::_image() {
  host::local_image "${CFG[image]}" || return 0
  sys::need docker
  ui::step "Building ${CFG[image]} from the source and handing it to k3s"
  sys::run docker build -t "${CFG[image]}" "${CFG[source]}"
  if [ "${DRY_RUN:-0}" = 1 ]; then
    sys::run k3s ctr -n k8s.io images import -
  else
    ui::busy k3s::_import
  fi
  # Pinned, as k3s pins the images it imports itself: the kubelet's image collection never removes
  # it, and the mirror keeps it for the nodes that start a pod on it later.
  sys::run k3s ctr -n k8s.io images label "$(k3s::_ref "${CFG[image]}")" io.cri-containerd.pinned=pinned
  k3s::_spread
}

# k3s::_spread — the image on every other Ready server before the release asks for it (ADR #557):
# each pulls it through the mirror, so a server that cannot is found now rather than by an upgrade
# that waits ten minutes on ImagePullBackOff. The lab found how one cannot: a server whose k3s
# started while the server it bootstraps from was down (a power loss of the whole cluster) keeps a
# mirror with no peers, TCP 5001 closed, until k3s restarts — which `netcorenoc-mirror-check` does
# by itself (`k3s::_mirror_watch`). So a stuck server is waited for, up to twelve minutes, before
# it is named. A copy on every server also keeps the image when the first one is lost.
k3s::_spread() {
  local me node nodes work stuck=() left=()
  me=$(cat /proc/sys/kernel/hostname 2>/dev/null)
  nodes=$(kubectl get nodes --no-headers 2>/dev/null | awk -v me="$me" '$2 == "Ready" && $1 != me {print $1}' || true)
  [ -n "$nodes" ] || return 0
  ui::step "The image on the other servers ($(echo $nodes | tr ' ' ','))"
  work=$(mktemp -d)
  for node in $nodes; do
    k3s::_pull_pod "$node" >"$work/$node.yaml"
    sys::run kubectl apply -f "$work/$node.yaml"
  done
  for node in $nodes; do k3s::_pulled "$node" "$work" 60 || stuck+=("$node"); done
  if [ "${#stuck[@]}" -gt 0 ]; then
    ui::warn "k3s's registry mirror on $(IFS=,; echo "${stuck[*]}") has not served the image in a minute: waiting (a mirror that lost its peers restarts itself within ten minutes: netcorenoc-mirror-check there)"
    for node in "${stuck[@]}"; do k3s::_pulled "$node" "$work" 360 || left+=("$node"); done
  fi
  for node in $nodes; do
    sys::run kubectl -n kube-system delete pod "netcorenoc-image-$node" --ignore-not-found --wait=false
  done
  rm -rf "$work"
  [ "${#left[@]}" = 0 ] || ui::die "$(IFS=,; echo "${left[*]}") cannot get the image from the other servers (k3s's mirror there has lost its peers): run \`sudo systemctl restart k3s\` on $(IFS=,; echo "${left[*]}"), then this again"
}

# k3s::_pulled NODE WORK TRIES — 0 once NODE's pull pod has the image, 1 when it cannot get it.
# Within 60 tries a pod stuck on ErrImagePull for 30 (a minute: a mirror that just restarted takes
# a while to learn who has the image) is given up; beyond (the wait for a mirror
# that restarts itself) it is made again every 30 s: the kubelet's back-off would wait five minutes
# more after the mirror came back.
k3s::_pulled() {
  local node=$1 work=$2 tries=$3 pod=netcorenoc-image-$1 state i
  for i in $(seq 1 "$tries"); do
    state=$(kubectl -n kube-system get pod "$pod" -o jsonpath='{.status.phase}/{.status.containerStatuses[0].state.waiting.reason}' 2>/dev/null || true)
    case $state in
      Succeeded/* | Running/*) return 0 ;;
      */ErrImagePull | */ImagePullBackOff)
        if [ "$tries" -le 60 ]; then
          [ "$i" -lt 30 ] || return 1
        elif [ $((i % 15)) = 0 ]; then
          sys::run kubectl -n kube-system delete pod "$pod" --ignore-not-found --wait=true
          sys::run kubectl apply -f "$work/$node.yaml"
        fi
        ;;
    esac
    [ "${DRY_RUN:-0}" = 1 ] && return 0
    sleep 2
  done
  return 1
}

# k3s::_mirror_watch — every server restarts its own k3s when the embedded registry mirror is down
# (ADR #557). k3s's mirror (Spegel) does not recover from a start while the server it bootstraps
# from is unreachable: the lab's power loss left it closed on two of three servers until k3s
# restarted. Restarting k3s keeps the pods running (its unit kills only k3s itself). A systemd timer,
# every five minutes after a k3s that has been up five, at most one restart an hour, spread by a
# random delay so two servers do not restart together and take etcd's majority with them.
k3s::_mirror_watch() {
  sys::systemd || return 0
  ui::step "A check that restarts k3s when its registry mirror is down"
  k3s::_mirror_check | sys::write /usr/local/sbin/netcorenoc-mirror-check 0755
  k3s::_mirror_unit service | sys::write /etc/systemd/system/netcorenoc-mirror-check.service 0644
  k3s::_mirror_unit timer | sys::write /etc/systemd/system/netcorenoc-mirror-check.timer 0644
  sys::run systemctl daemon-reload
  sys::run systemctl enable --now netcorenoc-mirror-check.timer
}

k3s::_mirror_unit() {
  if [ "$1" = service ]; then
    printf '[Unit]\nDescription=NetCoreNOC: restart k3s when its registry mirror is down (ADR #557)\n'
    printf 'After=k3s.service\n\n[Service]\nType=oneshot\nExecStart=/usr/local/sbin/netcorenoc-mirror-check\n'
  else
    printf '[Unit]\nDescription=NetCoreNOC: check k3s'"'"'s registry mirror every five minutes (ADR #557)\n\n'
    printf '[Timer]\nOnBootSec=5min\nOnUnitActiveSec=5min\nRandomizedDelaySec=2min\n\n'
    printf '[Install]\nWantedBy=timers.target\n'
  fi
}

k3s::_mirror_check() {
  cat <<'CHECK'
#!/bin/sh
# Written by the NetCoreNOC installer (ADR #557): k3s's embedded registry mirror listens on TCP 5001
# on every server; closed on a k3s up for five minutes, k3s is restarted (its pods keep running).
# At most once an hour; `journalctl -u netcorenoc-mirror-check` says when it did.
set -eu
stamp=${NETCORENOC_MIRROR_STAMP:-/run/netcorenoc-mirror-restart}
systemctl is-active --quiet k3s || exit 0
since=$(systemctl show k3s -p ActiveEnterTimestampMonotonic --value)
uptime=$(cut -d. -f1 /proc/uptime)
[ $((uptime - since / 1000000)) -ge 300 ] || exit 0
ss -Hltn 'sport = :5001' | grep -q . && exit 0
if [ -f "$stamp" ] && [ $(($(date +%s) - $(stat -c %Y "$stamp"))) -lt 3600 ]; then
  echo "k3s's registry mirror (TCP 5001) is down; k3s was restarted less than an hour ago" >&2
  exit 0
fi
touch "$stamp"
echo "k3s's registry mirror (TCP 5001) is down: restarting k3s (its pods keep running)"
systemctl restart k3s
CHECK
}

# A pod that only pulls the image on one node, and does nothing else: no token, no privilege.
k3s::_pull_pod() {
  cat <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: netcorenoc-image-$1
  namespace: kube-system
  labels: {app.kubernetes.io/name: netcorenoc-image}
spec:
  nodeName: $1
  restartPolicy: Never
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 10001, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: pull
      image: ${CFG[image]}
      imagePullPolicy: IfNotPresent
      command: ["true"]
      resources: {requests: {cpu: 10m, memory: 16Mi}, limits: {memory: 32Mi}}
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: [ALL]}}
EOF
}

k3s::_import() { docker save "${CFG[image]}" | k3s ctr -n k8s.io images import -; }

# What containerd calls an image: docker.io/library/ before a bare name.
k3s::_ref() {
  case ${1%%/*} in
    *.* | *:* | localhost) [[ $1 == */* ]] && { printf '%s' "$1"; return; } ;;
  esac
  case $1 in */*) printf 'docker.io/%s' "$1" ;; *) printf 'docker.io/library/%s' "$1" ;; esac
}
