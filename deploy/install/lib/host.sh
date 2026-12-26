# shellcheck shell=bash
# The host before anything is changed (ADR #552): which Linux it is, how it becomes root, and
# whether it has what the chosen mode needs — each lack said with the command that fixes it on
# this distribution. The owner's runs found the gaps: `sudo curl … | sh` ran only curl as root, so
# the installer asked every question and only then said "needs root"; a proxy's address typed as
# http:// became https://http://…; nothing said what NixOS, Alpine or a firewall would need.
#
# Distributions (from /etc/os-release, ID and ID_LIKE): Debian and Ubuntu (apt), Fedora, RHEL,
# AlmaLinux, Rocky and Oracle Linux (dnf), openSUSE and SLES (zypper), Alpine (apk, OpenRC), Arch
# (pacman) and NixOS (declarative: the configuration to add, never an imperative install).

HOST_OS_RELEASE=${HOST_OS_RELEASE:-/etc/os-release}
declare -a HOST_ERRORS=() HOST_WARNINGS=()

host::detect() {
  OS_ID=unknown OS_LIKE="" OS_NAME="an unknown Linux" OS_VERSION=""
  if [ -r "$HOST_OS_RELEASE" ]; then
    # shellcheck disable=SC1090  # the system's own file, read for four values
    OS_ID=$(. "$HOST_OS_RELEASE" && printf '%s' "${ID:-unknown}")
    OS_LIKE=$(. "$HOST_OS_RELEASE" && printf '%s' "${ID_LIKE:-}")
    OS_NAME=$(. "$HOST_OS_RELEASE" && printf '%s' "${PRETTY_NAME:-${NAME:-$OS_ID}}")
    OS_VERSION=$(. "$HOST_OS_RELEASE" && printf '%s' "${VERSION_ID:-}")
  fi
  case " $OS_ID $OS_LIKE " in
    *" nixos "*) OS_FAMILY=nixos ;;
    *" alpine "*) OS_FAMILY=alpine ;;
    *" arch "*) OS_FAMILY=arch ;;
    *" suse "* | *" opensuse "* | *" sles "*) OS_FAMILY=suse ;;
    *" fedora "* | *" rhel "* | *" centos "*) OS_FAMILY=rhel ;;
    *" debian "* | *" ubuntu "*) OS_FAMILY=debian ;;
    *) OS_FAMILY=other ;;
  esac
  if [ -d /run/systemd/system ]; then INIT=systemd
  elif [ -x /sbin/openrc-run ] || sys::has rc-service; then INIT=openrc
  else INIT=none; fi
  export OS_ID OS_LIKE OS_FAMILY OS_NAME OS_VERSION INIT
}

