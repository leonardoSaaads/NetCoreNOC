# shellcheck shell=bash
# One host, Docker Compose (ADR #547): the repository's docker-compose.yml, unchanged, plus the
# two files this writes beside it — `.env` (settings) and `docker-compose.override.yml` (the
# options chosen) — and a `secrets/` folder only root reads. Running it again rewrites the two
# files from the answers; volumes, passwords and keys already there are kept.

compose::ask() {
  ui::choose trap_port "Which UDP port do the devices send traps to?" 162 \
    "162|162, the standard one" \
    "1162|1162, a port that needs no privilege (devices must be told)"
}

compose::_override() {
  local dir=$1
  printf '# Written by deploy/install/netcorenoc-install. Run it again to change; edits here are lost.\n'
  printf 'services:\n  netcorenoc:\n'
  local console=${CFG[console_port]:-8080}
  if [ "${CFG[exposure]}" = tunnel ] || [ "$console" != 8080 ]; then
    printf '    ports: !override\n'
    # shellcheck disable=SC2016  # Compose expands these, not this shell
    printf '      - "${NETCORENOC_TRAP_PORT:-162}:${NETCORENOC_TRAP_PORT:-162}/udp"\n'
    if [ "${CFG[exposure]}" = tunnel ]; then
      printf '      - "127.0.0.1:%s:8080"   # the tunnel reaches it; nothing else does\n' "$console"
    else
      printf '      - "%s:8080"\n' "$console"
    fi
  fi
  if [ "${CFG[exposure]}" = lan ] || [ "${CFG[exposure]}" = cert ]; then
    printf '    volumes:\n'
    printf '      - ./tls/tls.crt:/run/tls/tls.crt:ro\n'
    printf '      - ./tls/tls.key:/run/tls/tls.key:ro\n'
  fi
  if [ "${CFG[db]}" = managed ]; then
    printf '    secrets: [db_password%s]\n' "${CFG[db_ca_file]:+, db_ca}"
  fi
  settings::compose
  sizing::compose_limits
  if [ "${CFG[exposure]}" = tunnel ]; then
    cat <<YAML
  cloudflared:
    image: ${CLOUDFLARED_IMAGE}
    restart: unless-stopped
    command: ["tunnel", "--no-autoupdate", "run"]
    env_file: [./secrets/cloudflared.env]
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    depends_on: [netcorenoc]
    logging: {driver: local, options: {max-size: 20m, max-file: "5"}}
YAML
  fi
  if [ "${CFG[backup]}" = s3 ]; then
    cat <<YAML
  backup-offsite:
    image: ${AWS_CLI_IMAGE}
    restart: unless-stopped
    entrypoint: ["/bin/sh", "-c"]
    command:
      - >-
        set -e; export AWS_ACCESS_KEY_ID=\$\$(cat /run/secrets/s3_access_key_id)
        AWS_SECRET_ACCESS_KEY=\$\$(cat /run/secrets/s3_secret_access_key);
        while true; do aws s3 sync /backup "s3://${CFG[s3_bucket]}/${CFG[s3_prefix]}" --only-show-errors
        --region "${CFG[s3_region]}" ${CFG[s3_endpoint]:+--endpoint-url "${CFG[s3_endpoint]}"} || true; sleep 900; done
    volumes: ["netcorenoc-backup:/backup:ro"]
    secrets: [s3_access_key_id, s3_secret_access_key]
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    tmpfs: [/tmp, /root/.aws]
    logging: {driver: local, options: {max-size: 20m, max-file: "5"}}
YAML
  fi
  if [ "${CFG[db]}" = managed ] || [ "${CFG[backup]}" = s3 ]; then
    printf 'secrets:\n'
    [ "${CFG[db]}" = managed ] && printf '  db_password: {file: ./secrets/db_password.txt}\n'
    [ -n "${CFG[db_ca_file]:-}" ] && printf '  db_ca: {file: ./secrets/db_ca.crt}\n'
    if [ "${CFG[backup]}" = s3 ]; then
      printf '  s3_access_key_id: {file: ./secrets/s3_access_key_id}\n'
      printf '  s3_secret_access_key: {file: ./secrets/s3_secret_access_key}\n'
    fi
  fi
  return 0
}

