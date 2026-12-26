# 166. The harness's Node requirement is a rule, not a pinned version

Release: v0.12.0

- **Decision**: a floor, with the reference target being *the Active LTS line at the time of the
  release*. (v0.12.0)
- **Reason**: three runtimes must all work — CI, the flake's dev shell, and a maintainer's machine —
  and #99 recorded the failure mode of writing a test against whatever the build container happened
  to have. A harness pinned to an exact version is one the build environment cannot run, and its
  failure would be a **skip**, the most dangerous outcome available to this release.
