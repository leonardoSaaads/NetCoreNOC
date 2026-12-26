#!/usr/bin/env bash
# Install an unpacked release on this host as a stranger would, and check what runs (ADR #569): the
# images its workflow published, by digest, none built here, answering over HTTPS at its version.
#
#   tools/release_try.sh FOLDER      FOLDER holds netcorenoc-VERSION-src.tar.gz, unpacked
#
# For a machine that is thrown away: the installer changes the host (docs/install.md). Docker
# Compose, no question asked. Used by release.yml, before a release is public and on pull requests.
set -euo pipefail

main() {
  local dir=${1:?the release, unpacked} version image postgres running
  version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$dir/src/netcorenoc/__init__.py")
  image=$(sed -n 's/^NETCORENOC_IMAGE=//p' "$dir/deploy/images.env")
  postgres=$(sed -n 's/^NETCORENOC_POSTGRES_IMAGE=//p' "$dir/deploy/images.env")
  echo "== $version: $image"
  local as_root=()
  [ "$(id -u)" -eq 0 ] || as_root=(sudo)
  "${as_root[@]}" bash "$dir/deploy/install/netcorenoc-install" \
    --mode compose --yes --debug --hostname noc.test --trap-port 1162

  for running in "netcorenoc $image" "netcorenoc-postgres $postgres" "netcorenoc-backup $postgres"; do
    [ "$(docker inspect --format '{{.Config.Image}}' "${running%% *}")" = "${running#* }" ] ||
      { echo "${running%% *} does not run ${running#* }" >&2; exit 1; }
  done
  [ -z "$(docker images -q netcorenoc:local)$(docker images -q netcorenoc-postgres:18.7)" ] ||
    { echo "an image was built here: a release must build none" >&2; exit 1; }
  [ "$(docker exec netcorenoc python -c 'import netcorenoc; print(netcorenoc.__version__)')" = "$version" ] ||
    { echo "the appliance is not $version" >&2; exit 1; }
  # The installer keeps tls/ to root.
  "${as_root[@]}" curl -fsS --noproxy '*' --cacert "$dir/tls/tls.crt" --resolve noc.test:8080:127.0.0.1 https://noc.test:8080/healthz
  echo
  docker exec netcorenoc python -m netcorenoc audit verify
  echo "== $version installed from its published images"
}

main "$@"
