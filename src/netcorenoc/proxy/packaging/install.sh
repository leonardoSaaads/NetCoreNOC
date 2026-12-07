#!/bin/sh
# NetCoreNOC proxy — Linux installer (ADR #512).
#
#   curl -fsSLO https://noc.example.com/proxy/install.sh
#   sha256sum install.sh            # compare with the SHA-256 the broker's page shows
#   sudo sh install.sh --server https://noc.example.com --sha256 <the proxy's SHA-256 there>
#
# Installs the proxy alone — one file, /opt/netcorenoc-proxy/netcorenoc-proxy.pyz — as the
# systemd service `netcorenoc-proxy`, running as its own unprivileged user. Asks for the broker's
# token (it is not shown and never on a command line), then tests every step to the server.
#
# Options:
#   --server URL       the NetCoreNOC appliance (required for a new install): a name or an
#                      address — noc.example.com, 203.0.113.10, https://[2001:db8::10]:8443
#   --listen ADDR:PORT where the devices send their traps (default 0.0.0.0:162)
#   --token-file PATH  read the token from this file instead of asking for it
#   --sha256 HEX       the SHA-256 the console shows for the proxy: the download must match it
#   --ca-file PATH     the CA that signs the appliance's certificate, when it is not a public CA's
#   --uninstall        stop and remove the service and the program (keeps configuration and buffer)
#   --purge            with --uninstall: remove the configuration, the token and the buffer too
#
# Needs: root, systemd, Python 3.10 or newer (python3), curl or wget.
set -eu

PREFIX=/opt/netcorenoc-proxy
ETC=/etc/netcorenoc-proxy
DATA=/var/lib/netcorenoc-proxy
LOGS=/var/log/netcorenoc-proxy
UNIT=/etc/systemd/system/netcorenoc-proxy.service
WRAPPER=/usr/local/bin/netcorenoc-proxy
USER_NAME=netcorenoc-proxy

SERVER="" LISTEN="0.0.0.0:162" TOKEN_FILE="" SHA256="" CA_FILE="" UNINSTALL=0 PURGE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --server) SERVER="${2:-}"; shift 2 ;;
    --listen) LISTEN="${2:-}"; shift 2 ;;
    --token-file) TOKEN_FILE="${2:-}"; shift 2 ;;
    --sha256) SHA256="${2:-}"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    --purge) PURGE=1; shift ;;
    --ca-file) CA_FILE="${2:-}"; shift 2 ;;
    -h|--help) sed -n '2,26p' "$0"; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1m==>\033[0m %s\n' "$*"; }
die() { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run it as root: sudo sh install.sh ..."
command -v systemctl >/dev/null 2>&1 || die "systemd is needed (see the README for running it in Docker)"

if [ "$UNINSTALL" -eq 1 ]; then
  say "Stopping and removing the service"
  systemctl disable --now netcorenoc-proxy 2>/dev/null || true
  rm -f "$UNIT" "$WRAPPER"
  rm -rf "$PREFIX"
  systemctl daemon-reload
  if [ "$PURGE" -eq 1 ]; then
    say "Removing the configuration, the token, the buffer and the log"
    rm -rf "$ETC" "$DATA" "$LOGS"
    userdel "$USER_NAME" 2>/dev/null || true
  else
    echo "Kept: $ETC (configuration and token), $DATA (buffer), $LOGS. Remove them with --purge."
  fi
  exit 0
fi

PYTHON=""
for candidate in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python3.10; do
  path=$(command -v "$candidate" 2>/dev/null || true)
  if [ -n "$path" ] && "$path" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PYTHON="$path"; break
  fi
done
[ -n "$PYTHON" ] || die "Python 3.10 or newer is needed: apt install python3 / dnf install python3"

if [ -z "$SERVER" ] && [ -f "$ETC/proxy.conf" ]; then
  SERVER=$(sed -n 's/^server *= *//p' "$ETC/proxy.conf" | head -n 1)
fi
# An upgrade downloads through the CA the proxy already trusts, unless another is given.
if [ -z "$CA_FILE" ] && [ -f "$ETC/proxy.conf" ]; then
  CA_FILE=$(sed -n 's/^ca_file *= *//p' "$ETC/proxy.conf" | head -n 1)
fi
[ -n "$SERVER" ] || die "name the appliance: --server https://noc.example.com"
# A bare name or address means https://; a bare IPv6 address is bracketed (2001:db8::10).
case "$SERVER" in
  *://*) ;;
  \[*) SERVER="https://$SERVER" ;;
  *:*:*) SERVER="https://[$SERVER]" ;;
  *) SERVER="https://$SERVER" ;;