# host::fix WHAT — the command (or the NixOS configuration) that provides WHAT here.
host::fix() {
  local what=$1
  case $OS_FAMILY:$what in
    nixos:docker) printf 'add `virtualisation.docker.enable = true;` to configuration.nix, then `sudo nixos-rebuild switch`' ;;
    nixos:k3s) printf 'add to configuration.nix: `services.k3s = { enable = true; role = "server"; extraFlags = [ "--disable=traefik" "--disable=gateway-api-crd" "--write-kubeconfig-mode=0600" ]; };` and `environment.systemPackages = [ pkgs.kubernetes-helm ];`, then `sudo nixos-rebuild switch` and run this again' ;;
    nixos:*) printf 'add `pkgs.%s` to environment.systemPackages in configuration.nix, then `sudo nixos-rebuild switch`' "$(host::_nixpkg "$what")" ;;
    debian:kubectl | rhel:kubectl | suse:kubectl | other:kubectl) printf 'https://kubernetes.io/docs/tasks/tools/ (the project'"'"'s own packages)' ;;
    debian:helm | rhel:helm | suse:helm | other:helm) printf 'https://helm.sh/docs/intro/install/ (the project'"'"'s own release)' ;;
    # Ubuntu packages Compose v2 as docker-compose-v2; Debian 13 as docker-compose (2.x, the CLI
    # plugin), and Debian 12's docker-compose is the old v1: there, Docker's own packages (ADR #554).
    debian:docker)
      case " $OS_ID $OS_LIKE " in
        *" ubuntu "*) printf 'sudo apt install docker.io docker-compose-v2 docker-buildx' ;;
        *) if [ "${OS_VERSION%%.*}" -ge 13 ] 2>/dev/null; then printf 'sudo apt install docker.io docker-compose docker-buildx'
           else printf 'Docker'"'"'s own packages, docker-ce and docker-compose-plugin: https://docs.docker.com/engine/install/debian/'; return 0; fi ;;
      esac
      printf '   (or Docker'"'"'s own: https://docs.docker.com/engine/install/)'
      ;;
    rhel:docker) printf 'Docker'"'"'s repository: https://docs.docker.com/engine/install/ (dnf install docker-ce docker-compose-plugin), then `sudo systemctl enable --now docker`' ;;
    suse:docker) printf 'sudo zypper install docker docker-compose && sudo systemctl enable --now docker' ;;
    alpine:docker) printf 'apk add docker docker-cli-compose && rc-update add docker default && service docker start' ;;
    arch:docker) printf 'sudo pacman -S docker docker-compose && sudo systemctl enable --now docker' ;;
    debian:*) printf 'sudo apt install %s' "$(host::_pkg "$what")" ;;
    rhel:*) printf 'sudo dnf install %s' "$(host::_pkg "$what")" ;;
    suse:*) printf 'sudo zypper install %s' "$(host::_pkg "$what")" ;;
    alpine:*) printf 'apk add %s' "$(host::_pkg "$what")" ;;
    arch:*) printf 'sudo pacman -S %s' "$(host::_pkg "$what")" ;;
    *) printf 'install %s with this system'"'"'s package manager' "$what" ;;
  esac
}

host::_pkg() {
  case $OS_FAMILY:$1 in
    arch:python3) printf python ;;
    alpine:docker-buildx) printf docker-cli-buildx ;;
    rhel:docker-buildx) printf docker-buildx-plugin ;;
    *) printf '%s' "$1" ;;
  esac
}

host::_nixpkg() { case $1 in helm) printf kubernetes-helm ;; *) printf '%s' "$1" ;; esac; }

host::error() { HOST_ERRORS+=("$1"); }
host::warning() { HOST_WARNINGS+=("$1"); }

# host::escalate ARGS... — for a mode that changes the host, become root before the next question:
# the installer starts again through sudo, doas or run0 with the mode already chosen (the same
# order Tailscale's installer tries them). Kubernetes mode stays the user's: kubectl and helm read
# that user's kubeconfig.
host::escalate() {
  [ "$(id -u)" -eq 0 ] || [ "${DRY_RUN:-0}" = 1 ] || [ "${CFG[mode]}" = kubernetes ] && return 0
  [ "${CHECK_ONLY:-0}" = 1 ] && return 0
  local via=""
  if sys::has sudo; then via=sudo; elif sys::has doas; then via=doas; elif sys::has run0; then via=run0; fi
  local why="this mode installs software and services on this host"
  if [ -z "$via" ]; then
    ui::die "$why, so it needs root, and neither sudo, doas nor run0 is here: run it again as root (su -)"
  fi
  ui::say "${_B}${CFG[mode]}${_N}: $why, so it runs as root (through $via)."
  ui::hint "\`sudo curl … | sh\` makes only curl root; the form is \`curl -fsSL …/install.sh | sudo sh\`."
  ui::confirm "Continue as root through $via?" || ui::die "nothing was changed"
  local debug=()
  [ "${UI_MODE:-standard}" = debug ] && debug=(--debug)  # NETCORENOC_DEBUG does not cross sudo
  exec "$via" bash "$INSTALLER_PATH" --mode "${CFG[mode]}" "${debug[@]}" "${ORIGINAL_ARGS[@]}"
}

# host::listening PROTO PORT — the local addresses (kernel hex) bound to PORT, read from /proc/net:
# minimal systems have neither ss nor netstat. A TCP socket listening is state 0A; UDP, 07.
host::listening() {
  local proto=$1 hex state=07 file
  hex=$(printf '%04X' "$2")
  [ "$proto" = tcp ] && state=0A
  for file in "/proc/net/$proto" "/proc/net/${proto}6"; do
    [ -r "$file" ] || continue
    awk -v p=":$hex" -v st="$state" 'NR > 1 && substr($2, length($2) - 4) == p && $4 == st {print $2}' "$file"
  done
}