compose::_env() {
  printf '# Written by deploy/install/netcorenoc-install. Settings only: no secret is kept here.\n'
  if release::published; then  # ADR #569: this release's images, by digest
    printf 'NETCORENOC_IMAGE=%s\n' "$(release::image NETCORENOC_IMAGE)"
    printf 'NETCORENOC_POSTGRES_IMAGE=%s\n' "$(release::image NETCORENOC_POSTGRES_IMAGE)"
  fi
  printf 'NETCORENOC_TRAP_PORT=%s\n' "${CFG[trap_port]}"
  if [ "${CFG[exposure]}" = lan ] || [ "${CFG[exposure]}" = cert ]; then
    printf 'NETCORENOC_TLS_CERT=/run/tls/tls.crt\nNETCORENOC_TLS_KEY=/run/tls/tls.key\n'
  fi
  if [ "${CFG[db]}" = managed ]; then
    printf 'NETCORENOC_DATABASE_URL=%s\n' "$(db::url "" "${CFG[db_ca_file]:+/run/secrets/db_ca}")"
    printf 'NETCORENOC_DATABASE_PASSWORD_FILE=/run/secrets/db_password\n'
  fi
}

# compose::_pair CERT KEY — a PEM certificate valid for 30 days more, and the key it was issued
# for (their public keys are the same). ADR #554: a certificate that was not, kept as it was,
# stopped the appliance at its next start ("[SSL] PEM lib") after an install that said Done.
compose::_pair() {
  openssl x509 -in "$1" -noout -checkend 2592000 >/dev/null 2>&1 || return 1
  [ "$(openssl x509 -in "$1" -noout -pubkey 2>/dev/null)" = "$(openssl pkey -in "$2" -pubout 2>/dev/null)" ]
}

compose::_certificate() {
  local dir=$1 ip
  if [ "${CFG[exposure]}" = cert ]; then
    if [ "${DRY_RUN:-0}" != 1 ] && sys::has openssl && ! compose::_pair "${CFG[tls_cert]}" "${CFG[tls_key]}"; then
      ui::die "${CFG[tls_cert]} and ${CFG[tls_key]}: not a PEM certificate valid for 30 days more and its own key (openssl x509 -in ${CFG[tls_cert]} -noout -subject -dates)"
    fi
    sys::run install -m 0644 "${CFG[tls_cert]}" "$dir/tls/tls.crt"
    sys::run install -m 0640 "${CFG[tls_key]}" "$dir/tls/tls.key"
  elif [ ! -s "$dir/tls/tls.crt" ] || [ "${DRY_RUN:-0}" = 1 ] || ! compose::_pair "$dir/tls/tls.crt" "$dir/tls/tls.key"; then
    if [ -s "$dir/tls/tls.crt" ] && [ "${DRY_RUN:-0}" != 1 ]; then
      ui::warn "the certificate in $dir/tls was not valid, or expires within 30 days: a new one is made (browsers that trusted the old one must trust this one: netcorenoc ca)"
      CFG[restart]=1
    fi
    sys::need openssl
    ip=$(sys::primary_ip)
    sys::run openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 825 \
      -subj "/CN=${CFG[hostname]}" -keyout "$dir/tls/tls.key" -out "$dir/tls/tls.crt" \
      -addext "subjectAltName=DNS:${CFG[hostname]}${ip:+,IP:$ip}"
  fi
  # The certificate is public; the key is read by the appliance (uid 10001) and nobody else.
  sys::run chmod 0644 "$dir/tls/tls.crt"
  sys::run chown 10001 "$dir/tls/tls.key"
  sys::run chmod 0400 "$dir/tls/tls.key"
}