esac
SERVER=${SERVER%/}
# Only the characters a URL of this shape needs: nothing that a shell, sed or the unit could read
# as more than a URL.
printf '%s' "$SERVER" | grep -Eq '^https?://([A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?$' \
  || die "--server $SERVER is not a URL of the form https://name[:port] or https://[IPv6]:port"
case "$SERVER" in
  https://*) ;;
  http://localhost|http://localhost[:/]*|http://127.0.0.1|http://127.0.0.1[:/]*|http://\[::1\]|http://\[::1\][:/]*) ;;
  *) die "--server must be https:// — the token travels with every batch (http:// only for this host)" ;;
esac
printf '%s' "$LISTEN" | grep -Eq '^([0-9.]+|\[[0-9A-Fa-f:.]+\]):[0-9]{1,5}$' \
  || die "--listen $LISTEN: write it as address:port, such as 0.0.0.0:162 or [::]:162"
if [ -n "$CA_FILE" ]; then
  [ -r "$CA_FILE" ] || die "--ca-file $CA_FILE: no such file"
  grep -q 'BEGIN CERTIFICATE' "$CA_FILE" || die "--ca-file $CA_FILE: not a PEM certificate"
fi

fetch() {  # fetch URL FILE — encrypted (unless to this host), the CA given if any, TLS 1.2+
  case "$1" in https://*) proto='=https' ;; *) proto='=http' ;; esac
  if command -v curl >/dev/null 2>&1; then
    if [ -n "$CA_FILE" ]; then curl -fsSL --proto "$proto" --tlsv1.2 --cacert "$CA_FILE" -o "$2" "$1"
    else curl -fsSL --proto "$proto" --tlsv1.2 -o "$2" "$1"; fi
  elif command -v wget >/dev/null 2>&1; then
    set -- "$1" "$2"
    [ "$proto" = '=https' ] && set -- "$@" --https-only
    [ -n "$CA_FILE" ] && set -- "$@" --ca-certificate="$CA_FILE"
    url=$1 out=$2; shift 2
    wget -q "$@" -O "$out" "$url"
  else die "curl or wget is needed"; fi
}

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
say "Downloading the proxy from $SERVER"
fetch "$SERVER/proxy/netcorenoc-proxy.pyz" "$WORK/netcorenoc-proxy.pyz" \
  || die "cannot download from $SERVER/proxy/ — is the address right, and does a firewall allow HTTPS to it?"
fetch "$SERVER/proxy/netcorenoc-proxy.service" "$WORK/netcorenoc-proxy.service"
fetch "$SERVER/proxy/SHA256SUMS" "$WORK/SHA256SUMS"
GOT=$(sha256sum "$WORK/netcorenoc-proxy.pyz" | cut -d' ' -f1)
WANT=$(sed -n 's/^\([0-9a-f]\{64\}\)  netcorenoc-proxy.pyz$/\1/p' "$WORK/SHA256SUMS")
[ "$GOT" = "$WANT" ] || die "the download is damaged (SHA-256 $GOT, expected $WANT)"
if [ -n "$SHA256" ] && [ "$GOT" != "$SHA256" ]; then
  die "the download's SHA-256 is $GOT, not the $SHA256 you gave: do not install it"
fi
if [ -n "$SHA256" ]; then
  say "Verified: SHA-256 $GOT — the one the broker's page shows"
else
  say "SHA-256 $GOT — compare it with the broker's page (next time: --sha256 does it for you)"
fi

say "Creating the user $USER_NAME and its directories"
if ! id "$USER_NAME" >/dev/null 2>&1; then
  useradd --system --no-create-home --home-dir "$DATA" --shell /usr/sbin/nologin "$USER_NAME" 2>/dev/null \
    || useradd -r -M -d "$DATA" -s /sbin/nologin "$USER_NAME"
