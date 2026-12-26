# shellcheck shell=bash
# Questions and messages (ADR #547). Answers are read from the terminal, never from stdin, so the
# installer asks its questions under `curl ... | sh` too; with --yes, or without a terminal, every
# question takes its default (or the flag that answered it), and a question with no default stops.

ui::_tty() { { : >/dev/tty; } 2>/dev/null; }
if [ -t 1 ]; then _B=$'\033[1m' _D=$'\033[2m' _R=$'\033[31m' _Y=$'\033[33m' _G=$'\033[32m' _N=$'\033[0m'
else _B="" _D="" _R="" _Y="" _G="" _N=""; fi

# Two ways to show the work (ADR #554), both keeping all of it in a log (ui::log_start):
#   standard  the default, like `docker compose up`: one line a step, a spinner and its time while
#             it runs, every command's own output in the log only; a failure says where, the
#             probable cause (lib/diagnose.sh) and, when none is known, to run again with --debug.
#   debug     --debug: everything as it happens, each command before it runs, the time of each
#             step, and on a failure what the containers or the cluster say about it.
# Until the log starts (the questions, the host check, the plan) both print alike.
UI_MODE=${UI_MODE:-standard}
UI_LOG="" UI_SPLIT=0 UI_STEP="" UI_STEP_T=0 UI_STEP_AT=0 UI_OPEN=0 UI_TICKER="" UI_TEE=""
UI_START=$SECONDS
UI_TTY=0
[ -t 1 ] && UI_TTY=1

# ui::_emit FD COLORED PLAIN — FD 1 or 2: in standard mode once the log is open, COLORED goes to
# the terminal (kept as FD 3 and 4) above the running step's line, and PLAIN to the log.
ui::_emit() {
  if [ "$UI_SPLIT" = 1 ]; then
    ui::_clear
    printf '%s\n' "$2" >&"$(($1 + 2))"
    printf '%s\n' "$3"
    ui::_redraw
  else
    printf '%s\n' "$2" >&"$1"
  fi
}

ui::say() { ui::_emit 1 "$*" "$*"; }
ui::ok() { ui::_emit 1 "$_G  ✓ $*$_N" "  ✓ $*"; }
ui::warn() { ui::_emit 2 "${_Y}warning:$_N $*" "warning: $*"; }
ui::hint() { ui::_emit 1 "$_D    $*$_N" "    $*"; }