compose::apply() {
  local dir=${CFG[source]}
  sys::root "Docker Compose"
  sys::need docker
  docker compose version >/dev/null 2>&1 || [ "${DRY_RUN:-0}" = 1 ] || ui::die "Docker Compose v2 is needed (docker compose version)"
  ui::step "Writing the settings in $dir"
  sys::run mkdir -p "$dir/secrets" "$dir/tls"
  sys::run chmod 0700 "$dir/secrets"
  compose::_env | sys::write "$dir/.env" 0600
  compose::_override "$dir" | sys::write "$dir/docker-compose.override.yml" 0644
  settings::save
  if [ "${CFG[db]}" = managed ]; then
    db::password "$dir/secrets/db_password.txt"
    sys::run chown 10001 "$dir/secrets/db_password.txt"
    if [ -n "${CFG[db_ca_file]:-}" ]; then
      sys::run install -m 0644 "${CFG[db_ca_file]}" "$dir/secrets/db_ca.crt"
    fi
  fi
  if [ "${CFG[backup]}" = s3 ]; then backup::keys "$dir/secrets"; fi
  if [ "${CFG[exposure]}" = tunnel ]; then
    ui::hint "Cloudflare Zero Trust → Networks → Tunnels → Create (Cloudflared) → copy the token."
    ui::secret cf_tunnel_token_file "The tunnel's token" "$dir/secrets/cloudflared.token"
    [ "${DRY_RUN:-0}" = 1 ] || { printf 'TUNNEL_TOKEN=%s\n' "$(cat "$dir/secrets/cloudflared.token")" |
      sys::write "$dir/secrets/cloudflared.env" 0600 secret; rm -f "$dir/secrets/cloudflared.token"; }
  fi
  case ${CFG[exposure]} in lan | cert) compose::_certificate "$dir" ;; esac
  sys::udp_buffer
  # ADR #552: under SELinux (Fedora, RHEL and its rebuilds) a container reads a file from the host
  # only when it is labelled for containers — the certificate, its key and the secrets mounted here.
  if host::selinux_enforcing && sys::has chcon; then
    sys::run chcon -R -t container_file_t "$dir/secrets" "$dir/tls"
  fi
  if release::published; then
    CFG[build]=--no-build
    ui::step "Pulling this release's images and starting"
  else
    ui::step "Building and starting (the first build takes a few minutes)"
  fi
  local compose=(docker compose --project-directory "$dir" -f "$dir/docker-compose.yml"
    -f "$dir/docker-compose.override.yml")
  # A new certificate: the appliance reads it at its start, and one that stopped on the old one
  # may be waiting out Docker's restart delay. Its container is made anew (its volumes stay).
  if [ "${CFG[restart]:-0}" = 1 ]; then sys::run "${compose[@]}" rm --stop --force netcorenoc; fi
  if [ "${CFG[db]}" = managed ]; then
    local services=(netcorenoc)
    [ "${CFG[exposure]}" = tunnel ] && services+=(cloudflared)
    sys::run "${compose[@]}" up -d "${CFG[build]:---build}" --no-deps "${services[@]}" ||
      compose::_failed "${compose[@]}"
  else
    sys::run "${compose[@]}" up -d "${CFG[build]:---build}" --wait || compose::_failed "${compose[@]}"
  fi
  # ADR #554: a build leaves the image it replaced untagged; only those dangling ones go. A release
  # leaves the one before it (ADR #569).
  if release::published; then release::prune
  elif [ "${CFG[build]:-}" != --no-build ]; then sys::run docker image prune -f; fi
  finish::record
  finish::done
}

# compose::_failed COMPOSE... — the containers' state and, for each not running or not healthy,
# the last lines of its log (the first password masked), then stop (ADR #554). A build or a pull
# that failed made no container: its own last lines say why (ui::die shows them).
compose::_failed() {
  if [ -z "$("$@" ps -a -q 2>/dev/null || true)" ]; then
    ui::die "Docker Compose could not build or pull the images (their last lines below); nothing was started."
  fi
  ui::say "  The containers:"
  "$@" ps -a 2>&1 | sed 's/^/  /' || true
  local name
  while IFS= read -r name; do
    [ -n "$name" ] || continue
    ui::say "  $name, last lines of its log:"
    docker logs --tail 15 "$name" 2>&1 | sys::mask | cut -c1-260 | sed 's/^/  /' || true
  done < <("$@" ps -a --format '{{.Name}} {{.State}} {{.ExitCode}} {{.Health}}' 2>/dev/null |
    awk '$2 == "running" && ($4 == "" || $4 == "healthy") {next} $2 == "exited" && $3 == "0" {next} {print $1}' || true)
  ui::die "the containers did not come up (above: which, and their last words). What was done is kept:
       fix the cause, then run the installer again."
}
