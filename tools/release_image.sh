#!/usr/bin/env bash
# Build one of the release's images for this machine's processor and push it by digest (ADR #569).
#
#   tools/release_image.sh netcorenoc|netcorenoc-postgres REGISTRY VERSION
#
# Prints the digest, and nothing else, on standard output. No tag is made here: release.yml names
# the digests of every processor together, once all of them are built (`docker buildx imagetools`).
# With it go BuildKit's own provenance and an SBOM (SPDX). BuildKit and the SBOM scanner are pinned,
# as everything a release is built with.
#
# Beside the workflow it is run by hand against a local registry: docs/release.md.
set -euo pipefail

BUILDKIT=moby/buildkit:v0.35.2@sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c
SBOM_SCANNER=docker/buildkit-syft-scanner:stable-1@sha256:a190379321cf51fba8c284a1834555b55e7bf58d577d574db23370461defc430
BUILDER=netcorenoc-release

main() {
  local name=${1:?the image: netcorenoc or netcorenoc-postgres} registry=${2:?the registry} version=${3:?the version}
  local root context metadata
  root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
  case $name in
    netcorenoc) context=$root ;;
    netcorenoc-postgres) context=$root/deploy/postgres ;;
    *) echo "no such image: $name" >&2 && exit 2 ;;
  esac
  docker buildx inspect "$BUILDER" >/dev/null 2>&1 ||
    docker buildx create --name "$BUILDER" --driver docker-container \
      --driver-opt "image=$BUILDKIT" --driver-opt network=host >&2
  metadata=$(mktemp)
  # shellcheck disable=SC2064  # expanded now: `metadata` is gone when the trap runs
  trap "rm -f '$metadata'" EXIT
  # shellcheck disable=SC2086  # RELEASE_BUILD_ARGS is a list of flags
  docker buildx build --builder "$BUILDER" "$context" \
    --label "org.opencontainers.image.version=$version" \
    --label "org.opencontainers.image.revision=$(git -C "$root" rev-parse HEAD)" \
    --attest "type=sbom,generator=$SBOM_SCANNER" --attest type=provenance,mode=max \
    --output "type=image,name=$registry/$name,push-by-digest=true,name-canonical=true,push=true" \
    --metadata-file "$metadata" ${RELEASE_BUILD_ARGS:-} >&2
  sed -n 's/^ *"containerimage.digest": "\(sha256:[0-9a-f]\{64\}\)".*/\1/p' "$metadata"
}

main "$@"
