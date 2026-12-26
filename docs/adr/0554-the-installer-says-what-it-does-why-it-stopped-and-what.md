# 554. The installer says what it does, why it stopped, and what comes next; it sizes the host for two years

Release: v0.31.0

- **Context**: the owner's k3s install of 0.30.0 succeeded, and its log showed what a person new to
  Docker and Kubernetes meets next. Every command's output scrolled past; `curl https://…` failed
  with "unable to get local issuer certificate", unexplained; the documented `kubectl logs -l … |
  grep bootstrap` found nothing (a label selector prints 10 lines); the chart's notes spoke of a
  standby that one replica does not have and of a load balancer the traps do not use. The owner
  asked for two ways to watch the install — one step a line, as `docker compose up` shows, with
  the probable cause of a failure, and a debug mode with everything — for first steps after Done,
  for the host to be sized for two years from the number of devices (Zabbix's table for
  comparison), for settings at install time, and for tests on Ubuntu and Debian servers. Decided
  with the owner: a helper command plus a guide (as `gitlab-ctl` and GitLab's "Steps after
  installing"); below the advice, warn and go on.
- **Decision**:
  - **Output** (`lib/ui.sh`): standard by default, one line a step with a spinner and its time,
    every command's output in `/var/log/netcorenoc/install-*.log` (0600, ten kept); `--debug` or
    `NETCORENOC_DEBUG=1` streams everything with each command and the step's clock, and crosses
    sudo as a flag. A failure prints the probable cause and what to do (`lib/diagnose.sh`: the
    failed step's output read against known causes — specific ones first, then the appliance's own
    last error, JSON or plain or a traceback's exception, then symptoms), the step's last lines and
    the log; when nothing matches, it says to run again with `--debug` (npm prints its debug log's
    path on failure; kubeadm suggests `--v=5`). What a container or a pod logged is shown with the
    first administrator's password masked.
  - **After Done** (`lib/finish.sh`, `netcorenoc-ctl`): `/etc/netcorenoc/install.conf` (data, read
    never sourced) and `netcorenoc` in `/usr/local/bin`: `status` (and `/healthz` asked as a browser
    would, certificate checked), `logs`, `password`, `ca [--install]`, `keys DIR`, `doctor`,
    `restart`, `url`, each printing the command it runs. Done lists the console, the sign-in, the
    certificate to trust, where traps go (SNMPv3 advised), the key files, the log and
    `docs/first-steps.md`, which explains each line and every hop's protection (NSA's 2026 SNMP
    guidance, CISA TA17-156A).
  - **Sizing** (`lib/sizing.sh`): `--devices N` (100 by default) picks a step — 50, 500, 2 000,
    10 000 devices; beyond, Kubernetes on three nodes — from measured figures (`tools/db_bench.py`:
    203.6 traps/s worst case, 4.2 CPU-s and about 3 KB a trap) and stated assumptions (200 traps a
    device a day, 7 days kept, 14 days of backups, 30 % spare). The host's CPUs, memory, disk, the
    disk's synchronous write time and NTP are checked against it and a shortfall is a warning.
    Compose's limits and the chart's database volumes follow the step; `net.core.rmem_max` is raised
    to the 32 MiB the trap socket asks for; containers' logs rotate (Docker's `local` driver).
  - **Settings** (`lib/settings.sh`): `--env NAME=VALUE` and an advanced step for fourteen settings
    the installer does not decide itself, each checked (addresses, numbers, ranges, the KPI pair)
    before anything is done; a secret, a port, a path or a role is refused. Kept in
    `settings.env`; Compose's override and the chart's values carry them. k3s's pod network is the
    trusted proxies' default.
  - Tests on lab hosts found and fixed: Docker Hub's "429 Too Many Requests" unrecognised; a
    failure reported twice (the EXIT trap's status re-entered the ERR trap); "the containers did
    not come up" said of a build that made none; Debian 13 told to install `docker-compose-v2`
    (Ubuntu's name; Debian's is `docker-compose`); a corrupt certificate kept, which stopped the
    appliance at its next start after an install that said Done (now checked, made anew, and its
    container recreated); terminal codes in `netcorenoc password`; `sysctl` exiting 0 on a refusal.
- **Consequences**: on Ubuntu 24.04 (Compose and k3s) and Debian 13 (Compose, started by an
  ordinary user through sudo) the installer ran to Done, a rerun kept the settings and changed
  nothing else, and each failure met on the way — Docker Hub's limit, a mirror the proxy refused,
  a certificate made unusable on purpose — was named by its probable cause. In the lab the
  appliance's image was laid over a prebuilt one (the sandbox's proxy forwards no plain HTTP, which
  Debian's mirror uses inside the build). Tests: `tests/repo/test_installer.py` (the causes, both
  modes and their log, the masked password, `--debug` through sudo, the helper, sizing, settings).
