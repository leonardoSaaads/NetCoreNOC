#!/bin/sh
# NetCoreNOC — install it on this host (ADR #547).
#
#   curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/install.sh | sh
#
# Run as yourself or as root (`... | sudo sh` — not `sudo curl ... | sh`, which makes only curl
# root): when the mode chosen changes the host, the installer asks to go on through sudo, doas or
# run0 before its next question (ADR #552). Linux: Debian, Ubuntu, Fedora, RHEL and its rebuilds,
# openSUSE, Alpine, Arch and NixOS; it says what any of them lacks, and how to add it.
#
# Read it first, as any script piped into a shell should be:
#   curl -fsSLO https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/install.sh
#   less install.sh && sh install.sh
#
# It fetches NetCoreNOC's source at one version, checks it, unpacks it in a folder of its own and
# starts the installer in it (deploy/install/netcorenoc-install), which asks how NetCoreNOC should
# run here — Docker Compose, k3s, an existing Kubernetes cluster, or a broker proxy — shows the plan
# and only then changes anything. Options go to that installer:  ... | sh -s -- --mode compose --yes
#
#   NETCORENOC_VERSION  a release (v0.31.0) or a commit; default: the latest release, else `main`
#   NETCORENOC_DIR      where the source goes (default /opt/netcorenoc as root, else ~/netcorenoc)
#
# A release is checked against the SHA256SUMS published with it and, where the GitHub CLI is signed
# in, against its signature: built by this repository's release workflow and nothing else (ADR #569).
# Its images are pulled, not built. Without a release, a branch is fetched at the commit it points
# to now, which is shown before anything runs, and its images are built here.
set -eu

REPO="leonardoSaaads/NetCoreNOC"
API="https://api.github.com/repos/$REPO"

say() { printf '\033[1m==>\033[0m %s\n' "$*"; }
die() { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }

fetch() {  # fetch URL DEST [ACCEPT]
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --proto '=https' --tlsv1.2 --retry 3 ${3:+-H "Accept: $3"} -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then
    wget -q --https-only ${3:+--header="Accept: $3"} -O "$2" "$1"
  else
    die "curl or wget is needed"
  fi
}

latest_release() {
  fetch "$API/releases/latest" "$1/release.json" 2>/dev/null || return 1
  sed -n 's/^ *"tag_name": *"\([^"]*\)".*/\1/p' "$1/release.json" | head -1
}

# Who built the archive (docs/install.md, "Verifying a release"). Only where `gh` is here and signed
# in: an archive it does not vouch for is refused, and so is one it could not check (its own message
# is shown, and says which); without it, what to run elsewhere is said.
attested() {
  if command -v gh >/dev/null 2>&1 && gh auth token >/dev/null 2>&1; then
    gh attestation verify "$1" --repo "$REPO" --signer-workflow "$REPO/.github/workflows/release.yml" >/dev/null ||
      die "the download's signature is not confirmed: it was not signed by $REPO's release workflow (do not use it), or this host cannot reach GitHub's and sigstore.dev's servers to check it. Which: gh's message above, docs/troubleshoot.md"
    say "checked: built and signed by $REPO's release workflow"
  else
    say "who built it: gh attestation verify $2 --repo $REPO  (docs/install.md)"
  fi
}

# The command that adds a package on this distribution (from /etc/os-release).
add_cmd() {
  # shellcheck disable=SC1091  # the system's own file, read for two values
  family=$( (. /etc/os-release 2>/dev/null && printf '%s %s' "${ID:-}" "${ID_LIKE:-}") || true)
  case " $family " in
    *" nixos "*) printf 'add pkgs.%s to environment.systemPackages (configuration.nix)' "$1" ;;
    *" alpine "*) printf 'apk add %s' "$1" ;;
    *" arch "*) printf 'sudo pacman -S %s' "$1" ;;
    *" suse "* | *" opensuse "*) printf 'sudo zypper install %s' "$1" ;;
    *" fedora "* | *" rhel "* | *" centos "*) printf 'sudo dnf install %s' "$1" ;;
    *" debian "* | *" ubuntu "*) printf 'sudo apt install %s' "$1" ;;
    *) printf 'install %s' "$1" ;;
  esac
}

main() {
  [ "$(uname -s)" = Linux ] || die "this installer is for Linux (Windows: docs/install.md)"
  for tool in tar gzip sha256sum bash; do
    command -v "$tool" >/dev/null 2>&1 || die "$tool is needed: $(add_cmd "$tool")"
  done
  if [ "$(id -u)" -eq 0 ]; then dir=${NETCORENOC_DIR:-/opt/netcorenoc}; else dir=${NETCORENOC_DIR:-$HOME/netcorenoc}; fi
  command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || die "curl or wget is needed: $(add_cmd curl)"
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  version=${NETCORENOC_VERSION:-}
  [ -n "$version" ] || version=$(latest_release "$work" || true)
  case $version in
    v[0-9]*.[0-9]*.[0-9]*)
      say "NetCoreNOC $version (a release)"
      asset="netcorenoc-${version#v}-src.tar.gz"
      fetch "https://github.com/$REPO/releases/download/$version/$asset" "$work/src.tar.gz"
      fetch "https://github.com/$REPO/releases/download/$version/SHA256SUMS" "$work/SHA256SUMS"
      want=$(sed -n "s/^\([0-9a-f]\{64\}\)  $asset\$/\1/p" "$work/SHA256SUMS")
      got=$(sha256sum "$work/src.tar.gz" | cut -d' ' -f1)
      [ -n "$want" ] && [ "$got" = "$want" ] || die "the download does not match its SHA256SUMS: do not use it"
      say "checked: SHA-256 $got"
      attested "$work/src.tar.gz" "$asset"
      ;;
    *)
      ref=${version:-main}
      commit=$(fetch "$API/commits/$ref" /dev/stdout application/vnd.github.sha) || die "no such version: $ref"
      case $commit in *[!0-9a-f]* | "") die "no such version: $ref" ;; esac
      say "NetCoreNOC at commit $commit ($ref; not a release: no published checksum)"
      fetch "https://codeload.github.com/$REPO/tar.gz/$commit" "$work/src.tar.gz"
      version=$commit
      ;;
  esac

  if [ -d "$dir" ] && [ -n "$(ls -A "$dir" 2>/dev/null)" ] && [ ! -f "$dir/.netcorenoc-version" ]; then
    die "$dir is not empty and not a NetCoreNOC folder: set NETCORENOC_DIR to another"
  fi
  mkdir -p "$dir"
  # Over the previous version: its settings (.env, docker-compose.override.yml, secrets/, tls/)
  # are not in the archive, so they stay. A commit's source has no published images: those of the
  # release it replaces must not be taken for its own.
  rm -f "$dir/deploy/images.env"
  tar -xzf "$work/src.tar.gz" -C "$dir" --strip-components=1 --no-same-owner
  printf '%s\n' "$version" >"$dir/.netcorenoc-version"
  say "unpacked in $dir"
  rm -rf "$work"  # `exec` below ends this shell without its EXIT trap
  # No terminal at all (cloud-init, `ssh host command`): /dev/tty is there and does not open.
  if [ -t 0 ] || ! (: </dev/tty) 2>/dev/null; then
    exec bash "$dir/deploy/install/netcorenoc-install" --dir "$dir" "$@"
  fi
  # Piped into sh: questions come from the terminal (the installer reads /dev/tty), not stdin.
  exec bash "$dir/deploy/install/netcorenoc-install" --dir "$dir" "$@" </dev/tty
}

main "$@"
