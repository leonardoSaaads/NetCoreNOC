# The installer

`install.sh` (at the repository's root) fetches one version of NetCoreNOC and checks it;
`netcorenoc-install` here asks how it should run, prints the plan, and does it (ADR #547).

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/install.sh | sh
```

| File | What it does |
|---|---|
| `../../install.sh` | POSIX `sh`. Resolves the version (the latest release, else the commit `main` points to), downloads it over HTTPS (TLS 1.2+), checks a release against its `SHA256SUMS`, unpacks it in `/opt/netcorenoc` (or `~/netcorenoc`) over the previous version — keeping the settings beside it — and starts `netcorenoc-install`. Everything runs inside `main`, called on the last line, so a download cut short runs nothing |
| `netcorenoc-install` | The flow: the mode, the questions that mode needs, the plan, the confirmation, the work. Flags answer every question (`--help`) |
| `lib/ui.sh` | Questions read from the terminal (`/dev/tty`), so they work under `curl … \| sh`; defaults under `--yes`; secrets typed without echo or read from a file, never from a flag's value. ADR #554: one line a step (a spinner, its time) with every command's output in `/var/log/netcorenoc/install-*.log`, or `--debug` for everything; a failure's probable cause, its last lines and the log |
| `lib/sys.sh` | The host (Linux, amd64/arm64, root, cgroup v2, systemd) and the only two ways it is changed — `sys::run` and `sys::write` — which `--dry-run` turns into printing; `sys::stopped`, the error trap's report: the step's file and line, the command, its exit status (ADR #553) |
| `lib/host.sh` | ADR #552: the distribution (`/etc/os-release`), root once through `sudo`, `doas` or `run0` right after the mode, and the checks the mode needs — each lack with the command for this distribution, or NixOS's configuration; ports read from `/proc/net`, the firewall, SELinux, a local Ollama. `--check` runs them alone |
| `lib/versions.sh` | Every version installed, pinned: the ones the lab and CI were tested with |
| `lib/release.sh` | ADR #569: a release's own images, by digest, from `deploy/images.env` in its archive: pulled, not built; `--build` builds them here all the same |
| `lib/database.sh` | Its own PostgreSQL, or a managed one (Supabase, RDS, Cloud SQL, Neon): its URL without the password, the password in a file, and its CA. On Kubernetes the appliance runs as a role of its own, which the migration makes (ADR #576) |
| `lib/backup.sh` | Backups on this host, or to S3-compatible storage (AWS S3, Cloudflare R2, Backblaze B2, MinIO) |
| `lib/exposure.sh` | How people reach the console: Compose — a certificate made here, your own, or a Cloudflare Tunnel; Kubernetes — the cluster's own CA, Let's Encrypt over HTTP-01, or Let's Encrypt through Cloudflare DNS |
| `lib/compose.sh` | Docker Compose: writes `.env` and `docker-compose.override.yml` beside the unchanged `docker-compose.yml`, the secrets in `secrets/` (0700), then `docker compose up` |
| `lib/k3s.sh` | k3s (one node): Traefik and k3s's Gateway API CRDs off, Envoy Gateway in; Helm checked against its SHA-256; the node waited for until it registers, then until Ready; the release's image, or one built here from the source and handed to k3s |
| `lib/kubernetes.sh` | A cluster: Envoy Gateway, cert-manager, CloudNativePG (and its Barman Cloud plugin for S3), a GatewayClass and the certificate issuer, the namespace (Pod Security `restricted`) and its Secrets — made here, never by the chart — then the chart. ADR #553: on k3s, sized to what a small node allocates; a release an earlier attempt left settled first; what did not come up shown |
| `lib/proxy.sh` | A broker proxy: the appliance's own `/proxy/install.sh`, which checks the proxy against the SHA-256 the appliance publishes |
| `lib/diagnose.sh` | ADR #554: the probable cause of a failure and what to do, read from the failed step's output — specific causes first, then the appliance's own last error, then symptoms |
| `lib/sizing.sh` | ADR #554: `--devices N`, a step of [the sizing table](../../docs/install.md#sizing), the host against it (CPUs, memory, disk, the disk's synchronous write time, NTP) — a shortfall is a warning; Compose's limits and the database's volumes for the step |
| `lib/settings.sh` | ADR #554: `--env NAME=VALUE` and the advanced settings step, each checked (never a secret, a port or a path), kept in `settings.env`, written into Compose's override or the chart's values |
| `lib/finish.sh` | ADR #554: `install.conf` (what was installed), `netcorenoc` in `/usr/local/bin`, and the first steps printed after Done |
| `netcorenoc-ctl` | `netcorenoc`: `status`, `logs`, `password`, `ca [--install]`, `keys DIR`, `doctor`, `restart`, `url` — each printing the `docker`, `kubectl` or `systemctl` command it runs ([first steps](../../docs/first-steps.md)) |

## Unattended

```sh
# Compose on a LAN, the bundled PostgreSQL, traps on 1162:
sudo deploy/install/netcorenoc-install --yes --mode compose --hostname noc.lan --trap-port 1162

# Compose with Supabase and a Cloudflare Tunnel (secrets come from files, never flags):
sudo deploy/install/netcorenoc-install --yes --mode compose --db managed \
  --db-url 'postgresql://postgres.<ref>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require' \
  --db-password-file /root/db.pw --exposure tunnel --hostname noc.example.com \
  --cf-tunnel-token-file /root/tunnel.token

# k3s with Supabase, the database's identity checked (its CA: Database → Settings → SSL):
sudo deploy/install/netcorenoc-install --yes --mode k3s --db managed --hostname noc.example.com \
  --db-url 'postgresql://postgres.<ref>@aws-0-<region>.pooler.supabase.com:5432/postgres' \
  --db-password-file /root/db.pw --db-ca-file /root/prod-ca-2021.crt

# A cluster, backups to Cloudflare R2, Let's Encrypt through Cloudflare DNS:
deploy/install/netcorenoc-install --yes --mode kubernetes --backup s3 --s3-bucket noc-backups \
  --s3-endpoint https://<account>.r2.cloudflarestorage.com --s3-key-id-file key-id --s3-secret-file key \
  --exposure cloudflare --hostname noc.example.com --email ops@example.com \
  --allowed 203.0.113.0/24 --cf-api-token-file cf.token --image registry.example.com/noc/netcorenoc:0.34.0
```

`--dry-run` prints every command and every file (a secret file's name, never its content).
Running it again with other answers changes the settings; the database, its passwords and the key
files already there are kept.

## Why each choice is what it is

* **Traps keep the device's address.** k3s's ServiceLB (and k3d's load balancer) rewrite a trap's
  source, so every device would look like one: on k3s the traps take the broker proxy, which
  records each device's address before any NAT; on a cluster, a LoadBalancer with
  `externalTrafficPolicy: Local` (MetalLB, a cloud NLB) keeps it. Settings → Availability warns
  when traps arrive from the platform's own addresses (ADR #546).
* **Gateway API, not Ingress.** The community Ingress NGINX controller was retired in March 2026;
  the console is served through Gateway API by Envoy Gateway, with port 80 answering only a redirect
  to HTTPS (and Let's Encrypt's HTTP-01 challenge, when chosen).
* **No secret generated by the chart, none in a flag, none printed.** The installer makes the key
  files and passwords with `/dev/urandom` into Secrets (or files only root reads) and says where to
  keep a copy of the key files apart from the database.
