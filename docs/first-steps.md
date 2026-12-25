# First steps after installing

The installer ended with **Done** and a short list. This page explains each line of that list for
someone who has never run Docker or Kubernetes: what was installed, how to sign in, why the
browser warns about the certificate, how the connections are protected, and the few commands that
answer "is it working?" and "why not?".

Every command below starts with `sudo netcorenoc`, the helper the installer put in
`/usr/local/bin` ([`deploy/install/netcorenoc-ctl`](../deploy/install/netcorenoc-ctl)). Each one first
prints, after `→`, the `docker`, `kubectl` or `systemctl` command it runs. You can always run that
command yourself, and that is how you learn the tools underneath.

```sh
sudo netcorenoc help
```

## What was installed

| You chose | What runs | Where the settings are |
|---|---|---|
| **compose** | Docker containers on this host: `netcorenoc` (the appliance), `netcorenoc-postgres` (its database), `netcorenoc-backup` (nightly backups), and a few that run once at start (`db-secret`, `db-migrate`) | `/opt/netcorenoc/.env` and `docker-compose.override.yml` |
| **k3s** | k3s, a small Kubernetes, on this host. Inside it: the appliance (`netcorenoc-0`), its database (`netcorenoc-db-1`, run by CloudNativePG), Envoy Gateway (the HTTPS entrance) and cert-manager (the certificates) | `/etc/netcorenoc/values.yaml` |
| **kubernetes** | The same as k3s, on your cluster | `/etc/netcorenoc/values.yaml` |
| **proxy** | One service, `netcorenoc-proxy`, which receives this site's traps and forwards them to the appliance over HTTPS | `/etc/netcorenoc-proxy/proxy.conf` |

To change a setting, run the installer again: it keeps the database, the passwords and the keys,
and rewrites only the settings. `/etc/netcorenoc/install.conf` records what was installed for
`netcorenoc`. It holds no secret.

### The words you will meet

- **Image**: a packaged program, built once (NetCoreNOC's image is built from this source by the
  installer). **Container**: a running copy of an image, isolated from the host. **Volume**: the
  disk a container keeps between restarts. The database and the keys live in volumes, so removing
  a container loses nothing.
- **Docker Compose**: starts the containers described in `docker-compose.yml`, in order, and
  restarts them if they stop.
- **Kubernetes** (k3s is a small one): it runs containers on one or more machines and keeps them in
  the state the configuration asks for.
  - A **pod** is one or more containers that run together. A **namespace** is a folder for them:
    NetCoreNOC's is `netcorenoc`.
  - A **StatefulSet** keeps a pod with its disk. A **Service** is a stable address in front of pods.
  - **Helm** installs a set of these from a **chart** (`deploy/helm/netcorenoc`).
- **Gateway** (Envoy Gateway): the cluster's entrance for the browser. It answers HTTPS on port 443,
  and port 80 only redirects to 443.
- **cert-manager**: issues and renews certificates inside the cluster.
  - For `internal` it first makes a small certificate authority of its own, the Secret
    `netcorenoc-ca` in namespace `cert-manager`, valid for ten years. It then signs the console's
    certificate with it and renews that certificate before it expires.
  - For `letsencrypt` and `cloudflare`, Let's Encrypt signs the certificate, and browsers trust it
    already.
- **CloudNativePG**: runs PostgreSQL inside Kubernetes: start, backups, failover.

## Sign in

```sh
sudo netcorenoc password
```

This prints the first administrator's user name and **one-time** password. The appliance writes
them to its log once, at its first start. Open the console's address (the **Console** line of the
list) and sign in. The console then asks, in this order:

1. **Your own password** (12 to 128 characters; length is the only rule) and **your recovery email**
   (your own address: a reset link goes there if you lose the password). The one-time password stops
   working at once.
2. **Two-factor sign-in**, required for every account: scan the QR code with an authenticator app
   (Google Authenticator, Authy, 1Password…), keep the ten recovery codes somewhere safe, and type
   the 6-digit code. The codes depend on the clock: keep the appliance's host on NTP (the installer
   and `doctor` say when it is not).

- Do not share the installer's output or a log that holds this password.
- `netcorenoc logs` hides the password. Only `netcorenoc password` shows it.
- If the password is no longer in the log (the appliance restarted, or the log turned over), the
  same command prints how to set a new one-time password.

## Trust the certificate

The console speaks only HTTPS. Who signed its certificate decides whether the browser warns:

| How people reach it | Who signed the certificate | The browser |
|---|---|---|
| compose `lan` | the installer, on this host (a self-signed certificate, 825 days) | warns until it trusts it |
| k3s / kubernetes `internal` | cert-manager's own authority, `netcorenoc-ca` | warns until it trusts it |
| compose `cert` | your certificate authority (the files you gave) | trusts it if your company's computers trust that authority |
| `letsencrypt`, `cloudflare`, compose `tunnel` | Let's Encrypt, or Cloudflare at its edge | trusts it |

"Not secure" on a certificate made here does **not** mean the traffic is in clear text. It is
encrypted all the same. The warning means the browser does not yet know who vouches for this
certificate. Teach it once, on each computer that opens the console:

```sh
sudo netcorenoc ca > netcorenoc-ca.crt
```

Copy `netcorenoc-ca.crt` to that computer, then:

- **Windows**: double-click it → *Install Certificate* → *Local Machine* → *Place all certificates in
  the following store* → **Trusted Root Certification Authorities**. With many computers, use a
  Group Policy (*Computer Configuration → Policies → Windows Settings → Security Settings → Public
  Key Policies → Trusted Root Certification Authorities*).
- **macOS**: `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain netcorenoc-ca.crt`
- **Linux** (Debian, Ubuntu): `sudo cp netcorenoc-ca.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates`.
  Fedora, RHEL: `/etc/pki/ca-trust/source/anchors/`, then `sudo update-ca-trust`.
- **Firefox** keeps its own list: *Settings → Privacy & Security → Certificates → View Certificates →
  Authorities → Import*, then tick *Trust this CA to identify websites*.

`sudo netcorenoc ca --install` does the Linux step on the appliance's own host, so `curl` and
scripts there trust the console too. Without it, a plain `curl https://…` there fails with
"unable to get local issuer certificate". That is the same warning, given by `curl`.

Trust **only** the `netcorenoc-ca.crt` that `netcorenoc ca` prints on your appliance. A
certificate authority can vouch for any site, so never import one that someone sent you by email.

## How the connections are protected

The project uses HTTPS inside and outside. Here is each hop, from the person to the database:

| Hop | Protection |
|---|---|
| Browser → console | HTTPS, TLS 1.2 or 1.3. Port 80, where open, only redirects to HTTPS. Behind a Cloudflare Tunnel, TLS ends at Cloudflare's edge and the tunnel itself is encrypted; the appliance's port listens on `127.0.0.1` only |
| Envoy Gateway → appliance (k3s, Kubernetes) | HTTPS again, checked against cert-manager's authority (a BackendTLSPolicy) |
| Appliance → database | k3s, Kubernetes: TLS with the server's certificate checked (`sslmode=verify-full`). Compose: the bundled database is on a private Docker network, which no other host reaches; a managed database (Supabase) takes `sslmode=verify-full`, and the console warns while it is not checked |
| Broker proxy → appliance | HTTPS, with the broker's token, and the proxy checks the appliance's certificate |
| Device → appliance or proxy (traps) | **SNMP over UDP**: see below |

**Traps are the weak hop, because of SNMP itself, not of NetCoreNOC.** SNMP v1 and v2c send the
community string and the trap's contents in clear text. Anyone on the path can read them, and can
forge a trap from a device's address. NSA's "Reducing the Risk of SNMP Abuse" and CISA's alert
TA17-156A give the same advice, and this is how it applies here:

1. **Use SNMPv3 with authPriv** (authentication and encryption) where the devices support it. In
   the console, open the broker's **SNMP** screen, add the devices' SNMPv3 user, and switch v1 and
   v2c off once every device sends v3. A trap from an unknown user is set aside in Quarantine.
2. **Keep traps on the inside.** Send them from a management network, never across the Internet.
   For a remote site, install a **broker proxy** there (the broker's page gives the command). It receives the traps
   locally and forwards them over HTTPS, and it keeps them on disk while the link is down.
3. **Allow only the devices' networks.** Set the allowlist (`NETCORENOC_ALLOWLIST`, or the installer's
   advanced settings); while it is empty the console's bell says so. The host firewall should open
   UDP 162 to those networks only.
4. **Never publish UDP 162 to the Internet.** The installer never opens it on a public address by
   itself.

A console served over plain HTTP on an internal address is not one of the shapes the installer
makes: every one of them serves HTTPS. If the appliance is ever started without a certificate on an
address other than loopback, its bell shows a security warning ("HTTP is not using TLS"), which can
only be snoozed for a while. If you put your own reverse proxy in front, give it HTTPS too, and set
`NETCORENOC_TRUSTED_PROXIES` to its address so that sign-in throttling and the audit log see each
person's address, not the proxy's.

