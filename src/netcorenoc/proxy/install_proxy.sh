#!/bin/sh
# NetCoreNOC proxy — installs the proxy alone on this host, and nothing else (ADR #562).
#
#   curl -fsSL https://raw.githubusercontent.com/leonardoSaaads/NetCoreNOC/main/src/netcorenoc/proxy/install_proxy.sh | sh
#
# It asks for the appliance's address and the broker's token. The broker's page gives one command
# with both filled in, from the appliance itself:
#
#   curl -fsSL https://noc.example.com/proxy/install.sh | NETCORENOC_PROXY_TOKEN='ncp_…' sh -s -- --server https://noc.example.com
#
# The program always comes from the appliance named, so the two always agree. It runs as the systemd
# service `netcorenoc-proxy`, or — with --docker, or on a host without systemd or Python 3.10 — as
# a container of that name. Run it again to upgrade: the settings, the token and the buffer stay.
#
# Options:
#   --server URL       the NetCoreNOC appliance: a name or an address — noc.example.com,
#                      203.0.113.10, https://[2001:db8::10]:8443
#   --docker           run it as a container; --systemd: as a service (default: what this host has)
#   --listen ADDR:PORT where the devices send their traps (default 0.0.0.0:162)
#   --token-file PATH  read the token from this file instead of asking for it
#   --ca-file PATH     the CA that signs the appliance's certificate, when it is not a public CA's
#   --pin sha256//KEY  the appliance's own key, for a certificate it signed itself (the broker's
#                      page fills it in): a server with any other key is refused
#   --sha256 HEX       the SHA-256 the console shows for the proxy: the download must match it
#   --uninstall        stop and remove the proxy (keeps its settings and its buffer)
#   --purge            with --uninstall: remove the settings, the token and the buffer too
#
# The token is read from NETCORENOC_PROXY_TOKEN, --token-file or the terminal: never from an option,
# which every user of this host could read. Needs curl or wget, and root for the parts that say so.
set -eu

NAME=netcorenoc-proxy
PREFIX=/opt/netcorenoc-proxy
ETC=/etc/netcorenoc-proxy
DATA=/var/lib/netcorenoc-proxy
LOGS=/var/log/netcorenoc-proxy
UNIT=/etc/systemd/system/netcorenoc-proxy.service
WRAPPER=/usr/local/bin/netcorenoc-proxy
BOX_USER=10162 # the image's own user (packaging/Dockerfile)

SERVER="" LISTEN="" TOKEN_FILE="" SHA256="" CA_FILE="" PIN="" MODE="" UNINSTALL=0 PURGE=0
WORK="" SUDO="" PYTHON="" PORT=""

if [ -t 1 ]; then BOLD=$(printf '\033[1m') RED=$(printf '\033[31m') GREEN=$(printf '\033[32m') OFF=$(printf '\033[0m')
else BOLD="" RED="" GREEN="" OFF=""; fi
say() { printf '%s==>%s %s\n' "$BOLD" "$OFF" "$*"; }
ok() { printf ' %s✓%s  %s\n' "$GREEN" "$OFF" "$*"; }
note() { printf ' !  %s\n' "$*"; }
die() { printf '%serror:%s %s\n' "$RED" "$OFF" "$*" >&2; exit 1; }
has() { command -v "$1" >/dev/null 2>&1; }

usage() {
  cat <<'EOF'
NetCoreNOC proxy installer
  --server URL        the NetCoreNOC appliance, https://noc.example.com
  --docker, --systemd how it runs (default: what this host has)
  --listen ADDR:PORT  where the devices send their traps (default 0.0.0.0:162)
  --token-file PATH   the broker's token (or NETCORENOC_PROXY_TOKEN; else it is asked for)
  --ca-file PATH      a private CA that signs the appliance's certificate
  --pin sha256//KEY   the key of an appliance that signed its own certificate
  --sha256 HEX        the proxy's SHA-256, as the console shows it
  --uninstall [--purge]
EOF
}