fi
install -d -m 0755 -o root -g root "$PREFIX"
install -d -m 0750 -o root -g "$USER_NAME" "$ETC"
install -d -m 0700 -o "$USER_NAME" -g "$USER_NAME" "$DATA"
install -d -m 0750 -o "$USER_NAME" -g "$USER_NAME" "$LOGS"
install -m 0644 -o root -g root "$WORK/netcorenoc-proxy.pyz" "$PREFIX/netcorenoc-proxy.pyz"
if [ -n "$CA_FILE" ] && [ "$CA_FILE" != "$ETC/ca.pem" ]; then
  install -m 0644 -o root -g root "$CA_FILE" "$ETC/ca.pem"
fi

if [ ! -f "$ETC/proxy.conf" ]; then
  fetch "$SERVER/proxy/proxy.conf" "$WORK/proxy.conf"
  CA_LINE=""
  [ -n "$CA_FILE" ] && CA_LINE="$ETC/ca.pem"
  sed -e "s|^server = .*|server = $SERVER|" -e "s|^listen = .*|listen = $LISTEN|" \
    -e "s|^ca_file =.*|ca_file = $CA_LINE|" \
    "$WORK/proxy.conf" > "$WORK/proxy.conf.new"
  install -m 0640 -o root -g "$USER_NAME" "$WORK/proxy.conf.new" "$ETC/proxy.conf"
  say "Wrote $ETC/proxy.conf"
else
  say "Kept the existing $ETC/proxy.conf"
  if [ -n "$CA_FILE" ] && [ "$CA_FILE" != "$ETC/ca.pem" ]; then
    sed -i "s|^ca_file =.*|ca_file = $ETC/ca.pem|" "$ETC/proxy.conf"
    say "ca_file = $ETC/ca.pem"
  fi
fi

TOKEN="$ETC/proxy.token"
if [ -n "$TOKEN_FILE" ]; then
  install -m 0600 -o "$USER_NAME" -g "$USER_NAME" "$TOKEN_FILE" "$TOKEN"
elif [ ! -s "$TOKEN" ]; then
  echo
  echo "Paste the broker's token (NetCoreNOC → the broker → Administer → New token)."
  printf "It starts with ncp_ and is not shown as you paste it: "
  stty -echo 2>/dev/null || true
  read -r VALUE
  stty echo 2>/dev/null || true
  echo
  case "$VALUE" in ncp_*) ;; *) die "that is not a proxy token (it starts with ncp_)" ;; esac
  umask 077
  printf '%s\n' "$VALUE" > "$WORK/token"
  install -m 0600 -o "$USER_NAME" -g "$USER_NAME" "$WORK/token" "$TOKEN"
  VALUE=""
fi
chown "$USER_NAME:$USER_NAME" "$TOKEN"; chmod 0600 "$TOKEN"

# -I: isolated — no PYTHONPATH, no user site-packages, nothing from the current directory.
printf '#!/bin/sh\nexec %s -I %s/netcorenoc-proxy.pyz --config %s/proxy.conf "$@"\n' "$PYTHON" "$PREFIX" "$ETC" > "$WRAPPER"
chmod 0755 "$WRAPPER"
sed "s|@PYTHON@|$PYTHON|" "$WORK/netcorenoc-proxy.service" > "$UNIT"
chmod 0644 "$UNIT"

if systemctl is-active --quiet snmptrapd 2>/dev/null; then
  echo "note: snmptrapd is running and may hold UDP 162: systemctl disable --now snmptrapd"
fi
say "Starting the service"
systemctl daemon-reload
systemctl enable netcorenoc-proxy >/dev/null 2>&1
systemctl restart netcorenoc-proxy
sleep 3

say "Testing every step to the server"
"$WRAPPER" test || true

PORT=${LISTEN##*:}
cat <<EOF

Installed. What next:
  * NetCoreNOC → the broker's page: it shows the proxy connected, and the test above.
  * Point the devices' SNMP traps at this host, UDP $PORT. If a firewall runs here, allow it:
      ufw allow $PORT/udp      or      firewall-cmd --permanent --add-port=$PORT/udp && firewall-cmd --reload
  * netcorenoc-proxy status    what it received, forwarded and keeps on disk
  * netcorenoc-proxy test      every step again, ending in one RESULT line
  * netcorenoc-proxy report    one page to send to the NOC (never contains the token)
  * Log: $LOGS/proxy.log  (start-up errors: journalctl -u netcorenoc-proxy)
EOF
