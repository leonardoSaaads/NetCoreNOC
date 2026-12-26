# shellcheck shell=bash
# The host: what it is, what it has, and the two ways anything changes it (ADR #547). Every command
# that changes the host goes through sys::run, every file through sys::write: with --dry-run both
# only print what they would do, and nothing else on the host is touched.

sys::run() {
  if [ "${DRY_RUN:-0}" = 1 ]; then
    printf '%s+%s' "$_D" "$_N"
    printf ' %q' "$@"
    printf '\n'
    return 0
  fi
  # What the error trap names if this fails (ADR #553): the same words --dry-run prints, never a
  # secret (every secret reaches a command as a file).
  SYS_LAST=$(printf '%q ' "$@")
  # ADR #554: in the log, each command before its output; under --debug on the terminal too; in
  # standard mode a spinner while it runs. Its status is returned as it was, so `if ! sys::run`
  # still sees a failure and the error trap still names the step that ran it.
  if [ "${UI_SPLIT:-0}" = 1 ]; then
    printf '+ %s\n' "$SYS_LAST"
  elif [ -n "${UI_LOG:-}" ]; then
    printf '%s+ %s%s\n' "$_D" "$SYS_LAST" "$_N"
  fi
  local rc=0
  ui::_spin_start
  "$@" || rc=$?
  ui::_spin_stop
  return "$rc"
}

# sys::scratch VAR — a folder of this run's own (0700), its path put in VAR. Keys, tokens and
# downloads are made there, and it goes when the run ends, however it ends: a step that failed or a
# Ctrl-C would otherwise leave them in /tmp.
SYS_SCRATCH=()
sys::scratch() {
  local made
  made=$(mktemp -d)
  SYS_SCRATCH+=("$made")
  printf -v "$1" '%s' "$made"
}

sys::tidy() {
  [ "${#SYS_SCRATCH[@]}" = 0 ] || rm -rf "${SYS_SCRATCH[@]}"
  SYS_SCRATCH=()
}

# The ERR trap's report (ADR #553): where it stopped — the line of the step that failed, not
# sys::run's own —, the command that ran there, and its exit status, taken by the trap before
# anything else can change it: trap 'sys::stopped $? "$BASH_COMMAND"' ERR
sys::stopped() {
  local rc=$1 command=$2 i where=""
  # A failed sys::run reports at its `return` or, once returned, at its call: the command it ran.
  case $command in sys::run\ * | 'return "$rc"') command=${SYS_LAST:-$command} ;; esac
  for ((i = 1; i < ${#FUNCNAME[@]}; i++)); do
    if [ "${FUNCNAME[$i]}" = sys::run ]; then command=${SYS_LAST:-$command}; continue; fi
    where="${BASH_SOURCE[$i]##*/}:${BASH_LINENO[$((i - 1))]}"
    break
  done
  trap - ERR
  ui::die "stopped at ${where:-?} (exit $rc): ${command:0:300}
       Nothing after it was done, and what was done is kept: fix the cause above, then run the
       installer again."
}

# sys::write PATH MODE [secret] — the content comes on stdin. A secret file's content is never
# printed, even by --dry-run.
sys::write() {
  local path=$1 mode=$2 secret=${3:-}
  if [ "${DRY_RUN:-0}" = 1 ]; then
    printf '%s+ write %s (mode %s)%s\n' "$_D" "$path" "$mode" "$_N"
    if [ -z "$secret" ]; then sed 's/^/    | /'; else cat >/dev/null; fi
    return 0
  fi
  mkdir -p "$(dirname "$path")"
  (umask 077 && cat >"$path.tmp.$$")
  chmod "$mode" "$path.tmp.$$"
  mv -f "$path.tmp.$$" "$path"
}

sys::has() { command -v "$1" >/dev/null 2>&1; }

# ADR #554: the trap socket asks the kernel for 32 MiB of receive buffer, and Linux grants at most
# net.core.rmem_max (often 208 KiB): a storm's burst beyond it is dropped before any process sees
# it. Raised (never lowered) and kept across reboots; a host that refuses is told, not stopped.
sys::udp_buffer() {
  local want=33554432 have
  have=$(cat /proc/sys/net/core/rmem_max 2>/dev/null || echo "$want")
  [ "$have" -lt "$want" ] || return 0
  if [ "${OS_FAMILY:-}" = nixos ]; then
    ui::warn "raise the trap socket's buffer in NixOS's configuration: boot.kernel.sysctl.\"net.core.rmem_max\" = $want;"
    return 0
  fi
  printf '# Written by the NetCoreNOC installer: room for a burst of traps (ADR #554).\nnet.core.rmem_max = %s\n' "$want" |
    sys::write /etc/sysctl.d/90-netcorenoc.conf 0644
  sys::has sysctl && sys::run sysctl -q -w net.core.rmem_max="$want" || true
  # procps's sysctl says "Operation not permitted" and exits 0 (a container): what counts is the value.
  [ "${DRY_RUN:-0}" = 1 ] || [ "$(cat /proc/sys/net/core/rmem_max 2>/dev/null || echo 0)" -ge "$want" ] ||
    ui::warn "net.core.rmem_max stays $have here (the kernel refused it now; /etc/sysctl.d/90-netcorenoc.conf sets it at the next boot): a large burst of traps may be dropped until then"
}

# This host's name. Minimal images (Fedora's, Arch's) have no `hostname` command (ADR #552).
sys::hostname() {
  hostname -f 2>/dev/null || hostname 2>/dev/null || cat /proc/sys/kernel/hostname 2>/dev/null || uname -n
}

sys::need() {
  local tool
  for tool in "$@"; do
    sys::has "$tool" && continue
    [ "${DRY_RUN:-0}" = 1 ] && { ui::warn "$tool is needed (not found here)"; continue; }
    ui::die "$tool is needed: install it, then run this again"
  done
}

sys::check_os() {
  [ "$(uname -s)" = Linux ] || ui::die "this installer is for Linux (Windows: see docs/install.md)"
  case "$(uname -m)" in
    x86_64 | amd64) ARCH=amd64 ;;
    aarch64 | arm64) ARCH=arm64 ;;
    *) ui::die "unsupported processor $(uname -m): amd64 or arm64" ;;
  esac
  export ARCH
}