## Is it working?

```sh
sudo netcorenoc status
```

This shows what runs, and asks the console's `/healthz` from this host, checking the certificate
the way a browser would. A good result ends with
`✓ the console answers at https://…/ (HTTP 200, its certificate checked)`.

Checklist after an install:

- [ ] `sudo netcorenoc status`: every container `running (healthy)`, or every pod `Running` and
      `1/1`; the console answers.
- [ ] You signed in, set your own password and your recovery email.
- [ ] The browser shows the padlock without a warning on the computers that use the console.
- [ ] A test trap arrives. From any Linux host on the devices' network (package `snmp`):
      `snmptrap -v 2c -c public <appliance address>:162 '' 1.3.6.1.6.3.1.1.5.3 ifIndex i 3`.
      The broker's first screen changes as soon as it arrives. On k3s, send it to a broker proxy.
- [ ] The key files are copied off the host (below).
- [ ] Backups: Settings → System → Availability shows the last backup and its age.

### The same, by hand

| To see… | Compose | k3s / Kubernetes |
|---|---|---|
| what runs | `sudo docker compose -f /opt/netcorenoc/docker-compose.yml ps` | `sudo kubectl -n netcorenoc get pods` |
| the appliance's log | `sudo docker logs --tail 100 netcorenoc` | `sudo kubectl -n netcorenoc logs netcorenoc-0 -c netcorenoc --tail=100` |
| follow it live | `sudo docker logs -f netcorenoc` | add `-f` |
| why a pod waits or restarts | `sudo docker inspect netcorenoc --format '{{.State.Health.Status}}'` | `sudo kubectl -n netcorenoc describe pod netcorenoc-0` (its *Events* at the end) |
| the latest warnings | — | `sudo kubectl -n netcorenoc get events --field-selector type=Warning` |
| the database | `sudo docker logs --tail 50 netcorenoc-postgres` | `sudo kubectl -n netcorenoc get cluster` |
| the certificates | `openssl x509 -in /opt/netcorenoc/tls/tls.crt -noout -subject -dates` | `sudo kubectl get certificate -A` (READY True, and its renewal date) |
| disk and memory | `df -h; free -h; sudo docker stats --no-stream` | `sudo kubectl top pods -n netcorenoc` |

A label selector (`kubectl logs -l …`) prints only the last 10 lines of each pod unless you add
`--tail=-1`. That is why a `grep` on it can find nothing.

## When something is wrong

```sh
sudo netcorenoc doctor
```

`doctor` checks the host the way the installer does (CPU, memory, disk, its speed, the clock,
ports). It then checks the installation, and reads what the containers or the cluster report
against the known causes. It prints the probable cause and what to do.

The installer itself works the same way:

- When a step fails, it prints the probable cause, the step's last lines and where its whole log
  is (`/var/log/netcorenoc/install-….log`, readable by root only).
- When no known cause matches, run it again with `--debug`. That mode shows every command and its
  output as it happens. Running it again is safe: it keeps what it did.

```sh
curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/install.sh | sh -s -- --debug
```

Then [troubleshoot.md](troubleshoot.md), by symptom.

## Keep the two key files apart

```sh
sudo netcorenoc keys ~/netcorenoc-keys
```

This copies `secret.key` and `secrets.key` into that folder, readable by you only. Without them, a
restored backup of the database cannot be read: the personal data and the device credentials in it
are sealed with them. Move them to a password manager or a safe, **not** next to the backups, and
then delete the copy on the host. [runbook.md](runbook.md) explains the restore that needs them.

## Everyday commands

| Command | What it does |
|---|---|
| `sudo netcorenoc status` | what runs, and whether the console answers |
| `sudo netcorenoc logs [-f] [db]` | the appliance's log (`db`: the database's); `-f` follows it |
| `sudo netcorenoc password` | the first administrator's one-time password |
| `sudo netcorenoc ca [--install]` | the certificate authority to trust; `--install` trusts it on this host |
| `sudo netcorenoc keys DIR` | copies the two key files into DIR |
| `sudo netcorenoc doctor` | checks the host and the installation, with the probable cause |
| `sudo netcorenoc restart` | restarts the appliance |
| `sudo netcorenoc url` | where the console is |

On a broker proxy, `netcorenoc-proxy test` checks every step from that host to the appliance, and
`netcorenoc-proxy status` shows what it received and forwarded.
