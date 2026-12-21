# shellcheck shell=bash
# Sizing for two years (ADR #554): how many devices, what that asks of the host, and this host
# against it. Below the advice it warns and goes on (the owner's choice); only below what the
# install itself needs does it stop (host::_k3s). docs/install.md#sizing gives the arithmetic:
#
#   traps        200 a device a day on average; a storm is 20 traps/s from a device (Broadcom
#                Spectrum's threshold). Classification is one process: about 200 traps/s
#                sustained, measured (tools/db_bench.py, 4 vCPUs); above it the spool, on disk,
#                holds the backlog until it is cleared.
#   disk         3 KB a trap kept (measured worst case: every trap a distinct alarm), 7 days of
#                traps, write-ahead log and 14 days of backups, plus 20 GB for the system and
#                images, and 30% spare: about 20 GB + 65 MB a device.
#   memory       the database's working set (7 days of traps) in the cache, the appliance's three
#                processes, the console's readers and the agents.
#   CPUs         the database, the console and the agents beside classification, at the
#                storm's peak.
#
# One step of the table holds a host for two years at that size; beyond 10 000 devices it is
# three Kubernetes nodes and a managed database.

# sizing::tier DEVICES — "NAME CPUS MEMORY_GB DISK_GB" of the smallest step that holds them.
sizing::tier() {
  local n=$1
  if [ "$n" -le 50 ]; then echo "S 2 4 40"
  elif [ "$n" -le 500 ]; then echo "M 4 8 100"
  elif [ "$n" -le 2000 ]; then echo "L 8 16 200"
  elif [ "$n" -le 10000 ]; then echo "XL 16 32 800"
  else echo "XXL 0 0 0"
  fi
}

sizing::ask() {
  ui::ask devices "About how many devices will send traps? (it sizes the host for two years)" 100
  [[ ${CFG[devices]} =~ ^[1-9][0-9]{0,6}$ ]] || ui::die "--devices ${CFG[devices]}: a number of devices, such as 300"
}

# Where the data will grow: Docker's own folder (its volumes), k3s's.
sizing::_data_path() {
  local path=/var/lib/docker
  if [ "${CFG[mode]}" = compose ]; then
    path=$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || true)
    [ -n "$path" ] || path=/var/lib/docker
  else
    path=/var/lib/rancher
  fi
  while [ ! -d "$path" ] && [ "$path" != / ]; do path=$(dirname "$path"); done
  printf '%s' "$path"
}

# sizing::_disk_gb PATH — the size of the file system that holds PATH (what grows into it over two
# years; the free space alone would count this appliance's own data, on a rerun, against it).
sizing::_disk_gb() { df -Pk "$1" 2>/dev/null | awk 'NR == 2 {print int($2 / 1048576)}'; }

# sizing::_sync_ms PATH — the time of one synchronous 8 KiB write there, in milliseconds: what a
# database commit waits for. k3s asks under 10 ms of its datastore; an SSD answers in about one.
sizing::_sync_ms() {
  local file=$1/.netcorenoc-sync-test start end
  [ -w "$1" ] || return 1
  start=$EPOCHREALTIME
  LC_ALL=C dd if=/dev/zero of="$file" bs=8k count=100 oflag=dsync 2>/dev/null || { rm -f "$file"; return 1; }
  end=$EPOCHREALTIME
  rm -f "$file"
  awk -v s="${start/,/.}" -v e="${end/,/.}" 'BEGIN {printf "%.1f", (e - s) * 1000 / 100}'
}

# sizing::_clock — yes, no or unknown: is the clock kept by NTP? Certificates and the sign-in's
# authenticator codes depend on it.
sizing::_clock() {
  local synced
  synced=$(timedatectl show -p NTPSynchronized --value 2>/dev/null || true)
  case $synced in yes | no) printf '%s' "$synced" ;; *) printf unknown ;; esac
}

sizing::_row() {  # sizing::_row WHAT ADVISED HERE ok|below
  local mark="${_G}ok$_N"
  [ "$4" = ok ] || mark="${_Y}$4$_N"
  ui::say "$(printf '  %-12s %-16s %-30s %s' "$1" "$2" "$3" "$mark")"
}