options() {
  while [ $# -gt 0 ]; do
    case "$1" in
      --server) SERVER="${2:-}"; shift 2 ;;
      --listen) LISTEN="${2:-}"; shift 2 ;;
      --token-file) TOKEN_FILE="${2:-}"; shift 2 ;;
      --sha256) SHA256="${2:-}"; shift 2 ;;
      --ca-file) CA_FILE="${2:-}"; shift 2 ;;
      --pin) PIN="${2:-}"; shift 2 ;;
      --docker) MODE=docker; shift ;;
      --systemd) MODE=systemd; shift ;;
      --uninstall) UNINSTALL=1; shift ;;
      --purge) PURGE=1; shift ;;
      -h | --help) usage; exit 0 ;;
      *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
  done
}

# as_root COMMAND … — as root, through sudo or doas when this user is not. Only the commands that
# need it: the downloads and the checks run as whoever started this.
as_root() {
  if [ "$(id -u)" -eq 0 ]; then "$@"
  elif has sudo; then sudo "$@"
  elif has doas; then doas "$@"
  else die "root is needed to install: run this as root"; fi
}

# The terminal, even when this script itself arrives on standard input (curl … | sh).
terminal() { (: </dev/tty) 2>/dev/null; }

ask() { # ask TEXT — the answer on standard output
  terminal || die "$1: give it as an option (see --help) — there is no terminal to ask on"
  printf '%s: ' "$1" >/dev/tty
  read -r answer </dev/tty
  printf '%s' "$answer"
}

ask_token() {
  terminal || die "the broker's token is needed: NETCORENOC_PROXY_TOKEN or --token-file"
  printf "Paste the broker's token (NetCoreNOC → the broker → New token; it is not shown): " >/dev/tty
  stty -echo </dev/tty 2>/dev/null || true
  read -r answer </dev/tty || answer=""
  stty echo </dev/tty 2>/dev/null || true
  echo >/dev/tty
  printf '%s\n' "$answer"
}

# kept KEY — the setting this host already has, so that running it again needs nothing typed again.
kept() {
  if [ "$MODE" = docker ]; then
    dock container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$NAME" 2>/dev/null \
      | sed -n "s/^NETCORENOC_PROXY_$(printf '%s' "$1" | tr '[:lower:]' '[:upper:]')=//p"
  elif [ -d "$ETC" ]; then as_root sed -n "s/^$1 *= *//p" "$ETC/proxy.conf" 2>/dev/null | head -n 1; fi
}

# The certificate this host already trusts for the appliance, as a file this user can read.
kept_ca() {
  file=$(kept ca_file)
  [ -n "$file" ] || return 0
  if [ "$MODE" = docker ]; then dock cp "$NAME:$file" "$WORK/kept.pem" >/dev/null 2>&1 || return 0
  else as_root cat "$file" >"$WORK/kept.pem" || return 0; fi
  CA_FILE="$WORK/kept.pem"
}

address() {
  [ -n "$SERVER" ] || SERVER=$(kept server)
  [ -n "$LISTEN" ] || LISTEN=$(kept listen)
  [ -n "$CA_FILE" ] || [ -n "$PIN" ] || kept_ca
  [ -n "$SERVER" ] || SERVER=$(ask "The NetCoreNOC appliance's address (https://noc.example.com)")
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
    http://localhost | http://localhost[:/]* | http://127.0.0.1 | http://127.0.0.1[:/]* | http://\[::1\] | http://\[::1\][:/]*) ;;
    *) die "--server must be https:// — the token travels with every batch (http:// only for this host)" ;;
  esac
  LISTEN=${LISTEN:-0.0.0.0:162}
  printf '%s' "$LISTEN" | grep -Eq '^([0-9.]+|\[[0-9A-Fa-f:.]+\]):[0-9]{1,5}$' \
    || die "--listen $LISTEN: write it as address:port, such as 0.0.0.0:162 or [::]:162"
  PORT=${LISTEN##*:}
  if [ -n "$PIN" ]; then
    printf '%s' "$PIN" | grep -Eq '^sha256//[A-Za-z0-9+/]{43}=$' || die "--pin: write it as sha256//…, as the broker's page shows it"
  fi
  if [ -n "$CA_FILE" ]; then
    [ -r "$CA_FILE" ] || die "--ca-file $CA_FILE: no such file"
    grep -q 'BEGIN CERTIFICATE' "$CA_FILE" || die "--ca-file $CA_FILE: not a PEM certificate"
  fi
}

