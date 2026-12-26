# 174. The framework is vendored as two assets, not one

Release: v0.13.0

- **Decision**: two upstream files, each with its version in the filename and its own digest.
  (v0.13.0)
- **Reason**: a combined bundle is two packages at versions the filename cannot state — the
  standalone build pins a renderer four years older than its own version number. A locally-built
  bundle matches no upstream release, so the checksum would pin only *our* build.
