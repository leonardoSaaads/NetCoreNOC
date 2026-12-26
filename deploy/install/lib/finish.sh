# shellcheck shell=bash
# After the work (ADR #554): what was installed, recorded in install.conf for `netcorenoc` (the
# everyday commands, deploy/install/netcorenoc-ctl), that command in /usr/local/bin, and the first
# steps — the same three ideas as `gitlab-ctl` and GitLab's "Steps after installing": one command
# for status, logs and checks that shows what it runs, and a short list of what to do next.

FIRST_STEPS_URL=https://github.com/leonardoSaaads/NetCoreNOC/blob/main/docs/first-steps.md

# finish::url — where the console is, as people type it.
finish::url() {
  case ${CFG[mode]}:${CFG[exposure]:-} in
    proxy:*) printf '%s/' "${CFG[server]%/}" ;;
    compose:tunnel) printf 'https://%s/' "${CFG[hostname]}" ;;
    compose:*) printf 'https://%s:%s/' "${CFG[hostname]}" "${CFG[console_port]:-8080}" ;;
    *) printf 'https://%s/' "${CFG[hostname]}" ;;
  esac
}

# finish::tls — who issued the console's certificate: lan (made here), cert (yours), tunnel
# (Cloudflare's edge), internal (the cluster's own CA, cert-manager), public (Let's Encrypt).
finish::tls() {
  case ${CFG[exposure]:-} in
    letsencrypt | cloudflare) printf public ;;
    "") printf none ;;
    *) printf '%s' "${CFG[exposure]}" ;;
  esac
}

# finish::conf — install.conf: data only (KEY=VALUE, no secret), read by netcorenoc-ctl, never sourced.
finish::conf() {
  printf '# Written by deploy/install/netcorenoc-install for `netcorenoc` (deploy/install/netcorenoc-ctl).\n'
  printf 'MODE=%s\n' "${CFG[mode]}"
  printf 'SOURCE=%s\n' "${CFG[source]}"
  printf 'URL=%s\n' "$(finish::url)"
  printf 'TLS=%s\n' "$(finish::tls)"
  [ -n "${CFG[namespace]:-}" ] && printf 'NAMESPACE=%s\n' "${CFG[namespace]}"
  [ -n "${CFG[traps]:-}" ] && printf 'TRAPS=%s\n' "${CFG[traps]}"
  [ -n "${CFG[trap_port]:-}" ] && printf 'TRAP_PORT=%s\n' "${CFG[trap_port]}"
  [ -n "${CFG[devices]:-}" ] && printf 'DEVICES=%s\n' "${CFG[devices]}"
  # What `netcorenoc reconfigure` answers again (ADR #556): choices, never a secret.
  local key
  for key in db backup exposure hostname; do
    [ -z "${CFG[$key]:-}" ] || printf '%s=%s\n' "${key^^}" "${CFG[$key]}"
  done
  [ "${CFG[mode]}" != compose ] || printf 'CONSOLE_PORT=%s\n' "${CFG[console_port]:-8080}"
  for key in email allowed; do
    [ -z "${CFG[$key]:-}" ] || printf '%s=%s\n' "${key^^}" "${CFG[$key]}"
  done
  # Only an image you chose: this version's own is the next version's next time (ADR #569).
  case ${CFG[image]:-} in "" | "$(k8s::_default_image)") ;; *) printf 'IMAGE=%s\n' "${CFG[image]}" ;; esac
  [ -n "$UI_LOG" ] && printf 'LOG=%s\n' "$UI_LOG"
  printf 'INSTALLED=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}

# finish::helper — `netcorenoc` on the PATH: two lines that start netcorenoc-ctl from the source.
# Root puts it in /usr/local/bin; another user (an existing cluster, kubectl's own config) in
# ~/.local/bin, and runs it without sudo.
finish::helper() {
  local bin=/usr/local/bin
  [ "$(id -u)" -eq 0 ] || bin=${HOME}/.local/bin
  {
    printf '#!/usr/bin/env bash\n# Written by the NetCoreNOC installer: everyday commands (netcorenoc help).\n'
    printf 'export NETCORENOC_CONF=${NETCORENOC_CONF:-%q}\n' "${CFG[state]}/install.conf"
    printf 'exec bash %q "$@"\n' "${CFG[source]}/deploy/install/netcorenoc-ctl"
  } | sys::write "$bin/netcorenoc" 0755
  NETCORENOC_CMD=netcorenoc
  [ "$(id -u)" -eq 0 ] || return 0
  # Started as root itself: no sudo in front. Through sudo or doas: the same in front.
  if [ -n "${DOAS_USER:-}" ]; then NETCORENOC_CMD="doas netcorenoc"
  elif [ -n "${SUDO_USER:-}" ]; then NETCORENOC_CMD="sudo netcorenoc"
  fi
}

