# shellcheck shell=bash
# Settings at install time (ADR #554): the appliance's environment variables an installer may set
# (docs/configure.md). Only what the installer does not decide itself — not the ports, TLS, the
# database or the keys — and never a secret: a secret is a file (*_FILE) or the console's.
#
#   --env NAME=VALUE   repeatable; the NETCORENOC_ prefix may be left out; NAME= removes one
#   the advanced settings step, when the installer asks its questions
#
# They are kept in the state folder (settings.env), so a run that names none keeps them, and
# written where each deployment reads them: Compose's override, the chart's values.

declare -A SETTINGS=()
SETTINGS_ARGS=()
SETTINGS_WHY=""
SETTINGS_NAMES="ALLOWLIST TRUSTED_PROXIES RETENTION_DAYS AUDIT_RETENTION_DAYS REARM_S KPI_TARGET_S KPI_LIMIT_S NOC_CHECK_S SPOOL_MAX_MB DB_READERS DB_STATEMENT_CACHE DB_CONNECT_TIMEOUT_S DB_TCP_USER_TIMEOUT_S LOG_JSON"

# settings::_kind NAME — how its value is checked; nothing for a name not taken here.
settings::_kind() {
  case $1 in
    ALLOWLIST | TRUSTED_PROXIES) echo cidrs ;;
    RETENTION_DAYS | AUDIT_RETENTION_DAYS | KPI_TARGET_S | KPI_LIMIT_S | SPOOL_MAX_MB | \
      DB_CONNECT_TIMEOUT_S | DB_TCP_USER_TIMEOUT_S) echo positive ;;
    REARM_S | NOC_CHECK_S) echo zero-or-more ;;
    DB_READERS) echo "count 1 64" ;;
    DB_STATEMENT_CACHE) echo "count 0 100000" ;;
    LOG_JSON) echo flag ;;
  esac
}

# settings::_address TEXT — an IPv4 or IPv6 address, with or without a prefix length.
settings::_address() {
  local addr=${1%/*} bits="" octet
  [[ $1 == */* ]] && bits=${1##*/}
  if [[ $addr =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; then
    for octet in ${addr//./ }; do [ "$((10#$octet))" -le 255 ] || return 1; done
    [ -z "$bits" ] || { [[ $bits =~ ^[0-9]{1,2}$ ]] && [ "$bits" -le 32 ]; }
  elif [[ $addr =~ ^[0-9A-Fa-f:]+$ ]] && [[ $addr == *:* ]]; then
    [ -z "$bits" ] || { [[ $bits =~ ^[0-9]{1,3}$ ]] && [ "$bits" -le 128 ]; }
  else
    return 1
  fi
}

# settings::check NAME VALUE — why it may not be set (printed), or nothing.
settings::check() {
  local name=$1 value=$2 kind item lo hi
  kind=$(settings::_kind "$name")
  if [ -z "$kind" ]; then
    case $name in
      *PASSWORD* | *SECRET* | *TOKEN* | *KEY* | *_FILE)
        echo "$name holds a secret or names the installer's own files: never a setting given here" ;;
      DATA_DIR | SPOOL_DIR | TRAP_* | HTTP_* | TLS_* | DATABASE_* | DB_SCHEMA | DB_*_ROLE | KUBE_* | \
        STANDBY | WATCHDOG_S | INGEST_PROCESSES)
        echo "$name is the installer's to set (by its own questions, or the deployment's shape)" ;;
      *) echo "$name is not a setting taken here; these are: $SETTINGS_NAMES (docs/configure.md)" ;;
    esac
    return 0
  fi
  [ -n "$value" ] || return 0  # NAME= removes it
  case $kind in
    cidrs)
      local items=()
      IFS=',' read -ra items <<<"$value"
      for item in "${items[@]}"; do
        settings::_address "$item" || { echo "$name: \"$item\" is not an address or a CIDR (10.0.0.0/8, 2001:db8::/32)"; return 0; }
      done
      ;;
    positive)
      [[ $value =~ ^[0-9]+(\.[0-9]+)?$ ]] && awk -v v="$value" 'BEGIN {exit !(v > 0)}' ||
        echo "$name: a number above 0"
      ;;
    zero-or-more) [[ $value =~ ^[0-9]+(\.[0-9]+)?$ ]] || echo "$name: a number, 0 or more" ;;
    count*)
      read -r _ lo hi <<<"$kind"
      [[ $value =~ ^[0-9]{1,6}$ ]] && [ "$value" -ge "$lo" ] && [ "$value" -le "$hi" ] ||
        echo "$name: a whole number from $lo to $hi"
      ;;
    flag) case $value in 0 | 1) ;; *) echo "$name: 1 (on) or 0 (off)" ;; esac ;;
  esac
}