# fetch PATH FILE — from the appliance: encrypted (unless it is this host), and only from the
# server the certificate, the CA given or the pin names.
fetch() {
  proto='=https'
  case "$SERVER" in http://*) proto='=http' ;; esac
  if has curl; then
    set -- "$SERVER$1" "$2" -fsSL --proto "$proto" --tlsv1.2 --connect-timeout 10
    if [ -n "$PIN" ]; then set -- "$@" -k --pinnedpubkey "$PIN"
    elif [ -n "$CA_FILE" ]; then set -- "$@" --cacert "$CA_FILE"; fi
    url=$1 out=$2
    shift 2
    curl "$@" -o "$out" "$url"
  elif has wget; then
    set -- "$SERVER$1" "$2" -q
    [ "$proto" = '=https' ] && set -- "$@" --https-only
    if [ -n "$PIN" ]; then set -- "$@" --no-check-certificate --pinnedpubkey="$PIN"
    elif [ -n "$CA_FILE" ]; then set -- "$@" --ca-certificate="$CA_FILE"; fi
    url=$1 out=$2
    shift 2
    wget "$@" -O "$out" "$url"
  else die "curl or wget is needed"; fi
}

digest() { if has sha256sum; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

download() { # download FILE … — each one checked against the sums the appliance publishes
  say "Downloading the proxy from $SERVER"
  code=0
  fetch /proxy/SHA256SUMS "$WORK/SHA256SUMS" 2>"$WORK/why" || code=$?
  case $code in
    0) ;;
    60 | 77) die "$SERVER has a certificate this host does not trust: copy the command from the broker's page again (it names the key), or add --ca-file ca.pem" ;;
    90) die "$SERVER is not the appliance the command was copied from: its key is another one. Do not install from it" ;;
    *) die "cannot reach $SERVER — $(tail -n 1 "$WORK/why"). Is the address right as seen from this host, and does a firewall allow it?" ;;
  esac
  for file in "$@"; do
    fetch "/proxy/$file" "$WORK/$file" || die "cannot download $SERVER/proxy/$file"
    got=$(digest "$WORK/$file")
    want=$(sed -n "s/^\([0-9a-f]\{64\}\)  $file\$/\1/p" "$WORK/SHA256SUMS")
    [ "$got" = "$want" ] || die "$file is damaged (SHA-256 $got, expected $want)"
  done
  got=$(digest "$WORK/netcorenoc-proxy.pyz")
  if [ -n "$SHA256" ] && [ "$got" != "$SHA256" ]; then
    die "the download's SHA-256 is $got, not the $SHA256 you gave: do not install it"
  fi
  if [ -n "$PIN" ]; then # its own certificate, over the channel just proved: trusted from now on
    fetch /proxy/ca.pem "$WORK/ca.pem" || die "$SERVER did not give its certificate"
    CA_FILE="$WORK/ca.pem"
  fi
  ok "checked: SHA-256 $got"
}

# The token given with the command, into $WORK/token: checked before anything is downloaded.
given_token() {
  if [ -n "${NETCORENOC_PROXY_TOKEN:-}" ]; then
    printf '%s\n' "$NETCORENOC_PROXY_TOKEN" >"$WORK/token"
    unset NETCORENOC_PROXY_TOKEN
  elif [ -n "$TOKEN_FILE" ]; then cat "$TOKEN_FILE" >"$WORK/token" || die "--token-file $TOKEN_FILE cannot be read"
  else return 0; fi
  check_token
}

