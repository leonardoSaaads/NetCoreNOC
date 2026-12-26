# 333. The lab runs without Docker too, and that is the path v0.17.0 could execute

Release: v0.17.0

- **Decision**: `testbed/run_local.py` brings up the appliance and both agents on loopback aliases,
  and is a first-class entry point rather than a fallback. `make lab`, `make lab-demo`.
- **Reason**: two, and the second is the honest one. It is the faster loop — the console is static ES
  modules and the appliance is one process, so a lab needing an image rebuild to change a trap offset
  is a lab people stop using. And **it is the only path this release could run**: the build environment
  had a working Docker daemon and no reachable registry (`registry-1.docker.io` answers 403 to the
  egress proxy, an organisation policy denial), so no base image could be pulled and `docker compose
  up` was never executed.
- **What that means for the claims**: every measured number about the lab came from `run_local.py`.
  The compose file is written and `docker compose config` validates it; it is **not proven**, and
  `testbed/README.md` §"What was actually run" and the compose preamble both say so. Part VIII
  resolves an unrun testbed to *"it does not work"*, and the honest report is which half was run.
- **Trade-off accepted**: two entry points to keep working. They share the agent, the scenario loader
  and the control file — only the address source and the collector host differ, which is why `--address`
  exists.
- **Measured**: `/healthz` in **1.0 s** from a clean state; three cut/repair cycles in **112 s**;
  25 of 25 alarms cleared; one situation of 24 members named `Storm -> 127.0.0.2 and 1 more`.