# host::port_free PROTO PORT — false when something on this host already holds it.
host::port_free() { [ -z "$(host::listening "$1" "$2")" ]; }

# host::loopback HEXADDR — 127.0.0.0/8 (little-endian: its last byte is 7F) or ::1.
host::loopback() {
  local addr=${1%:*}
  [ ${#addr} -eq 8 ] && [ "${addr:6:2}" = 7F ] && return 0
  [ "$addr" = 00000000000000000000000001000000 ]
}

host::_memory_mb() { awk '/^MemTotal:/ {print int($2 / 1024)}' /proc/meminfo 2>/dev/null || echo 0; }

host::_free_gb() {  # host::_free_gb PATH — the free space under the nearest existing folder
  local path=$1
  while [ ! -d "$path" ] && [ "$path" != / ]; do path=$(dirname "$path"); done
  df -Pk "$path" 2>/dev/null | awk 'NR == 2 {print int($4 / 1048576)}'
}

host::selinux_enforcing() { sys::has getenforce && [ "$(getenforce 2>/dev/null)" = Enforcing ]; }

host::_firewall() {
  if sys::has firewall-cmd && firewall-cmd --state >/dev/null 2>&1; then printf firewalld
  elif sys::has ufw && ufw status 2>/dev/null | grep -q '^Status: active'; then printf ufw
  elif [ "$OS_FAMILY" = nixos ]; then printf nixos
  fi
}

host::_resources() {  # host::_resources MIN_MB MIN_GB PATH
  local mem free
  mem=$(host::_memory_mb)
  [ "${mem:-0}" -ge "$1" ] || host::warning "this host has ${mem} MB of memory; at least $1 MB is advised"
  free=$(host::_free_gb "$3")
  [ -z "$free" ] || [ "$free" -ge "$2" ] || host::warning "only ${free} GB free under $3; at least $2 GB is advised"
}

host::_tool() {  # host::_tool NAME [error|warning] — a lack, with what provides it here
  sys::has "$1" && return 0
  "host::${2:-error}" "$1 is needed: $(host::fix "$1")"
}

# Docker builds the image with its legacy builder when buildx is missing (Ubuntu's docker.io has
# none): it works, and Docker says it is deprecated (ADR #553).
host::_buildx() {
  docker buildx version >/dev/null 2>&1 ||
    host::warning "Docker's buildx plugin is missing: the image is built with the legacy builder, which Docker deprecates ($(host::fix docker-buildx))"
  return 0
}

host::_compose() {
  if ! sys::has docker; then host::error "Docker is needed: $(host::fix docker)"; return 0; fi
  if docker --version 2>/dev/null | grep -qi podman; then
    host::warning "\`docker\` here is Podman's emulation: NetCoreNOC is tested with Docker Engine ($(host::fix docker))"
  fi
  if ! docker info >/dev/null 2>&1; then
    [ "$(id -u)" -eq 0 ] && host::error "the Docker daemon does not answer: start it ($([ "$INIT" = openrc ] && echo 'service docker start' || echo 'sudo systemctl enable --now docker'))"
  elif ! docker compose version >/dev/null 2>&1; then
    host::error "Docker Compose v2 is needed (\`docker compose version\`): $(host::fix docker)"
  else
    release::published || host::_buildx  # nothing is built from a release (ADR #569)
  fi
  if host::selinux_enforcing; then
    host::warning "SELinux is enforcing: the settings, keys and certificate this writes are labelled for containers (chcon container_file_t)"
  fi
  host::_resources 2048 10 "${CFG[source]}"
}

host::_upgrade() { docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qx netcorenoc; }

# host::_ollama — a local Ollama the appliance's containers could not reach (ADR #550): one bound
# to loopback. One that listens beyond it is noted (OLLAMA_ADDRESS) for the k3s chart's `ollama`.
host::_ollama() {
  local addr wide=0 bound=0
  for addr in $(host::listening tcp 11434); do
    bound=1
    host::loopback "$addr" || wide=1
  done
  [ "$bound" = 1 ] || return 0
  if [ "$wide" = 1 ]; then OLLAMA_ADDRESS=$(sys::primary_ip); return 0; fi
  local how='sudo systemctl edit ollama → Environment="OLLAMA_HOST=0.0.0.0"'
  [ "$OS_FAMILY" = nixos ] && how='NixOS: services.ollama.host = "0.0.0.0";'
  host::warning "Ollama listens on 127.0.0.1 only, where no container reaches it: $how — and let the appliance's bridge (netcorenoc0 for Compose) through the firewall to TCP 11434"
}

host::_compose_late() {
  host::_ollama
  [ "${CFG[exposure]}" = lan ] && host::_tool openssl
  host::_upgrade && return 0  # its own ports, already held by it
  local console=${CFG[console_port]:-8080} traps=${CFG[trap_port]:-162}
  host::port_free tcp "$console" || host::error "TCP $console (the console) is in use on this host: --console-port another"
  host::port_free udp "$traps" || host::error "UDP $traps (traps) is in use on this host (snmptrapd? \`sudo systemctl disable --now snmptrapd\`), or --trap-port 1162"
}

# A local image name (no registry in it, or the embedded mirror's: K3S_REGISTRY) is built here,
# with Docker (`k3s::_image`).
host::local_image() {
  local first=${1%%/*}
  [ "$first" = "${K3S_REGISTRY:-netcorenoc.invalid}" ] && return 0
  case $1 in */*) case $first in *.* | *:* | localhost) return 1 ;; esac ;; esac
  return 0
}

host::_k3s_late() {
  # A joining server builds nothing: the image comes from the first through the embedded mirror.
  [ -n "${CFG[join]:-}" ] && return 0
  host::_ollama
  host::local_image "${CFG[image]}" && host::_tool docker && host::_buildx
  return 0
}

host::_kubernetes_late() { :; }

host::_k3s() {
  sys::cgroup_v2 || host::error "this host runs cgroup v1: Kubernetes 1.35+ needs cgroup v2 (boot with systemd.unified_cgroup_hierarchy=1)"
  if [ "$OS_FAMILY" = nixos ]; then
    sys::has k3s || host::error "NixOS installs k3s from its configuration: $(host::fix k3s)"
    sys::has helm || host::error "Helm is needed: $(host::fix helm)"
  else
    [ "$INIT" != none ] || host::error "k3s runs as a systemd or OpenRC service, and this host has neither"
  fi
  if [ "$OS_FAMILY" = rhel ] && [ "${OS_VERSION%%.*}" = 10 ] && ! modinfo br_netfilter >/dev/null 2>&1; then
    host::warning "RHEL 10 needs one more package for k3s: sudo dnf install -y kernel-modules-extra"
  fi
  if [ "$OS_FAMILY" = rhel ] && host::selinux_enforcing; then
    host::warning "SELinux enforces here: k3s's installer adds its policy (k3s-selinux, with container-selinux) from rpm.rancher.io and this system's repositories, which this host must reach"
  fi
  if ! sys::has k3s; then
    local port
    for port in 6443 80 443; do
      host::port_free tcp "$port" || host::error "TCP $port is in use on this host: k3s (and its Gateway) need it"
    done
  fi
  # ADR #557: a cluster's servers. etcd's leases and every certificate need their clocks to agree
  # (the first server's sizing says so too); each node registers under its hostname, so two of one
  # name cannot both join.
  if [ -n "${CFG[join]:-}" ] && sys::has timedatectl \
    && [ "$(timedatectl show -p NTPSynchronized --value 2>/dev/null)" = no ]; then
    host::warning "this host's clock is not synchronised (NTP): a cluster's servers must agree on the time — \`sudo timedatectl set-ntp true\` (chrony or systemd-timesyncd)"
  fi
  case $(cat /proc/sys/kernel/hostname 2>/dev/null) in
    localhost | localhost.localdomain | "") host::warning "this host is named localhost: give it a name of its own (\`sudo hostnamectl set-hostname noc-1\`), each server of a cluster needs one" ;;
  esac
  # firewalld and ufw: the installer asks to open them itself (k3s::_firewall).
  case $(host::_firewall) in
    nixos) host::warning "NixOS's firewall: \`networking.firewall.allowedTCPPorts = [ 6443 80 443 ]; networking.firewall.allowedUDPPorts = [ 162 ]; networking.firewall.trustedInterfaces = [ \"cni0\" \"flannel.1\" ];\`" ;;
  esac
  # ADR #553: k3s, its operators, the database and the appliance, measured on a 2-CPU 4 GiB VM:
  # that is the smallest host the install fits (the values are sized to it, k8s::_size).
  local cpus mem
  cpus=$(nproc 2>/dev/null || echo 0) mem=$(host::_memory_mb)
  [ "$cpus" -ge 2 ] || host::error "k3s with NetCoreNOC needs 2 CPUs; this host has $cpus"
  [ "${mem:-0}" -ge 2900 ] || host::error "k3s with NetCoreNOC needs 3 GB of memory at the least, 4 GB advised; this host has ${mem:-?} MB"
  host::_resources 3500 15 /var/lib
}