ui::_fit() {  # ui::_fit TITLE — at most 58 characters, so the times line up
  if [ ${#1} -le 58 ]; then printf '%s' "$1"; else printf '%s...' "${1:0:55}"; fi
}

ui::_took() {  # ui::_took SECONDS — 42s, 3m05s
  local s=$1
  if [ "$s" -lt 60 ]; then printf '%ds' "$s"; else printf '%dm%02ds' $((s / 60)) $((s % 60)); fi
}

# ui::step TITLE — the next piece of work. In standard mode the one before it is closed with its
# time; in debug mode the title carries the clock, to read against the commands' own output.
ui::step() {
  if [ "$UI_SPLIT" = 1 ]; then
    ui::_close ok
    UI_STEP=$* UI_STEP_T=$SECONDS UI_STEP_AT=$(wc -c <"$UI_LOG" 2>/dev/null || echo 0)
    printf '\n==> %s\n' "$*"
    if [ "$UI_TTY" = 1 ]; then UI_OPEN=1; ui::_redraw; else printf '  … %s\n' "$*" >&3; fi
  else
    [ -n "$UI_LOG" ] && UI_STEP_AT=$(wc -c <"$UI_LOG" 2>/dev/null || echo 0)
    printf '\n%s==> %s%s%s\n' "$_B" "$*" "$_N" "$([ "$UI_MODE" = debug ] && printf ' %s%s%s' "$_D" "$(date +%T)" "$_N")"
  fi
}

# ui::section TITLE — a heading that is not work (Done): the last step is closed first.
ui::section() {
  if [ "$UI_SPLIT" = 1 ]; then
    ui::_close ok
    printf '\n==> %s\n' "$*"
    printf '\n%s==> %s%s\n' "$_B" "$*" "$_N" >&3
  else
    printf '\n%s==> %s%s\n' "$_B" "$*" "$_N"
  fi
}

# The running step's line, on a terminal: cleared before a message, drawn again after it.
ui::_clear() { [ "$UI_OPEN" = 1 ] && printf '\r\033[K' >&3; return 0; }
ui::_redraw() {
  [ "$UI_OPEN" = 1 ] && [ -z "$UI_TICKER" ] && printf '\r\033[K %s•%s %s' "$_D" "$_N" "$UI_STEP" >&3
  return 0
}

ui::_close() {  # ui::_close ok|fail — the step's last line, with its time
  [ "$UI_SPLIT" = 1 ] && [ -n "$UI_STEP" ] || return 0
  ui::_spin_stop
  local mark="${_G}✔${_N}" took
  [ "$1" = ok ] || mark="${_R}✘${_N}"
  took=$(ui::_took $((SECONDS - UI_STEP_T)))
  ui::_clear
  printf ' %s %-58s %s%7s%s\n' "$mark" "$(ui::_fit "$UI_STEP")" "$_D" "$took" "$_N" >&3
  printf '%s %s (%s)\n' "$([ "$1" = ok ] && echo done || echo FAILED)" "$UI_STEP" "$took"
  UI_STEP="" UI_OPEN=0
}

# A spinner and the step's time while a command runs (standard mode, on a terminal).
ui::_spin_start() {
  [ "$UI_SPLIT" = 1 ] && [ "$UI_TTY" = 1 ] && [ -n "$UI_STEP" ] && [ -z "$UI_TICKER" ] || return 0
  local title start=$UI_STEP_T
  title=$(ui::_fit "$UI_STEP")
  (
    trap - ERR
    set +e
    frames=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏)
    i=0
    while :; do
      printf '\r\033[K %s%s%s %-58s %s%7s%s' "$_B" "${frames[i % 10]}" "$_N" "$title" "$_D" \
        "$(ui::_took $((SECONDS - start)))" "$_N" >&3
      i=$((i + 1))
      sleep 0.2
    done
  ) &
  UI_TICKER=$!
}
ui::_spin_stop() {
  [ -n "$UI_TICKER" ] || return 0
  kill "$UI_TICKER" 2>/dev/null || true
  wait "$UI_TICKER" 2>/dev/null || true
  UI_TICKER=""
  ui::_redraw
}

# ui::busy COMMAND... — runs what sys::run does not (a pipeline in a function) under the spinner.
ui::busy() {
  ui::_spin_start
  "$@"
  ui::_spin_stop
}

# ui::log_start — before the first change: the log (0600, the last ten kept), then the terminal
# split as the mode wants. A dry run writes nothing, so it has none.
ui::log_start() {
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  local dir=${NETCORENOC_LOG_DIR:-/var/log/netcorenoc}
  if [ -z "${NETCORENOC_LOG_DIR:-}" ] && [ "$(id -u)" -ne 0 ]; then
    dir=${XDG_STATE_HOME:-$HOME/.local/state}/netcorenoc
  fi
  mkdir -p "$dir" && chmod 0700 "$dir"
  UI_LOG=$dir/install-$(date +%Y%m%d-%H%M%S).log
  (umask 077 && : >"$UI_LOG")
  # shellcheck disable=SC2012  # names we made: install-YYYYmmdd-HHMMSS.log
  ls -1t "$dir"/install-*.log 2>/dev/null | tail -n +11 | while IFS= read -r old; do rm -f "$old"; done
  ui::_log_header >>"$UI_LOG"
  UI_START=$SECONDS
  exec 3>&1 4>&2
  if [ "$UI_MODE" = debug ]; then
    exec > >(tee -a "$UI_LOG") 2>&1
    UI_TEE=$!
  else
    exec >>"$UI_LOG" 2>&1
    UI_SPLIT=1
  fi
  trap 'ui::_log_end' EXIT
  ui::hint "The whole log: $UI_LOG"
}

ui::_log_header() {
  printf '# NetCoreNOC installer log — %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf '# source: %s (%s)\n' "${CFG[source]:-?}" "$(cat "${CFG[source]:-.}/.netcorenoc-version" 2>/dev/null || echo 'a working tree')"
  printf '# arguments:'
  printf ' %q' "${ORIGINAL_ARGS[@]}"
  printf '\n# host: %s, %s, kernel %s, %s CPUs, %s MB memory, mode %s\n' "${OS_NAME:-?}" "$(uname -m)" \
    "$(uname -r)" "$(nproc 2>/dev/null || echo ?)" "$(host::_memory_mb 2>/dev/null || echo ?)" "${CFG[mode]:-?}"
  local key
  for key in "${!CFG[@]}"; do printf '# %s=%s\n' "$key" "${CFG[$key]}"; done | sort
}

# On exit: the spinner stopped, the terminal given back, the log's writer let finish.
ui::_log_end() {
  local rc=$?
  trap - ERR  # what is ending already said why (ui::die, sys::stopped)
  sys::tidy  # this trap took the place of the installer's own
  ui::_spin_stop
  if [ "$UI_SPLIT" = 1 ]; then
    [ "$rc" -eq 0 ] && ui::_close ok
    exec 1>&3 2>&4
  elif [ -n "$UI_TEE" ]; then
    exec 1>&3 2>&4
    wait "$UI_TEE" 2>/dev/null || true
  fi
  return 0  # the exit status stays the one the installer exited with
}

# ui::die MESSAGE — stops. Once the log is open: the step marked failed, the probable cause, the
# step's last lines (standard mode: the terminal has not seen them), and where the rest is.
ui::die() {
  trap - ERR  # said once: the trap would report this function's own exit
  if [ -z "$UI_LOG" ]; then printf '%serror:%s %s\n' "$_R" "$_N" "$*" >&2; exit 1; fi
  ui::_spin_stop
  ui::_close fail
  local section cause
  section=$(tail -c +"$((UI_STEP_AT + 1))" "$UI_LOG" 2>/dev/null | tail -n 400)
  ui::_emit 2 "${_R}error:$_N $*" "error: $*"
  if cause=$(printf '%s\n' "$section" | diag::cause); then
    ui::_emit 2 "$_B$cause$_N" "$cause"
  elif [ "$UI_MODE" = standard ]; then
    ui::_emit 2 "  No known cause matched. Run the installer again with --debug: it shows every command" \
      "  No known cause matched (suggested: --debug)."
    ui::_emit 2 "  and its output as it happens, and what the containers or the cluster report." ""
  fi
  if [ "$UI_SPLIT" = 1 ]; then
    printf '%s\n' "$_D  The step's last lines:$_N" >&4
    printf '%s\n' "$section" | grep -v '^error: \|^FAILED \|^+ \|^==> ' | grep -v '^[[:space:]]*$' | tail -n 12 |
      cut -c1-200 | sed "s/^/$_D    | /; s/\$/$_N/" >&4 || true
  fi
  ui::_emit 2 "  The whole log: $UI_LOG" "the whole log: $UI_LOG"
  exit 1
}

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
  ui::_clear
  printf '%s%s%s (not shown): ' "$_B" "$prompt" "$_N" >/dev/tty
  IFS= read -rs value </dev/tty || value=""
  printf '\n' >/dev/tty
  ui::_redraw
  [ -n "$value" ] || ui::die "$prompt: empty"
  [ "${DRY_RUN:-0}" = 1 ] && return 0
  (umask 077 && printf '%s' "$value" >"$dest")
}

# ui::confirm_no QUESTION — yes only when answered so; no at --yes and without a terminal.
ui::confirm_no() {
  local answer
  ui::_interactive || return 1
  printf '\n%s%s%s [y/N]: ' "$_B" "$1" "$_N" >/dev/tty
  IFS= read -r answer </dev/tty || answer=""
  case $answer in [yYsS]*) return 0 ;; *) return 1 ;; esac
}

ui::confirm() {
  local answer
  ui::_interactive || return 0
  printf '\n%s%s%s [Y/n]: ' "$_B" "$1" "$_N" >/dev/tty
  IFS= read -r answer </dev/tty || answer=""
  case $answer in [nN]*) return 1 ;; *) return 0 ;; esac
}
