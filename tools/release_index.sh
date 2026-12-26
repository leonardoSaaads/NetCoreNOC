#!/usr/bin/env bash
# Name one of the release's images over every processor it was built for (ADR #569), and write each
# one's SBOM, which BuildKit put beside it in the registry, as a file.
#
#   tools/release_index.sh netcorenoc|netcorenoc-postgres REGISTRY VERSION OUT DIGEST...
#
# DIGEST... is what release_image.sh printed on each processor. Prints the digest people install by,
# and nothing else, on standard output; the SBOMs are OUT/NAME-VERSION-PROCESSOR.spdx.json. Run
# again with the same digests it changes nothing.
set -euo pipefail

SOURCE=https://github.com/leonardoSaaads/NetCoreNOC

main() {
  local name=${1:?the image} registry=${2:?the registry} version=${3:?the version} out=${4:?a folder}
  shift 4
  local digest arch refs=()
  [ $# -gt 0 ] || { echo "no digest given" >&2; exit 2; }
  mkdir -p "$out"
  for digest in "$@"; do
    refs+=("$registry/$name@$digest")
    arch=$(docker buildx imagetools inspect "$registry/$name@$digest" --format '{{.Image.Architecture}}')
    docker buildx imagetools inspect "$registry/$name@$digest" --format '{{json .SBOM.SPDX}}' \
      >"$out/$name-$version-$arch.spdx.json"
    grep -q '"spdxVersion"' "$out/$name-$version-$arch.spdx.json" || { echo "$name@$digest has no SBOM" >&2; exit 1; }
  done
  docker buildx imagetools create --tag "$registry/$name:$version" \
    --annotation "index:org.opencontainers.image.source=$SOURCE" \
    --annotation "index:org.opencontainers.image.version=$version" \
    --annotation "index:org.opencontainers.image.description=NetCoreNOC: ${name}. Check who built it: docs/install.md" \
    "${refs[@]}" >&2
  docker buildx imagetools inspect "$registry/$name:$version" --format '{{.Manifest.Digest}}'
}

main "$@"