host::_kubernetes() {
  host::_tool kubectl
  host::_tool helm
  if sys::has kubectl && ! kubectl version --request-timeout=5s >/dev/null 2>&1; then
    host::error "kubectl reaches no cluster: check KUBECONFIG (kubectl config current-context)"
  fi
}

host::_proxy() {
  local python=""
  for python in python3 python3.14 python3.13 python3.12 python3.11 python3.10 ""; do
    [ -n "$python" ] && sys::has "$python" && "$python" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null && break
  done
  [ -n "$python" ] || host::error "Python 3.10 or newer is needed: $(host::fix python3)"
  if [ "$OS_FAMILY" = nixos ]; then
    host::error "the proxy installs a systemd unit in /etc, which NixOS keeps read-only. Run it in Docker: the command on the broker's page does that here"
  elif [ "$INIT" != systemd ]; then
    host::error "the proxy runs as a systemd service, and this host has none. Run it in Docker: the command on the broker's page does that here"
  fi
  sys::has curl || sys::has wget || host::error "curl or wget is needed: $(host::fix curl)"
}

host::_proxy_late() {
  local port=${CFG[listen]##*:}
  # A proxy already here holds its own port: this is its upgrade.
  sys::has systemctl && systemctl is-active --quiet netcorenoc-proxy 2>/dev/null && return 0
  if ! host::port_free udp "$port"; then
    if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx netcorenoc; then
      host::error "UDP $port is held by the NetCoreNOC appliance on this host: devices here can send it their traps directly, or give the proxy another port (--listen 0.0.0.0:1162)"
    else
      host::error "UDP $port is in use on this host (snmptrapd? \`sudo systemctl disable --now snmptrapd\`): --listen 0.0.0.0:1162"
    fi
  fi
}

# host::preflight [late] — what the chosen mode needs: at once after the mode is chosen (the
# tools, the kernel, the service manager), and again before the plan for what the answers decide
# (ports, the image). Errors stop (a dry run only reports them); warnings are shown, and it goes on.
host::preflight() {
  HOST_ERRORS=() HOST_WARNINGS=()
  if [ "${1:-}" = late ]; then
    "host::_${CFG[mode]}_late"
    [ ${#HOST_ERRORS[@]} -eq 0 ] && [ ${#HOST_WARNINGS[@]} -eq 0 ] && return 0
  else
    "host::_${CFG[mode]}"
    ui::step "This host: $OS_NAME ($(uname -m), ${INIT/none/no service manager})"
  fi
  local line
  for line in "${HOST_WARNINGS[@]}"; do ui::warn "$line"; done
  for line in "${HOST_ERRORS[@]}"; do printf '%s  ✗ %s%s\n' "$_R" "$line" "$_N" >&2; done
  [ ${#HOST_ERRORS[@]} -eq 0 ] && { [ "${1:-}" = late ] || ui::ok "ready for ${CFG[mode]}"; return 0; }
  [ "${CHECK_ONLY:-0}" = 1 ] && return 1
  [ "${DRY_RUN:-0}" = 1 ] && { ui::warn "a real run would stop here (dry run: going on)"; return 0; }
  ui::die "nothing was changed: fix the above, then run this again"
}
