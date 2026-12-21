# shellcheck shell=bash
# A broker proxy on this host (ADR #547): it receives a site's traps, keeps each device's address,
# buffers on disk while the link is down and forwards over HTTPS. Installed by the appliance's own
# installer, which this downloads from the appliance and checks against the SHA-256 it publishes.

# proxy::url TEXT — the appliance's address as the proxy takes it, or nothing: https:// (a bare
# name or address means it; a bare IPv6 address is bracketed), http:// only for this host — the
# rule the proxy's own installer applies (ADR #552: "http://127.0.0.1:8080" became
# "https://http://127.0.0.1:8080").
proxy::url() {
  local url=${1//[[:space:]]/}
  url=${url%/}
  case $url in
    https://*) ;;
    http://localhost | http://localhost:* | http://127.0.0.1 | http://127.0.0.1:* | http://\[::1\]*) ;;
    *://*) return 0 ;;
    \[*) url="https://$url" ;;
    *:*:*) url="https://[$url]" ;;
    *) url="https://$url" ;;
  esac
  [[ $url =~ ^https?://([A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(:[0-9]{1,5})?$ ]] && printf '%s' "$url"
  return 0
}

proxy::ask() {
  local typed
  while :; do
    ui::ask server "The appliance's address (https://noc.example.com)" "${CFG[hostname]:+https://${CFG[hostname]}}"
    typed=${CFG[server]}
    CFG[server]=$(proxy::url "$typed")
    [ -n "${CFG[server]}" ] && break
    local why="write it as https://name[:port] or https://[IPv6]:port"
    case $typed in http://*) why="the token travels with every batch, so it is https:// (http:// only for this host)" ;; esac
    ui::_interactive || ui::die "--server $typed: $why"
    ui::warn "$typed: $why"
  done
  ui::ask listen "Where devices send their traps (address:port)" "0.0.0.0:162"
  [[ ${CFG[listen]} =~ ^([0-9.]+|\[[0-9A-Fa-f:.]+\]):[0-9]{1,5}$ ]] \
    || ui::die "--listen ${CFG[listen]}: write it as address:port, such as 0.0.0.0:162 or [::]:162"
  proxy::_reach
}

# proxy::_reach — the appliance answers at that address, with a certificate this host trusts (or
# the CA given), before anything is installed; each failure in words, with what to do.
proxy::_reach() {
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  sys::has curl || return 0
  local code ca=() local_ca=/opt/netcorenoc/tls/tls.crt
  while :; do
    ca=()
    [ -n "${CFG[ca_file]:-}" ] && ca=(--cacert "${CFG[ca_file]}")
    code=0
    curl -gfsS --max-time 10 --proto '=https,http' --tlsv1.2 "${ca[@]}" -o /dev/null \
      "${CFG[server]}/proxy/SHA256SUMS" 2>/dev/null || code=$?
    case $code in
      0) ui::ok "the appliance answers at ${CFG[server]}"; return 0 ;;
      60 | 77)
        ui::warn "${CFG[server]} answers with a certificate this host does not trust (self-signed, or a private CA)"
        [ -r "$local_ca" ] && ui::hint "The appliance on this host (Docker Compose) has its certificate at $local_ca."
        ui::_interactive || ui::die "give the appliance's CA certificate: --ca-file FILE"
        CFG[ca_file]=""
        ui::ask ca_file "The appliance's CA certificate (a PEM file)" "$([ -r "$local_ca" ] && echo "$local_ca")"
        [ -r "${CFG[ca_file]}" ] || ui::die "${CFG[ca_file]}: no such file"
        ;;
      6) ui::die "${CFG[server]}: that name does not resolve from this host" ;;
      7 | 28) ui::die "${CFG[server]}: nothing answers there (a firewall, or the wrong port?)" ;;
      22) ui::die "${CFG[server]} answers, but not as a NetCoreNOC appliance (no /proxy/ there)" ;;
      35 | 52 | 56) ui::die "${CFG[server]}: the server did not speak $( [[ ${CFG[server]} == https://* ]] && echo 'TLS (is it http:// only?)' || echo 'plain HTTP (is it https://?)')" ;;
      *) ui::die "${CFG[server]}: not reachable (curl exit $code)" ;;
    esac
  done
}

proxy::apply() {
  sys::root "the proxy"
  local work
  work=$(mktemp -d)
  chmod 700 "$work"
  ui::step "The proxy, from ${CFG[server]}"
  ui::hint "Its token: in the console, Brokers → the broker (intake \"proxy\") → Token."
  ui::secret proxy_token_file "The broker's token" "$work/token"
  local ca=()
  [ -n "${CFG[ca_file]:-}" ] && ca=(--cacert "${CFG[ca_file]}")
  # https:// everywhere but this host (the proxy's own rule); -g: an IPv6 address is no glob.
  local proto='=https'
  [[ ${CFG[server]} == http://* ]] && proto='=http'
  sys::run curl -gfsSL --proto "$proto" --tlsv1.2 "${ca[@]}" -o "$work/install.sh" "${CFG[server]}/proxy/install.sh"
  local args=(--server "${CFG[server]}" --listen "${CFG[listen]}" --token-file "$work/token")
  [ -n "${CFG[ca_file]:-}" ] && args+=(--ca-file "${CFG[ca_file]}")
  [ -n "${CFG[proxy_sha256]:-}" ] && args+=(--sha256 "${CFG[proxy_sha256]}")
  sys::run sh "$work/install.sh" "${args[@]}"
  [ "${DRY_RUN:-0}" = 1 ] || rm -rf "$work"
  finish::record
  finish::done
}