check_token() {
  grep -Eq '^ncp_[A-Za-z0-9_-]{16,}[[:space:]]*$' "$WORK/token" \
    || die "that is not a broker's token: it starts with ncp_ and is about 47 characters (the broker's page → New token)"
}

token() { # token PRESENT — asked for when none was given and this host has none
  [ -s "$WORK/token" ] || [ "$1" = yes ] && return 0
  ask_token >"$WORK/token"
  check_token
}

find_python() {
  for candidate in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python3.10; do
    path=$(command -v "$candidate" 2>/dev/null || true)
    if [ -n "$path" ] && "$path" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      PYTHON="$path"
      return 0
    fi
  done
  return 1
}

# A service needs a unit directory that can be written: NixOS declares its units instead.
systemd_here() { [ -d /run/systemd/system ] && [ ! -e /etc/NIXOS ]; }

docker_here() {
  has docker || return 1
  if docker info >/dev/null 2>&1; then SUDO=""
  elif as_root docker info >/dev/null 2>&1; then SUDO="sudo "
  else return 1; fi
}
dock() { if [ -n "$SUDO" ]; then as_root docker "$@"; else docker "$@"; fi; }

choose() {
  if [ "$MODE" = docker ]; then docker_here || die "Docker is not running here (docker info fails)"
  elif [ "$MODE" = systemd ]; then
    systemd_here || die "this host has no systemd to install a service in: use --docker"
    find_python || die "Python 3.10 or newer is needed (apt install python3, dnf install python3), or use --docker"
  elif systemd_here && find_python; then MODE=systemd
  elif docker_here; then MODE=docker
  elif systemd_here; then die "install Python 3.10 or newer (apt install python3, dnf install python3) or Docker, then run this again"
  else die "this host has neither systemd nor Docker: install Docker, then run this again"; fi
}

# waiting COMMAND … — until the proxy started answers `status`, at most 15 s
waiting() {
  tries=0
  while [ $tries -lt 15 ]; do
    "$@" >/dev/null 2>&1 && return 0
    tries=$((tries + 1))
    sleep 1
  done
  return 0
}

as_service() {
  if docker_here && dock container inspect "$NAME" >/dev/null 2>&1; then
    die "a container named $NAME already runs the proxy here: keep it with --docker, or remove it with --uninstall"
  fi
  download netcorenoc-proxy.pyz netcorenoc-proxy.service proxy.conf
  present=no
  as_root test -s "$ETC/proxy.token" && present=yes
  token $present

  say "Installing the service $NAME"
  if ! id "$NAME" >/dev/null 2>&1; then
    as_root useradd --system --no-create-home --home-dir "$DATA" --shell /usr/sbin/nologin "$NAME" 2>/dev/null \
      || as_root useradd -r -M -d "$DATA" -s /sbin/nologin "$NAME"
  fi
  as_root install -d -m 0755 -o root -g root "$PREFIX"
  as_root install -d -m 0750 -o root -g "$NAME" "$ETC"
  as_root install -d -m 0700 -o "$NAME" -g "$NAME" "$DATA"
  as_root install -d -m 0750 -o "$NAME" -g "$NAME" "$LOGS"
  as_root install -m 0644 -o root -g root "$WORK/netcorenoc-proxy.pyz" "$PREFIX/netcorenoc-proxy.pyz"
  ca=""
  if [ -n "$CA_FILE" ]; then
    ca="$ETC/ca.pem"
    [ "$CA_FILE" = "$ca" ] || as_root install -m 0644 -o root -g root "$CA_FILE" "$ca"
  fi
  # What was asked for now, over the settings this host already has.
  as_root test -f "$ETC/proxy.conf" && as_root cat "$ETC/proxy.conf" >"$WORK/proxy.conf"
  sed -e "s|^server *=.*|server = $SERVER|" -e "s|^listen *=.*|listen = $LISTEN|" \
    -e "s|^ca_file *=.*|ca_file = $ca|" "$WORK/proxy.conf" >"$WORK/proxy.conf.new"
  as_root install -m 0640 -o root -g "$NAME" "$WORK/proxy.conf.new" "$ETC/proxy.conf"
  if [ -s "$WORK/token" ]; then
    as_root install -m 0600 -o "$NAME" -g "$NAME" "$WORK/token" "$ETC/proxy.token"
  fi

  # -I: isolated — no PYTHONPATH, no user site-packages, nothing from the current directory.
  printf '#!/bin/sh\nexec %s -I %s/netcorenoc-proxy.pyz --config %s/proxy.conf "$@"\n' "$PYTHON" "$PREFIX" "$ETC" >"$WORK/wrapper"
  as_root install -m 0755 -o root -g root "$WORK/wrapper" "$WRAPPER"
  sed "s|@PYTHON@|$PYTHON|" "$WORK/netcorenoc-proxy.service" >"$WORK/unit"
  as_root install -m 0644 -o root -g root "$WORK/unit" "$UNIT"
  if systemctl is-active --quiet snmptrapd 2>/dev/null; then
    note "snmptrapd is running and may hold UDP $PORT: sudo systemctl disable --now snmptrapd"
  fi
  as_root systemctl daemon-reload
  as_root systemctl enable "$NAME" >/dev/null 2>&1
  as_root systemctl restart "$NAME"
  RUN="sudo netcorenoc-proxy" LOG="sudo tail -f $LOGS/proxy.log"
  waiting as_root "$WRAPPER" status
  finish as_root "$WRAPPER" test
}

