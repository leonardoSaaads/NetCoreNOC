#!/usr/bin/env bash
# A whole release on this machine, for its processor alone, with a registry that ends with it
# (ADR #569): the images built and pushed, the chart and the archives made, and the archive
# installed as a stranger would. What it cannot rehearse is GitHub's: the signatures and ghcr.io.
#
#   tools/release_rehearse.sh        needs Docker with buildx, git, Helm and Python 3.11 or newer
#
# The commit checked out is what is released. release.yml runs it on a pull request that changes
# what a release is made of. The installer changes this host: use a machine that is thrown away.
set -euo pipefail

REGISTRY_IMAGE=registry:3@sha256:b16f50434f3fc0f545c4b340b166b0d80f229c027859729bff1407396d006586
PORT=${REHEARSE_PORT:-5055}

main() {
  local root work registry=127.0.0.1:$PORT/rehearsal version image postgres
  root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
  work=$(mktemp -d)
  version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$root/src/netcorenoc/__init__.py")
  python3 "$root/tools/release_check.py" --tag "v$version"
  docker start netcorenoc-rehearsal >/dev/null 2>&1 ||
    docker run -d --name netcorenoc-rehearsal -p "127.0.0.1:$PORT:5000" "$REGISTRY_IMAGE" >/dev/null

  postgres=$("$root/tools/release_image.sh" netcorenoc-postgres "$registry" "$version")
  image=$("$root/tools/release_image.sh" netcorenoc "$registry" "$version")
  image=$("$root/tools/release_index.sh" netcorenoc "$registry" "$version" "$work/dist" "$image")
  postgres=$("$root/tools/release_index.sh" netcorenoc-postgres "$registry" "$version" "$work/dist" "$postgres")
  python3 "$root/tools/release_build.py" --out "$work/dist" \
    --image "$registry/netcorenoc:$version@$image" \
    --postgres-image "$registry/netcorenoc-postgres:$version@$postgres"
  helm push --plain-http "$work/dist/netcorenoc-$version.tgz" "oci://$registry/charts"
  helm template netcorenoc "$work/dist/netcorenoc-$version.tgz" --kube-version 1.37.0 \
    --set keys.existingSecret=k --set gateway.internal.hostname=noc.test \
    --set database.cnpg.appRole.passwordSecret=p --set database.cnpg.backup.enabled=false | grep -F "image: $registry/netcorenoc@$image"

  (cd "$work/dist" && sha256sum --check --strict SHA256SUMS)
  mkdir "$work/release"
  tar -xzf "$work/dist/netcorenoc-$version-src.tar.gz" -C "$work/release" --strip-components=1
  "$root/tools/release_try.sh" "$work/release"
  echo "== rehearsed: $work/dist"
}

main "$@"