sys::root() { [ "$(id -u)" -eq 0 ] || [ "${DRY_RUN:-0}" = 1 ] || ui::die "$1 needs root: run it with sudo"; }

# Kubernetes 1.35+ refuses cgroup v1 by default (KEP-5573): k3s would not start.
sys::cgroup_v2() { [ "$(stat -fc %T /sys/fs/cgroup 2>/dev/null)" = cgroup2fs ]; }

sys::systemd() { [ -d /run/systemd/system ]; }

# sys::fetch URL DEST — HTTPS only, TLS 1.2 or later, failing on any HTTP error.
sys::fetch() {
  if sys::has curl; then
    sys::run curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$2" "$1"
  elif sys::has wget; then
    sys::run wget -q --https-only -O "$2" "$1"
  else
    ui::die "curl or wget is needed"
  fi
}

# sys::verify FILE SHA256 — stop unless the file is exactly what was expected.
sys::verify() {
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  local got
  got=$(sha256sum "$1" | cut -d' ' -f1)
  [ "$got" = "$2" ] || ui::die "$(basename "$1") is damaged or not the expected file (SHA-256 $got, expected $2)"
}

# sys::mask — stdin to stdout, any `password: …` hidden: the appliance writes its first
# administrator's password to its log once, and a log shown or kept here must not carry it.
sys::mask() { sed -E 's/([Pp]assword[[:space:]]*[:=][[:space:]]*)[^[:space:]]+/\1(hidden: `sudo netcorenoc password`)/'; }

sys::random() { head -c "${1:-32}" /dev/urandom | base64 | tr -d '/+=\n' | head -c "${2:-32}"; }
# A key file's line (ADR #553): 32 random bytes in base64, padded, as the appliance reads it — not
# sys::random, whose letters only are no base64 the appliance would take.
sys::key() { head -c 32 /dev/urandom | base64 | tr -d '\n'; printf '\n'; }

# sys::network CIDR — the network an address belongs to: 10.0.0.11/24 → 10.0.0.0/24.
sys::network() {
  local ip=${1%/*} bits=${1#*/} a b c d n mask
  [[ $1 =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+/[0-9]+$ ]] && [ "$bits" -le 32 ] || return 1
  IFS=. read -r a b c d <<<"$ip"
  n=$(((a << 24) | (b << 16) | (c << 8) | d))
  mask=$(((0xFFFFFFFF << (32 - bits)) & 0xFFFFFFFF))
  n=$((n & mask))
  printf '%d.%d.%d.%d/%d\n' $((n >> 24 & 255)) $((n >> 16 & 255)) $((n >> 8 & 255)) $((n & 255)) "$bits"
}

# The address the other machines will reach this host at: the source of its default route.
sys::primary_ip() {
  if sys::has ip; then
    ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1 || true
  else  # minimal systems: the first address hostname -I gives (inetutils, busybox), if any
    hostname -I 2>/dev/null | awk '{print $1}' || true
  fi
}
