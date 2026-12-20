# shellcheck shell=bash
# k3s on this host (ADR #547): the smallest Kubernetes, one node, for a lab, a branch office or a
# VPS. Production that must survive a node is three nodes and the Kubernetes path (docs/install.md).
# k3s's own Traefik and Gateway API CRDs are switched off: Envoy Gateway serves Gateway API here,
# with the CRDs it was built for. ServiceLB stays for the console; traps take the broker proxy on
# this host, because ServiceLB rewrites a trap's source address and the device would be lost.

# What the host needs (cgroup v2, systemd or OpenRC — k3s's installer supports both —, NixOS's
# declarative k3s) is checked by `host::preflight` before any question (ADR #552).
k3s::ask() { :; }

k3s::apply() {
  sys::root "k3s"
  local work
  work=$(mktemp -d)
  if ! sys::has k3s || [ "${DRY_RUN:-0}" = 1 ]; then
    ui::step "k3s ${K3S_VERSION} (its installer checks the binary's SHA-256 itself)"
    sys::fetch "$K3S_SCRIPT_URL" "$work/k3s-install.sh"
    sys::run env INSTALL_K3S_VERSION="$K3S_VERSION" \
      INSTALL_K3S_EXEC="server --disable=traefik --disable=gateway-api-crd --write-kubeconfig-mode=0600" \
      sh "$work/k3s-install.sh"
  fi
  export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
  # NixOS's k3s (and an install without its symlinks) has `k3s kubectl`, not always `kubectl`.
  sys::has kubectl || kubectl() { k3s kubectl "$@"; }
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
  sys::udp_buffer
  k3s::_image
  [ "${DRY_RUN:-0}" = 1 ] || rm -rf "$work"
}

# k3s answers before its node has registered, and `kubectl wait` on no node fails at once ("no
# matching resources found"): first wait for the node to appear, then for it to be Ready (ADR #553).
k3s::_node() {
  if [ "${DRY_RUN:-0}" != 1 ]; then
    local i
    for i in $(seq 1 90); do
      kubectl get nodes -o name 2>/dev/null | grep -q . && break
      [ "$i" -lt 90 ] || ui::die "k3s started, but no node registered in 3 minutes: see \`journalctl -u k3s\`"
      sleep 2
    done
  fi
  sys::run kubectl wait --for=condition=Ready node --all --timeout=5m
}

# The appliance's image, built here from the source and handed to k3s's containerd, when the
# chosen image is a local name (no registry in it).
k3s::_image() {
  local first=${CFG[image]%%/*}
  case ${CFG[image]} in */*) case $first in *.* | *:* | localhost) return 0 ;; esac ;; esac
  sys::need docker
  ui::step "Building ${CFG[image]} from the source and handing it to k3s"
  sys::run docker build -t "${CFG[image]}" "${CFG[source]}"
  if [ "${DRY_RUN:-0}" = 1 ]; then
    sys::run k3s ctr -n k8s.io images import -
  else
    ui::busy k3s::_import
  fi
}

k3s::_import() { docker save "${CFG[image]}" | k3s ctr -n k8s.io images import -; }