finish::record() {
  ui::step "The everyday command: netcorenoc"
  finish::conf | sys::write "${CFG[state]}/install.conf" 0644
  finish::helper
}

# A server that joined a k3s cluster (ADR #557): `netcorenoc status` and `nodes` work on it too;
# the release, its settings and its URL are the first server's.
finish::record_joined() {
  local ns=netcorenoc found
  found=$(kubectl get statefulsets -A -l app.kubernetes.io/name=netcorenoc \
    -o jsonpath='{.items[0].metadata.namespace}' 2>/dev/null || true)
  [ -z "$found" ] || ns=$found
  {
    printf '# Written by deploy/install/netcorenoc-install for `netcorenoc`: a server that joined %s.\n' "${CFG[join]}"
    printf 'MODE=k3s\nJOINED=%s\nSOURCE=%s\nNAMESPACE=%s\n' "${CFG[join]}" "${CFG[source]}" "$ns"
    printf 'INSTALLED=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  } | sys::write "${CFG[state]}/install.conf" 0644
  finish::helper
}

# finish::line LABEL TEXT — one line of the first steps, the label in bold.
finish::line() { ui::_emit 1 "  $_B$(printf '%-12s' "$1")$_N $2" "  $(printf '%-12s' "$1") $2"; }
finish::more() { ui::_emit 1 "               $*" "               $*"; }

# finish::done — what to do next, the same in every mode but what differs: how traps arrive and
# who issued the certificate (docs/first-steps.md explains each line).
finish::done() {
  local cmd=${NETCORENOC_CMD:-sudo netcorenoc} url tls
  url=$(finish::url) tls=$(finish::tls)
  ui::section "Done in $(ui::_took $((SECONDS - UI_START)))"
  if [ "${CFG[mode]}" = proxy ]; then
    finish::line "Proxy" "forwards the traps it receives on ${CFG[listen]} to $url"
    finish::line "Check" "netcorenoc-proxy test      every step from this host to the appliance"
    finish::more "netcorenoc-proxy status    what it received and forwarded"
    finish::line "Everyday" "$cmd status | logs [-f] | restart | doctor | help"
  else
    finish::line "Console" "$url"
    finish::line "Sign in" "$cmd password    the first administrator's one-time password"
    finish::more "(then your own password, a recovery email and an authenticator app's code)"
    case $tls in
      lan | internal)
        finish::line "Certificate" "issued here, not by a public authority: browsers warn until they trust it."
        finish::more "$cmd ca > netcorenoc-ca.crt    then import it on each computer"
        [ "$tls" = internal ] && finish::more "$cmd ca --install            this host trusts it (curl, scripts)"
        ;;
      tunnel)
        finish::line "Tunnel" "in Cloudflare Zero Trust → Tunnels → your tunnel → Public hostname:"
        finish::more "${CFG[hostname]} → http://netcorenoc:8080 (TLS ends at Cloudflare's edge)"
        ;;
      public) finish::line "Certificate" "Let's Encrypt's, renewed by cert-manager: browsers trust it" ;;
      cert) finish::line "Certificate" "yours (${CFG[tls_cert]}): renew it before it expires, then run this again" ;;
    esac
    finish::_traps
    finish::line "Key files" "$cmd keys ~/netcorenoc-keys    then keep them off this host"
    finish::more "(without them a restored backup cannot be read: docs/runbook.md)"
    finish::line "Everyday" "$cmd status | logs [-f] | doctor | restart | help"
    finish::more "each shows the docker or kubectl command it runs"
  fi
  case ${CFG[mode]} in
    compose) finish::line "Settings" "${CFG[source]}/.env and docker-compose.override.yml (run the installer again to change)" ;;
    k3s | kubernetes) finish::line "Settings" "${CFG[state]}/values.yaml (run the installer again to change)" ;;
  esac
  [ -n "$UI_LOG" ] && finish::line "This log" "$UI_LOG"
  finish::line "First steps" "${CFG[source]}/docs/first-steps.md"
  finish::more "$FIRST_STEPS_URL"
}

finish::_traps() {
  if [ "${CFG[mode]}" = compose ]; then
    finish::line "Traps" "devices send to UDP ${CFG[trap_port]} on $(sys::primary_ip || echo 'this host')"
  elif [ "${CFG[traps]}" = loadbalancer ]; then
    finish::line "Traps" "devices send to the address of: kubectl -n ${CFG[namespace]} get svc netcorenoc-traps"
  else
    finish::line "Traps" "through a broker proxy (HTTPS): Brokers → Add a broker → Remote proxy. It gives one"
    finish::more "command to run on the host that receives the site's traps (this one too)"
  fi
  finish::more "SNMP v1/v2c travels in clear text: SNMPv3 (authPriv) where devices allow it"
}
