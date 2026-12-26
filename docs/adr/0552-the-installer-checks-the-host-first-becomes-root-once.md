# 552. The installer checks the host first, becomes root once, and speaks each distribution

Release: v0.31.0

- **Context**: the owner's runs on NixOS: `sudo curl … | sh` made only curl root, so the installer
  ran as the owner, asked every question and only then said "k3s needs root"; the proxy's address
  typed as `http://127.0.0.1:8080` became `https://http://127.0.0.1:8080`. Nothing checked what
  the host had, and nothing knew NixOS, Alpine or a firewall. A 2 MB wheel of shellcheck had been
  committed in `deploy/install` by mistake.
- **Decision**: right after the mode, a mode that changes the host (Compose, k3s, a proxy) starts
  the installer again as root through **sudo, doas or run0** — the order Tailscale's installer
  tries them — with the flags given, before another question; a cluster's mode stays the user's
  (their kubeconfig). Then `host::preflight` (`deploy/install/lib/host.sh`) checks what the mode
  needs, from `/etc/os-release`'s ID and ID_LIKE — Debian and Ubuntu, Fedora and RHEL with its
  rebuilds, openSUSE, Alpine (OpenRC, busybox), Arch, NixOS — and says each lack with the command
  that fixes it there; NixOS gets the configuration to add (`virtualisation.docker`,
  `services.k3s`), never an imperative install. It checks cgroup v2, a service manager (k3s takes
  systemd or OpenRC), ports from `/proc/net` (minimal systems have no `ss`), memory and disk, the
  firewall (k3s's documented rules for firewalld and ufw), SELinux (the files mounted into
  containers are labelled `container_file_t`) and a local Ollama (ADR #550). `--check` runs the
  checks alone. The proxy's address follows the proxy's own rule (https://, http:// for this host
  only, a bare IPv6 address bracketed) and is tried before anything is installed: a certificate
  this host does not trust asks for the CA, pointing at the Compose appliance's own when it is
  here. The wheel is gone, and a test keeps the folder text-only.
- **Consequences**: verified in containers of Ubuntu 24.04, Debian 13, Fedora 45, AlmaLinux 10.3,
  Rocky 10.3, openSUSE Leap 15.6, Arch and Alpine 3.25, and with a NixOS os-release; the k3s and
  proxy paths need a real systemd host, which containers are not. Tests:
  `tests/repo/test_installer.py` (the proxy's address, the escalation, NixOS's words, text only).
