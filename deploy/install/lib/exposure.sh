# shellcheck shell=bash
# How people reach the console (ADR #547). Each answer is a whole, tested way in:
#   compose:     lan (a certificate made here) · cert (your own files) · tunnel (Cloudflare Tunnel)
#   kubernetes:  internal (the cluster's own CA) · letsencrypt (HTTP-01, port 80 open) ·
#                cloudflare (Let's Encrypt by DNS-01 with a Cloudflare API token)

exposure::ask() {
  if [ "${CFG[mode]}" = compose ]; then
    ui::choose exposure "How will people reach the console?" lan \
      "lan|On this network: HTTPS with a certificate made here (browsers ask once)" \
      "cert|With your own certificate and key files" \
      "tunnel|From the Internet through a Cloudflare Tunnel: no port open on this host"
  else
    ui::choose exposure "How will people reach the console?" internal \
      "internal|On this network: HTTPS from the cluster's own certificate authority" \
      "letsencrypt|A public name with Let's Encrypt (port 80 and 443 reachable from the Internet)" \
      "cloudflare|A public name with Let's Encrypt through Cloudflare DNS (an API token, no port 80)"
  fi
  ui::ask hostname "The console's name (what people type)" "$(hostname -f 2>/dev/null || hostname)"
  [[ ${CFG[hostname]} =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]] || ui::die "not a host name: ${CFG[hostname]}"
  case ${CFG[exposure]} in
    letsencrypt | cloudflare) ui::ask email "An e-mail for Let's Encrypt's expiry notices" "" ;;
    cert)
      ui::ask tls_cert "The certificate file (PEM, the chain included)" ""
      ui::ask tls_key "Its private key file (PEM)" ""
      [ -r "${CFG[tls_cert]}" ] && [ -r "${CFG[tls_key]}" ] || ui::die "the certificate or key file cannot be read"
      ;;
  esac
  case ${CFG[exposure]} in
    letsencrypt | cloudflare) ui::ask allowed "Networks allowed to the console (CIDRs, comma-separated; 0.0.0.0/0 for anyone)" "" ;;
  esac
}
