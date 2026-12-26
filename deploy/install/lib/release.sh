# shellcheck shell=bash
# The release's own images (ADR #569). A release's source archive carries `deploy/images.env`, the
# images its workflow built, tested and signed, by digest: they are pulled, and nothing is built
# here. A commit that is not a release has no such file, and `--build` ignores it: the images are
# built on this host, from the source beside this file.

IMAGE_SOURCE=https://github.com/leonardoSaaads/NetCoreNOC

# release::image NAME — the published image for NAME (NETCORENOC_IMAGE, NETCORENOC_POSTGRES_IMAGE),
# by digest, or nothing. The file is read, never sourced.
release::image() {
  local file=${CFG[source]}/deploy/images.env
  [ "${CFG[build]:-}" != --build ] && [ -r "$file" ] || return 0
  sed -n "s|^$1=\([a-z0-9][a-zA-Z0-9._:/-]*@sha256:[0-9a-f]\{64\}\)\$|\1|p" "$file" | head -1
}

release::published() { [ -n "$(release::image NETCORENOC_IMAGE)" ]; }

# release::prune — the images an upgrade left behind: ours (their label says so), and used by no
# container. Two years of upgrades would keep every one of them (ADR #554).
release::prune() { sys::run docker image prune -a -f --filter "label=org.opencontainers.image.source=$IMAGE_SOURCE"; }
