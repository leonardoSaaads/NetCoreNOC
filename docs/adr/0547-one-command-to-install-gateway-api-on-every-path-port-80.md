# 547. One command to install; Gateway API on every path, port 80 a redirect; k3s

Release: v0.31.0

- **Context**: the owner asked for an installer in the manner of Ollama's, rustup's or Claude
  Code's — one line, then choices: Compose or Kubernetes, a managed PostgreSQL such as Supabase,
  S3 for backups, a minimal k3s, a VPS with TLS and Cloudflare, the broker proxy — modular, not a
  script of thousands of lines. And to drop nginx for Gateway API, the community Ingress NGINX
  controller having been retired in March 2026. NetCoreNOC never used nginx: the chart serves the
  console through Gateway API (Envoy Gateway). The nginx lines the owner saw were **k3d's own load
  balancer** forwarding port 80, which no listener served.
- **Decision**:
  1. **`install.sh`** (repository root, POSIX `sh`): everything inside `main`, called on the last
     line, so a download cut short runs nothing; HTTPS with TLS 1.2+ only; the version is
     `NETCORENOC_VERSION`, else the latest release — checked against its `SHA256SUMS` — else the
     commit `main` points to; unpacked in `/opt/netcorenoc` (or `~/netcorenoc`), refusing a folder
     that is not a NetCoreNOC one, then `deploy/install/netcorenoc-install`.
  2. **`deploy/install/`**: the flow (`netcorenoc-install`: mode, the questions it needs, the
     plan, the confirmation, the work) and one module per concern (`lib/ui.sh`, `sys.sh`,
     `versions.sh`, `database.sh`, `backup.sh`, `exposure.sh`, `compose.sh`, `kubernetes.sh`,
     `k3s.sh`, `proxy.sh`). Modes: `compose`, `k3s`, `kubernetes`, `proxy`. Questions read the
     terminal (`/dev/tty`), so they work under `curl | sh`; `--yes` takes the defaults and every
     question has a flag; `--dry-run` prints every command and file and changes nothing. Secrets are
     typed or read from files, never flag values, written under `umask 077`, never printed. The
     chart still generates no secret: the installer makes them, as an operator would. Every version
     is pinned in `versions.sh`; the Compose options' images by tag and digest.
  3. **Port 80 answers a redirect** (`templates/gateway.yaml`): `gateway.<way>.httpRedirect` adds
     a listener on 80 whose only route returns `301` to HTTPS (and lets cert-manager's HTTP-01
     solver attach); on by default for the internal way in, off for the external. The
     ClientTrafficPolicy targets the HTTPS listener alone.
  4. **k3s**: Traefik and k3s's own Gateway API CRDs off (`--disable=traefik
     --disable=gateway-api-crd`: k3s v1.37 ships CRDs v1.7.0, which Envoy Gateway v1.9.0's install
     refuses), Envoy Gateway in, one instance of each, and traps through the broker proxy, because
     ServiceLB rewrites the source (ADR #546). The k3d lab (`deploy/helm/lab/k3d.yaml`) is that
     shape on three servers.
  5. **Releases** publish the source archive, `install.sh` and `SHA256SUMS`
     (`.github/workflows/release.yml`).
- **Rejected**: one large script (unreadable, untestable by part); secrets in flags (they reach the
  shell history and `ps`); a different Gateway API implementation per path, such as k3s's Traefik
  (two to test, and the chart's ClientTrafficPolicy is Envoy Gateway's); F5's NGINX Gateway Fabric
  or another as the default (any conformant implementation serves the chart; the lab tests one);
  generating the key files in the chart (ADR #542).
- **Consequences**: `install.sh`, `deploy/install/` (new); `deploy/helm/netcorenoc/templates/gateway.yaml`,
  `values.yaml`, `values.schema.json`; `deploy/helm/lab/k3d.yaml`, `values-k3d.yaml` (new);
  `.github/workflows/release.yml`; `.gitignore`; `pyproject.toml` (`shellcheck-py`, dev);
  `README.md`, `docs/install.md`, `troubleshoot.md`, `configure.md`. Tests:
  `tests/repo/test_installer.py` (shellcheck on every file; a dry run of each mode writes nothing
  and never prints a secret).
- **Verified**: a Compose install by the installer on this host, healthy over HTTPS; on k3d,
  `http://…:8080/` → 301 → 200 over HTTPS on every node, and the drills in the lab's README: a
  server killed (console back in about 10 s), the primary's server killed (28 s), all three killed
  for 61 s (back in 109 s); 4 500 traps sent through the proxy, 4 500 counted.
- **Sources** (December 2026): Kubernetes, [Ingress NGINX retirement](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/);
  CNCF, [Ingress NGINX retirement: experience from end users](https://www.cncf.io/blog/2026/04/02/ingress-nginx-retirement-experience-from-end-users/);
  [Gateway API v1.6](https://kubernetes.io/blog/2026/08/03/gateway-api-v1-6-release/);
  [Envoy Gateway v1.9](https://gateway.envoyproxy.io/news/releases/v1.9/);
  k3s, [Networking services](https://docs.k3s.io/networking/networking-services) (ServiceLB);
  [curl | bash invocation practices](https://pforret.github.io/curlpipebash/best-practices/invocation);
  [The curl | sh install line is a supply-chain decision](https://dstreefkerk.github.io/2026-06-the-curl-sh-install-line-is-a-supply-chain-decision/);
  the installers of [Ollama](https://ollama.com/install.sh) and [uv](https://astral.sh/uv/install.sh).
