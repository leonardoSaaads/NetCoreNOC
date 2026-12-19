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
  "$@"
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

sys::random() { head -c "${1:-32}" /dev/urandom | base64 | tr -d '/+=\n' | head -c "${2:-32}"; }

# The address the other machines will reach this host at: the source of its default route.
sys::primary_ip() {
  if sys::has ip; then
    ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1 || true
  else  # minimal systems: the first address hostname -I gives (inetutils, busybox), if any
    hostname -I 2>/dev/null | awk '{print $1}' || true
  fi
}
