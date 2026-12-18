# shellcheck shell=bash
# A broker proxy on this host (ADR #547): it receives a site's traps, keeps each device's address,
# buffers on disk while the link is down and forwards over HTTPS. Installed by the appliance's own
# installer, which this downloads from the appliance and checks against the SHA-256 it publishes.

proxy::ask() {
  ui::ask server "The appliance's address (https://noc.example.com)" "${CFG[hostname]:+https://${CFG[hostname]}}"
  case ${CFG[server]} in https://*) ;; *) CFG[server]="https://${CFG[server]}" ;; esac
  ui::ask listen "Where devices send their traps (address:port)" "0.0.0.0:162"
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
  sys::run curl -fsSL --proto '=https' --tlsv1.2 "${ca[@]}" -o "$work/install.sh" "${CFG[server]}/proxy/install.sh"
  local args=(--server "${CFG[server]}" --listen "${CFG[listen]}" --token-file "$work/token")
  [ -n "${CFG[ca_file]:-}" ] && args+=(--ca-file "${CFG[ca_file]}")
  [ -n "${CFG[proxy_sha256]:-}" ] && args+=(--sha256 "${CFG[proxy_sha256]}")
  sys::run sh "$work/install.sh" "${args[@]}"
  [ "${DRY_RUN:-0}" = 1 ] || rm -rf "$work"
}