# sizing::report — the advice for the devices given, and this host against it.
sizing::report() {
  [ "${CFG[mode]}" = proxy ] && return 0
  local n=${CFG[devices]} tier cpus mem disk
  read -r tier cpus mem disk < <(sizing::tier "$n")
  CFG[tier]=$tier
  ui::step "Sizing for $n devices over two years"
  if [ "$tier" = XXL ]; then
    ui::warn "more than 10 000 devices is three Kubernetes nodes and a managed database (docs/install.md#sizing)"
    return 0
  fi
  if [ "${CFG[mode]}" = kubernetes ]; then
    ui::say "  Advised: ${cpus} CPUs and ${mem} GB of memory for NetCoreNOC and its database, and ${disk} GB of"
    ui::say "  fast (SSD) storage across the database's volumes: docs/install.md#sizing."
    return 0
  fi
  local have_cpu have_mem path have_disk sync clock below=()
  have_cpu=$(nproc 2>/dev/null || echo 0)
  ui::say "$_D$(printf '  %-12s %-16s %-30s' '' advised 'this host')$_N"
  have_mem=$(host::_memory_mb)
  path=$(sizing::_data_path)
  have_disk=$(sizing::_disk_gb "$path")
  if [ "$have_cpu" -ge "$cpus" ]; then sizing::_row CPUs "$cpus" "$have_cpu" ok
  else sizing::_row CPUs "$cpus" "$have_cpu" below; below+=("$cpus CPUs"); fi
  # A VM of "4 GB" shows about 3.8 in MemTotal (the kernel keeps some): 10% of slack.
  if [ "$have_mem" -ge $((mem * 1024 * 9 / 10)) ]; then sizing::_row Memory "$mem GB" "$((have_mem / 1024)).$((have_mem % 1024 * 10 / 1024)) GB" ok
  else sizing::_row Memory "$mem GB" "$((have_mem / 1024)).$((have_mem % 1024 * 10 / 1024)) GB" below; below+=("$mem GB of memory"); fi
  if [ -n "$have_disk" ]; then
    if [ "$have_disk" -ge $((disk * 9 / 10)) ]; then sizing::_row Disk "$disk GB" "$have_disk GB at $path" ok
    else sizing::_row Disk "$disk GB" "$have_disk GB at $path" below; below+=("a disk of $disk GB"); fi
  fi
  if [ "${DRY_RUN:-0}" != 1 ] && sync=$(sizing::_sync_ms "$path"); then
    if awk -v v="$sync" 'BEGIN {exit !(v <= 2)}'; then sizing::_row "Disk speed" "2 ms or less" "$sync ms" ok
    elif awk -v v="$sync" 'BEGIN {exit !(v <= 10)}'; then sizing::_row "Disk speed" "2 ms or less" "$sync ms" slow; below+=("an SSD")
    else sizing::_row "Disk speed" "2 ms or less" "$sync ms" "too slow"; below+=("an SSD (k3s asks under 10 ms)")
    fi
  fi
  clock=$(sizing::_clock)
  case $clock in
    yes) sizing::_row Clock synchronized "yes (NTP)" ok ;;
    no)
      sizing::_row Clock synchronized no "not kept"
      ui::warn "the clock is not kept by NTP: certificates and the authenticator codes at sign-in depend on it (\`sudo timedatectl set-ntp true\`)"
      ;;
  esac
  if [ ${#below[@]} -gt 0 ]; then
    local list
    list=$(printf '%s, ' "${below[@]}")
    ui::warn "for $n devices over two years this host is short of: ${list%, }. It installs and runs; under a storm, or as the data grows, it may fall behind. Before production, give it more (docs/install.md#sizing)."
  fi
  return 0
}

# sizing::compose_limits — the containers' limits in the override, for the step chosen: the base
# file's are the smallest step's. Never more CPUs than the host has (Docker refuses them).
sizing::compose_limits() {
  local app_cpus app_mem db_cpus db_mem have
  case ${CFG[tier]:-S} in
    M) app_cpus=2 app_mem=1G db_cpus=2 db_mem=2G ;;
    L) app_cpus=4 app_mem=2G db_cpus=4 db_mem=4G ;;
    XL | XXL) app_cpus=4 app_mem=3G db_cpus=8 db_mem=8G ;;
    *) return 0 ;;
  esac
  have=$(nproc 2>/dev/null || echo 2)
  [ "$app_cpus" -le "$have" ] || app_cpus=$have
  [ "$db_cpus" -le "$have" ] || db_cpus=$have
  printf '    deploy:\n      resources:\n        limits: {cpus: "%s.0", memory: %s}   # %s devices (ADR #554)\n' \
    "$app_cpus" "$app_mem" "${CFG[devices]}"
  [ "${CFG[db]}" = managed ] && return 0
  printf '  postgres:\n    deploy:\n      resources:\n        limits: {cpus: "%s.0", memory: %s}\n' "$db_cpus" "$db_mem"
}

# sizing::cnpg_storage — the database's volumes for the step (the chart's 20 GiB and 10 GiB hold
# up to 2 000 devices' week of traps).
sizing::cnpg_storage() {
  case ${CFG[tier]:-S} in
    L) printf '    storage: {size: 50Gi}\n    walStorage: {size: 20Gi}\n' ;;
    XL | XXL) printf '    storage: {size: 200Gi}\n    walStorage: {size: 50Gi}\n' ;;
  esac
  return 0
}
