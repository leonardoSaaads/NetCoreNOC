# shellcheck shell=bash
# Questions and messages (ADR #547). Answers are read from the terminal, never from stdin, so the
# installer asks its questions under `curl ... | sh` too; with --yes, or without a terminal, every
# question takes its default (or the flag that answered it), and a question with no default stops.

ui::_tty() { { : >/dev/tty; } 2>/dev/null; }
if [ -t 1 ]; then _B=$'\033[1m' _D=$'\033[2m' _R=$'\033[31m' _Y=$'\033[33m' _G=$'\033[32m' _N=$'\033[0m'
else _B="" _D="" _R="" _Y="" _G="" _N=""; fi

ui::say() { printf '%s\n' "$*"; }
ui::step() { printf '\n%s==> %s%s\n' "$_B" "$*" "$_N"; }
ui::ok() { printf '%s  ✓ %s%s\n' "$_G" "$*" "$_N"; }
ui::warn() { printf '%swarning:%s %s\n' "$_Y" "$_N" "$*" >&2; }
ui::die() { printf '%serror:%s %s\n' "$_R" "$_N" "$*" >&2; exit 1; }
ui::hint() { printf '%s    %s%s\n' "$_D" "$*" "$_N"; }

ui::_interactive() { [ "${YES:-0}" != 1 ] && ui::_tty; }

# ui::ask KEY "Question" DEFAULT — sets CFG[KEY], unless a flag already did.
ui::ask() {
  local key=$1 question=$2 default=${3:-} answer
  [ -n "${CFG[$key]:-}" ] && return 0
  if ! ui::_interactive; then
    [ -n "$default" ] || ui::die "$question: no answer (give it as a flag; see --help)"
    CFG[$key]=$default
    return 0
  fi
  while :; do
    printf '%s%s%s%s: ' "$_B" "$question" "$_N" "${default:+ [$default]}" >/dev/tty
    IFS= read -r answer </dev/tty || answer=""
    answer=${answer:-$default}
    [ -n "$answer" ] && break
  done
  CFG[$key]=$answer
}

# ui::choose KEY "Question" DEFAULT "value|Label" ... — a numbered menu; sets CFG[KEY] to a value.
ui::choose() {
  local key=$1 question=$2 default=$3 i=1 item answer
  shift 3
  if [ -n "${CFG[$key]:-}" ]; then
    for item in "$@"; do [ "${item%%|*}" = "${CFG[$key]}" ] && return 0; done
    ui::die "--${key//_/-} ${CFG[$key]}: not one of: $(for item in "$@"; do printf '%s ' "${item%%|*}"; done)"
  fi
  if ! ui::_interactive; then CFG[$key]=$default; return 0; fi
  printf '\n%s%s%s\n' "$_B" "$question" "$_N" >/dev/tty
  for item in "$@"; do
    printf '  %s[%d]%s %s%s\n' "$_B" "$i" "$_N" "${item#*|}" \
      "$([ "${item%%|*}" = "$default" ] && printf ' %s(default)%s' "$_D" "$_N")" >/dev/tty
    i=$((i + 1))
  done
  while :; do
    printf 'Choice: ' >/dev/tty
    IFS= read -r answer </dev/tty || answer=""
    if [ -z "$answer" ]; then CFG[$key]=$default; return 0; fi
    if [[ $answer =~ ^[0-9]+$ ]] && [ "$answer" -ge 1 ] && [ "$answer" -le $# ]; then
      item=${!answer}
      CFG[$key]=${item%%|*}
      return 0
    fi
  done
}

# ui::secret FILEKEY "Prompt" DEST — a secret goes to the file DEST (0600), from the file a flag
# named (CFG[FILEKEY]) or typed without echo. It never passes through argv or the environment.
ui::secret() {
  local key=$1 prompt=$2 dest=$3 value
  if [ -n "${CFG[$key]:-}" ]; then
    [ -r "${CFG[$key]}" ] || ui::die "--${key//_/-} ${CFG[$key]}: not a readable file"
    [ "${DRY_RUN:-0}" = 1 ] && return 0
    (umask 077 && tr -d '\r\n' <"${CFG[$key]}" >"$dest")
    return 0
  fi
  ui::_interactive || ui::die "$prompt: give it as --${key//_/-} FILE (never on the command line)"
  printf '%s%s%s (not shown): ' "$_B" "$prompt" "$_N" >/dev/tty
  IFS= read -rs value </dev/tty || value=""
  printf '\n' >/dev/tty
  [ -n "$value" ] || ui::die "$prompt: empty"
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  (umask 077 && printf '%s' "$value" >"$dest")
}

ui::confirm() {
  local answer
  ui::_interactive || return 0
  printf '\n%s%s%s [Y/n]: ' "$_B" "$1" "$_N" >/dev/tty
  IFS= read -r answer </dev/tty || answer=""
  case $answer in [nN]*) return 1 ;; *) return 0 ;; esac
}
