# 569. A release publishes signed images and a chart, and the installer pulls them by digest

Release: v0.31.0

- **Context**: every installation built its images on the server: minutes of CPU, access to Debian,
  Alpine and PyPI, a different build on every host, and nothing to verify. F74 recorded that no
  version had ever been published. A company's intake asks for an SBOM, a signature and a provenance.
- **Decision**: a `v*` tag builds the appliance's and PostgreSQL's images, amd64 and arm64, each on a
  runner of its own processor, and publishes them with the Helm chart on `ghcr.io/leonardosaaads`.
  The chart's values and the source archive (`deploy/images.env`) carry the digests, so Compose, k3s
  and Kubernetes run the images that release built. A commit that is not a release is built from its
  source, as before; `--build` does it for a release too.
- **Signed how**: GitHub's artifact attestations — a Sigstore certificate naming the workflow, the
  repository and the commit, issued to the run — over both images, the chart and `SHA256SUMS`, checked
  with `gh attestation verify`. No key exists to keep, rotate or lose. BuildKit adds an SBOM (SPDX)
  and its provenance to each image; the SBOMs are also files of the release.
- **Nothing public until it works**: the tag must be the version every file declares, on `main`, with
  the seven checks passed on that commit. Before the GitHub Release exists, a machine with nothing
  installs it from its archive with no account, on both processors. That job also finds a package
  still private, which `ghcr.io` makes each one at its first push and only its owner can change.
- **Rehearsed**: `tools/release_rehearse.sh` runs the same scripts against a local registry, on every
  pull request that changes what a release is made of.
- **No `latest`**: a tag that moves is an upgrade nobody asked for, across a database migration.
- **Least privilege**: the workflow reads; each job adds what it writes. The one that runs the
  release has no permission, and the one that publishes runs nothing of it.
- **Rejected**: signing with a `cosign` key (a secret to guard, for the same answer), QEMU for arm64
  (slower, and it would test an emulator), a proxy image (the appliance serves its own, #562), PyPI
  (nobody installs the appliance with `pip`; the wheel is on the release).
- **Later**: an offline bundle, for a site with no way out to `ghcr.io`.
