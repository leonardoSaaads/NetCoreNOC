#!/bin/sh
# Restore NetCoreNOC's database from the backup service's directory, to a moment (ADR #540).
#
#   netcorenoc-restore PGDATA [--from DIR] [--time 'YYYY-MM-DD HH:MM:SS+00'] [--verify]
#
# Builds a data directory at PGDATA (which must not exist, or be empty) that a PostgreSQL 18 server
# started on it recovers to --time — or to the last WAL the backup holds — and then opens for
# writing. It does not start the server: you do, where the appliance will reach it
# (docs/runbook.md, "Restore"). The steps, each a PostgreSQL tool:
#
#   1. the chain: the newest full base backup taken before --time, and the incrementals after it
#      that were also taken before it;
#   2. `pg_combinebackup` writes them as one ordinary backup into PGDATA (`--verify`: then
#      `pg_verifybackup` checks what it wrote against the manifest it wrote);
#   3. the WAL the receiver kept is unpacked beside PGDATA (its newest, unfinished segment too), and
#      PGDATA gets `recovery.signal` and a `restore_command` that reads it, with the target.
#
# It prints how long it took and the command that records it as a restore drill: a backup never
# restored is a hope; one restored on a fresh host, timed, is a fact (the target is under 4 hours).
set -eu
umask 077

usage() { echo "usage: $0 PGDATA [--from DIR] [--time 'YYYY-MM-DD HH:MM:SS+00'] [--verify]" >&2; exit 2; }
log() { printf '%s netcorenoc-restore: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

[ $# -ge 1 ] || usage
PGDATA_OUT=$1
shift
FROM=${BACKUP_DIR:-/backup}
TARGET_TIME=""
VERIFY=false
while [ $# -gt 0 ]; do
    case "$1" in
        --from) FROM=$2; shift 2 ;;
        --time) TARGET_TIME=$2; shift 2 ;;
        --verify) VERIFY=true; shift ;;
        *) usage ;;
    esac
done

if [ -e "$PGDATA_OUT" ] && [ -n "$(ls -A "$PGDATA_OUT" 2>/dev/null)" ]; then
    echo "$PGDATA_OUT is not empty: restore into a new directory, never over a database" >&2
    exit 1
fi
started=$(date -u +%s)

# 1. The chain. Directory names begin with their UTC start, YYYYmmddTHHMMSSZ, so they sort by time.
limit=99999999T999999Z
if [ -n "$TARGET_TIME" ]; then
    limit=$(date -u -d "$(echo "$TARGET_TIME" | sed 's/[+-]00\(:00\)\{0,1\}$//; s/Z$//')" +%Y%m%dT%H%M%SZ) \
        || { echo "cannot read --time $TARGET_TIME: use 'YYYY-MM-DD HH:MM:SS+00' (UTC)" >&2; exit 2; }
fi
candidates=$(find "$FROM/base" -mindepth 1 -maxdepth 1 -type d ! -name '.*' | sort \
    | awk -v limit="$limit" '{ n = split($0, p, "/"); if (substr(p[n], 1, 16) <= limit) print }')
full=$(printf '%s\n' "$candidates" | grep -- '-full$' | tail -n 1 || true)
[ -n "$full" ] || { echo "no full base backup in $FROM/base taken before $limit" >&2; exit 1; }
chain=$(printf '%s\n' "$candidates" | awk -v a="$full" '$0 >= a')
log "chain: $(printf '%s\n' "$chain" | xargs -n1 basename | tr '\n' ' ')"

# 2. One backup out of the chain.
# shellcheck disable=SC2086  # the chain's directories hold no spaces: they are named by this tool
pg_combinebackup -o "$PGDATA_OUT" $chain
if [ "$VERIFY" = true ]; then
    pg_verifybackup -q -n "$PGDATA_OUT"
    log "the combined backup matches its manifest"
fi

# 3. WAL, unpacked where the server will read it, and the recovery settings.
wal="$(dirname "$PGDATA_OUT")/netcorenoc-restore-wal"
mkdir -p "$wal"
for f in "$FROM"/wal/*; do
    [ -e "$f" ] || continue
    name=$(basename "$f")
    case "$name" in
        *.gz.partial) gunzip -c "$f" > "$wal/${name%.gz.partial}" ;;   # the unfinished segment
        *.partial) cp "$f" "$wal/${name%.partial}" ;;
        *.gz) gunzip -c "$f" > "$wal/${name%.gz}" ;;
        *) cp "$f" "$wal/$name" ;;
    esac
done
touch "$PGDATA_OUT/recovery.signal"
{
    echo "# netcorenoc-restore $(date -u +%Y-%m-%dT%H:%M:%SZ): remove these lines once recovered"
    echo "restore_command = 'cp \"$wal/%f\" \"%p\"'"
    [ -z "$TARGET_TIME" ] || echo "recovery_target_time = '$TARGET_TIME'"
    echo "recovery_target_action = 'promote'"
} >> "$PGDATA_OUT/postgresql.auto.conf"

took=$(( $(date -u +%s) - started ))
log "ready in ${took} s: start PostgreSQL 18 on $PGDATA_OUT; it recovers${TARGET_TIME:+ to $TARGET_TIME} and opens"
log "then check: SELECT pg_is_in_recovery();  -- false once open"
log "a drill? once the appliance has signed you in on the restored copy, record it (start: $started):"
echo "  netcorenoc availability record restore-drill --tool pg_combinebackup --started $started --finished \$(date +%s) --detail 'restored $(basename "$full") chain${TARGET_TIME:+ to $TARGET_TIME} on a fresh host'"