# settings::set NAME=VALUE — checked, then kept (an empty VALUE removes it). False when it may not
# be set, with why in SETTINGS_WHY.
settings::set() {
  local name=${1%%=*} value=${1#*=}
  SETTINGS_WHY=""
  [[ $1 == *=* ]] || { SETTINGS_WHY="$1: write it as NAME=VALUE"; return 1; }
  value=${value//[[:space:]]/}
  name=${name#NETCORENOC_}
  name=${name^^}
  SETTINGS_WHY=$(settings::check "$name" "$value")
  [ -z "$SETTINGS_WHY" ] || return 1
  if [ -n "$value" ]; then SETTINGS[$name]=$value; else unset "SETTINGS[$name]"; fi
}

# settings::load — what an earlier run kept, then the --env given now (they win).
settings::load() {
  local file=${CFG[state]}/settings.env line
  if [ -r "$file" ]; then
    while IFS= read -r line; do
      case $line in '' | '#'*) continue ;; esac
      settings::set "$line" || ui::warn "$file: $SETTINGS_WHY (left out)"
    done <"$file"
  fi
  for line in "${SETTINGS_ARGS[@]}"; do
    settings::set "$line" || ui::die "--env $line: $SETTINGS_WHY"
  done
  settings::_pair
}

# The appliance refuses a classification target later than its limit: said here, before anything.
settings::_pair() {
  local target=${SETTINGS[KPI_TARGET_S]:-60} limit=${SETTINGS[KPI_LIMIT_S]:-120}
  awk -v t="$target" -v l="$limit" 'BEGIN {exit !(t <= l)}' ||
    ui::die "KPI_TARGET_S=$target is later than KPI_LIMIT_S=$limit: the target is when a trap should be classified by, the limit the latest"
}

# settings::defaults — what the deployment's shape decides when nobody set it: on k3s the
# Gateway's proxies connect from k3s's pod network, whose forwarded addresses are believed.
settings::defaults() {
  if [ "${CFG[mode]}" = k3s ] && [ -z "${SETTINGS[TRUSTED_PROXIES]:-}" ]; then
    SETTINGS[TRUSTED_PROXIES]=10.42.0.0/16
  fi
  return 0
}

# settings::ask — the advanced settings step: asked only at a terminal, and only when wanted.
settings::ask() {
  ui::_interactive || return 0
  ui::confirm_no "Advanced settings now (which networks may send traps, how long data is kept, …)?" ||
    return 0
  local answer
  ui::hint "Empty keeps what is shown. docs/configure.md explains each setting."
  while :; do
    printf '%sNetworks allowed to send traps%s (CIDRs, comma-separated; empty: any) [%s]: ' "$_B" "$_N" \
      "${SETTINGS[ALLOWLIST]:-any}" >/dev/tty
    IFS= read -r answer </dev/tty || answer=""
    [ -n "$answer" ] || break
    settings::set "ALLOWLIST=$answer" && break
    ui::warn "$SETTINGS_WHY"
  done
  while :; do
    printf '%sDays of traps and alarms to keep%s [%s]: ' "$_B" "$_N" "${SETTINGS[RETENTION_DAYS]:-7}" >/dev/tty
    IFS= read -r answer </dev/tty || answer=""
    [ -n "$answer" ] || break
    settings::set "RETENTION_DAYS=$answer" && break
    ui::warn "$SETTINGS_WHY"
  done
  ui::hint "More: $SETTINGS_NAMES"
  while :; do
    printf '%sAnother setting%s as NAME=VALUE (empty: done): ' "$_B" "$_N" >/dev/tty
    IFS= read -r answer </dev/tty || answer=""
    [ -n "$answer" ] || break
    settings::set "$answer" || ui::warn "$SETTINGS_WHY"
  done
  settings::_pair
}

# settings::env — the settings as NETCORENOC_NAME=VALUE lines, sorted.
settings::env() {
  local name
  for name in "${!SETTINGS[@]}"; do printf 'NETCORENOC_%s=%s\n' "$name" "${SETTINGS[$name]}"; done | sort
}

settings::save() {
  { printf '# Written by deploy/install/netcorenoc-install (--env, or the advanced settings). No secret.\n'
    settings::env; } | sys::write "${CFG[state]}/settings.env" 0644
}

# settings::summary — for the plan: NAME=VALUE; NAME=VALUE (a value may hold commas).
settings::summary() {
  local list
  list=$(settings::env | sed 's/^NETCORENOC_//' | paste -sd';' - | sed 's/;/; /g')
  [ -z "$list" ] || printf '  %-10s %s\n' settings "$list"
}

# settings::compose — the override's `environment:` lines for the appliance's service.
settings::compose() {
  [ ${#SETTINGS[@]} -gt 0 ] || return 0
  printf '    environment:   # --env, or the advanced settings (%s/settings.env)\n' "${CFG[state]}"
  settings::env | sed -E 's/^([^=]+)=(.*)$/      \1: "\2"/'
}

# settings::values — the chart's values for them: its own keys, the rest in extraEnv.
settings::values() {
  [ ${#SETTINGS[@]} -gt 0 ] || return 0
  local name extra=()
  printf 'appliance:   # --env, or the advanced settings (%s/settings.env)\n' "${CFG[state]}"
  for name in $(printf '%s\n' "${!SETTINGS[@]}" | sort); do
    case $name in
      ALLOWLIST) printf '  allowlist: "%s"\n' "${SETTINGS[$name]}" ;;
      RETENTION_DAYS) printf '  retentionDays: %s\n' "${SETTINGS[$name]}" ;;
      AUDIT_RETENTION_DAYS) printf '  auditRetentionDays: %s\n' "${SETTINGS[$name]}" ;;
      LOG_JSON) printf '  logJson: %s\n' "$([ "${SETTINGS[$name]}" = 1 ] && echo true || echo false)" ;;
      TRUSTED_PROXIES) printf '  trustedProxies: [%s]\n' "$(printf '"%s"' "${SETTINGS[$name]}" | sed 's/,/", "/g')" ;;
      SPOOL_MAX_MB) ;;  # persistence.spoolMaxMB, below
      *) extra+=("$name") ;;
    esac
  done
  if [ ${#extra[@]} -gt 0 ]; then
    printf '  extraEnv:\n'
    for name in "${extra[@]}"; do printf '    - {name: NETCORENOC_%s, value: "%s"}\n' "$name" "${SETTINGS[$name]}"; done
  fi
  [ -z "${SETTINGS[SPOOL_MAX_MB]:-}" ] || printf 'persistence: {spoolMaxMB: %s}\n' "${SETTINGS[SPOOL_MAX_MB]}"
  return 0
}