as_container() {
  [ -e "$UNIT" ] && die "the service $NAME already runs the proxy here: keep it with --systemd, or remove it with --uninstall"
  download netcorenoc-proxy.pyz Dockerfile
  volume=$NAME
  say "Building the image $NAME"
  mkdir "$WORK/image"
  cp "$WORK/netcorenoc-proxy.pyz" "$WORK/Dockerfile" "$WORK/image/"
  dock build -t "$NAME" --build-arg "PROXY_SHA256=$(digest "$WORK/netcorenoc-proxy.pyz")" \
    "$WORK/image" >"$WORK/build.log" 2>&1 || { tail -n 20 "$WORK/build.log" >&2; die "docker build failed"; }
  ok "built"

  # inside COMMAND — in the proxy's volume, as the proxy's user, with nothing else
  inside() { dock run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    -v "$volume:$DATA" --entrypoint sh "$NAME" -c "$1"; }
  present=no
  inside "test -s $DATA/proxy.token" </dev/null && present=yes
  token $present
  if [ -s "$WORK/token" ]; then
    inside "exec python3 -I $PREFIX/netcorenoc-proxy.pyz --server http://localhost --token-file $DATA/proxy.token token" \
      <"$WORK/token" >/dev/null || die "the token could not be saved in the volume $volume"
  fi
  set -- -e "NETCORENOC_PROXY_SERVER=$SERVER"
  if [ -n "$CA_FILE" ]; then
    inside "cat > $DATA/ca.pem" <"$CA_FILE" || die "the certificate could not be saved in the volume $volume"
    set -- "$@" -e "NETCORENOC_PROXY_CA_FILE=$DATA/ca.pem"
  fi

  # The device's address is the device: host networking keeps it. Where Docker itself runs behind
  # an address translation (rootless, Docker Desktop) a port is published instead, and it says so.
  kind=$(dock info -f '{{.OperatingSystem}} {{.SecurityOptions}}' 2>/dev/null || true)
  case "$kind" in
    *"Docker Desktop"* | *name=rootless*)
      set -- "$@" -p "$PORT:1162/udp"
      note "this Docker rewrites the senders' addresses: every device would look like one. Use a Linux host with Docker as root for more than a trial"
      ;;
    *)
      set -- "$@" --network host -e "NETCORENOC_PROXY_LISTEN=$LISTEN"
      if [ "$PORT" -lt 1024 ]; then # bound as root with one capability, then given up for good
        set -- "$@" --user 0 -e "NETCORENOC_PROXY_RUN_AS=$BOX_USER" \
          --cap-add NET_BIND_SERVICE --cap-add SETUID --cap-add SETGID
      fi
      ;;
  esac
  [ "$(dock info -f '{{.LoggingDriver}}' 2>/dev/null)" = json-file ] \
    && set -- "$@" --log-opt max-size=10m --log-opt max-file=3

  say "Starting the container $NAME"
  dock stop "$NAME" >/dev/null 2>&1 || true
  dock rm "$NAME" >/dev/null 2>&1 || true
  dock run -d --name "$NAME" --restart unless-stopped --read-only --cap-drop ALL \
    --security-opt no-new-privileges -v "$volume:$DATA" "$@" "$NAME" >/dev/null \
    || die "docker run failed"
  RUN="${SUDO}docker exec $NAME $NAME" LOG="${SUDO}docker logs -f $NAME"
  waiting dock exec "$NAME" "$NAME" status
  finish dock exec "$NAME" "$NAME" test
}

finish() { # finish TEST … — every step to the appliance, then what is left to do
  say "Testing every step to $SERVER"
  result="Installed"
  "$@" || result="Installed, and it keeps trying: the RESULT line above says what to correct"
  echo
  printf '%s%s.%s Send your devices'"'"' SNMP traps to this host, UDP %s.\n' "$BOLD" "$result" "$OFF" "$PORT"
  if has ufw && as_root ufw status 2>/dev/null | grep -q '^Status: active'; then
    echo "  Firewall   sudo ufw allow $PORT/udp"
  elif has firewall-cmd && as_root firewall-cmd --state >/dev/null 2>&1; then
    echo "  Firewall   sudo firewall-cmd --permanent --add-port=$PORT/udp && sudo firewall-cmd --reload"
  elif [ -e /etc/NIXOS ]; then
    echo "  Firewall   networking.firewall.allowedUDPPorts = [ $PORT ];   (configuration.nix)"
  fi
  echo "  Check      $RUN test"
  echo "  New token  $(printf '%s' "$RUN" | sed 's/docker exec /docker exec -it /') token"
  echo "  Log        $LOG"
}

uninstall() {
  found=0
  if [ -e "$UNIT" ]; then
    found=1
    say "Removing the service"
    as_root systemctl disable --now "$NAME" 2>/dev/null || true
    as_root rm -f "$UNIT" "$WRAPPER"
    as_root rm -rf "$PREFIX"
    as_root systemctl daemon-reload
    [ "$PURGE" -eq 1 ] || echo "Kept: $ETC (settings and token), $DATA (buffer), $LOGS. Remove them with --purge."
  fi
  if [ "$PURGE" -eq 1 ] && as_root test -d "$ETC"; then
    found=1
    say "Removing the settings, the token, the buffer and the log"
    as_root rm -rf "$ETC" "$DATA" "$LOGS"
    as_root userdel "$NAME" 2>/dev/null || true
  fi
  if docker_here && dock container inspect "$NAME" >/dev/null 2>&1; then
    found=1
    say "Removing the container"
    dock stop "$NAME" >/dev/null
    dock rm "$NAME" >/dev/null
    [ "$PURGE" -eq 1 ] || echo "Kept: the volume $NAME (token and buffer). Remove it with --purge."
  fi
  if [ "$PURGE" -eq 1 ] && docker_here; then
    dock volume rm "$NAME" >/dev/null 2>&1 && found=1
    dock image rm "$NAME" >/dev/null 2>&1 || true
  fi
  if [ $found -eq 1 ]; then ok "removed"; else echo "There is no NetCoreNOC proxy on this host."; fi
}

main() {
  options "$@"
  if [ "$UNINSTALL" -eq 1 ]; then uninstall; return 0; fi
  umask 077
  WORK=$(mktemp -d)
  trap 'rm -rf "$WORK"' EXIT
  trap 'exit 130' INT TERM
  given_token
  choose
  address
  if [ "$MODE" = docker ]; then as_container; else as_service; fi
}

# The last line: a download cut short on the way defines functions and runs nothing.
main "$@"
