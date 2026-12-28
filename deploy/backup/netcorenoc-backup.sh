#!/bin/sh
# NetCoreNOC's backup service: point-in-time recovery with PostgreSQL's own tools (ADR #540).
#
#   netcorenoc-backup run      supervise the WAL receiver and back up every night (the container)
#   netcorenoc-backup receive  only the WAL receiver, restarted if it stops (a systemd service)
#   netcorenoc-backup once     one backup now, then exit (a systemd timer; a manual run)
#   netcorenoc-backup drill    one restore drill now, then exit (see `drill` below)
#
# While it runs, it also takes what the console asks for (ADR #556): every $REQUEST_POLL_S seconds
# it calls `take_backup_request()`, and runs the backup or the restore drill an admin asked for on
# Settings → System → Availability. The appliance itself holds no Docker socket and no superuser.
#
# What it keeps, under $BACKUP_DIR:
#
#   wal/    every WAL segment, streamed as it is written (`pg_receivewal` through a replication slot,
#           so the server keeps what the receiver has not yet taken — up to its
#           `max_slot_wal_keep_size`, so a dead receiver can never fill the database's disk). Each
#           write is flushed as it arrives (`--synchronous`), so a restore loses at most the last
#           seconds, not the rest of a 16 MB segment the receiver had yet to close. The segment
#           being written stays plain (a compressed one is empty until it ends); each night gzips
#           the finished ones;
#   base/   a full base backup every $BACKUP_FULL_EVERY_DAYS days and an incremental one each other
#           night (`pg_basebackup --incremental`, PostgreSQL 17+, `summarize_wal=on`), each checked
#           with `pg_verifybackup`; restore with `netcorenoc-restore` (pg_combinebackup + WAL);
#   dump/   a logical dump each night (`pg_dump -Fc`), listed back with `pg_restore --list`: the
#           copy any PostgreSQL version can read, and the one to take a single table from.
#
# Each run is recorded in the appliance's database (`record_backup_run`), which is how Settings →
# System → Availability knows a backup is overdue. Nothing here holds the appliance's key files:
# they are backed up apart, by a person (docs/runbook.md), and checked with
# `netcorenoc availability check-key`. Copy $BACKUP_DIR off this host (docs/runbook.md, "Off-site").
#
# Connection: libpq's own variables (PGHOST, PGPORT, PGUSER, PGDATABASE), and the password read
# from $BACKUP_PASSWORD_FILE into this process only — never on a command line or in the
# container's environment.
set -eu
umask 077

BACKUP_DIR=${BACKUP_DIR:-/backup}
BACKUP_AT=${BACKUP_AT:-02:30}                       # UTC, HH:MM
BACKUP_FULL_EVERY_DAYS=${BACKUP_FULL_EVERY_DAYS:-7}
BACKUP_KEEP_DAYS=${BACKUP_KEEP_DAYS:-14}
BACKUP_SLOT=${BACKUP_SLOT:-netcorenoc_wal}
NETCORENOC_DB_SCHEMA=${NETCORENOC_DB_SCHEMA:-netcorenoc}
REQUEST_POLL_S=${REQUEST_POLL_S:-30}
export PGDATABASE="${PGDATABASE:-netcorenoc}"
export PGUSER="${PGUSER:-netcorenoc_backup}"
export PGAPPNAME=netcorenoc-backup

log() { printf '%s netcorenoc-backup: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

if [ -n "${BACKUP_PASSWORD_FILE:-}" ]; then
    PGPASSWORD=$(cat "$BACKUP_PASSWORD_FILE")
    export PGPASSWORD
fi

mkdir -p "$BACKUP_DIR/wal" "$BACKUP_DIR/base" "$BACKUP_DIR/dump"

# -- recording -------------------------------------------------------------------------------------

# record KIND TOOL STARTED FINISHED OK BYTES DETAIL — values are psql variables, quoted by psql.
record() {
    printf '%s\n' "SELECT :\"schema\".record_backup_run(:'kind', :'tool', :'started', :'finished', :'ok', NULLIF(:'bytes', '')::bigint, :'detail');" \
        | psql -X -q -At -v ON_ERROR_STOP=1 -v schema="$NETCORENOC_DB_SCHEMA" -v kind="$1" \
            -v tool="$2" -v started="$3" -v finished="$4" -v ok="$5" -v bytes="$6" -v detail="$7" \
            >/dev/null \
        || log "could not record the $1 run in the database (it ran; the warning stays until a record)"
}

size_of() { du -sk "$1" 2>/dev/null | awk '{print $1 * 1024}'; }

# -- the WAL receiver ------------------------------------------------------------------------------

receive() {
    until pg_receivewal --create-slot --if-not-exists --slot="$BACKUP_SLOT" -d "dbname=$PGDATABASE" 2>&1; do
        log "cannot create replication slot $BACKUP_SLOT yet; retrying in 10 s"
        sleep 10
    done
    while :; do
        log "streaming WAL into $BACKUP_DIR/wal through slot $BACKUP_SLOT"
        pg_receivewal -D "$BACKUP_DIR/wal" --slot="$BACKUP_SLOT" --synchronous --no-password || true
        log "the WAL receiver stopped; restarting in 10 s"
        sleep 10
    done
}

# -- one night's backup ----------------------------------------------------------------------------

# The newest base backup whose name matches $1 ('*-full', or '*' for either kind).
latest() {
    find "$BACKUP_DIR/base" -mindepth 1 -maxdepth 1 -type d -name "$1" ! -name '.*' | sort | tail -n 1
}

age_days() {  # whole days since the UTC stamp a backup directory's name begins with
    stamp=$(basename "$1" | cut -c1-8)
    then=$(date -u -d "$(echo "$stamp" | sed 's/\(....\)\(..\)\(..\)/\1-\2-\3/') 00:00:00" +%s)
    echo $(( ($(date -u +%s) - then) / 86400 ))
}

base_backup() {
    stamp=$1
    full=$(latest '*-full')
    previous=$(latest '*')
    kind=full
    if [ -n "$full" ] && [ "$(age_days "$full")" -lt "$BACKUP_FULL_EVERY_DAYS" ] \
            && [ -f "$previous/backup_manifest" ]; then
        kind=incr
    fi
    work="$BACKUP_DIR/base/.partial-$stamp"
    rm -rf "$work"
    started=$(date -u +%s)
    set -- -D "$work" -Fp -X stream --checkpoint=fast --label="netcorenoc $stamp" --no-password
    if [ "$kind" = "incr" ] && ! pg_basebackup "$@" --incremental="$previous/backup_manifest" 2>&1; then
        log "incremental backup failed (is summarize_wal on?); taking a full one"
        rm -rf "$work"
        kind=full
    fi
    if [ "$kind" = "full" ] && ! pg_basebackup "$@" 2>&1; then
        rm -rf "$work"
        record base_backup pg_basebackup "$started" "$(date -u +%s)" false "" "pg_basebackup failed"
        log "base backup FAILED"
        return 1
    fi
    target="$BACKUP_DIR/base/$stamp-$kind"
    mv "$work" "$target"
    detail="$kind backup $(basename "$target")"
    ok=true
    # A full backup is verified whole; an incremental one is only whole combined with its chain,
    # which `netcorenoc-restore --verify` does — here its manifest is checked against its files.
    if [ "$kind" = "full" ]; then
        pg_verifybackup -q "$target" 2>&1 || { ok=false; detail="$detail: pg_verifybackup failed"; }
    else
        pg_verifybackup -q -n "$target" 2>&1 || { ok=false; detail="$detail: pg_verifybackup failed"; }
    fi
    [ "$ok" = true ] && detail="$detail, verified"
    record base_backup pg_basebackup "$started" "$(date -u +%s)" "$ok" "$(size_of "$target")" "$detail"
    log "$detail"
}

dump() {
    stamp=$1
    out="$BACKUP_DIR/dump/netcorenoc-$stamp.dump"
    started=$(date -u +%s)
    # The customers' records are shown to a session that says it is for every customer, and to
    # pg_dump only when told that it is subject to that (docs/security.md): asked first, so a server
    # that did not take the setting can never give a dump that lacks them.
    export PGOPTIONS="-c netcorenoc.customers=*"
    whole=$(psql -X -q -At -c "SELECT current_setting('netcorenoc.customers', true)" 2>&1)
    if [ "$whole" = "*" ] && pg_dump -Fc --enable-row-security --no-password -f "$out.partial" 2>&1 && pg_restore --list "$out.partial" >/dev/null 2>&1; then
        mv "$out.partial" "$out"
        unset PGOPTIONS
        record backup pg_dump "$started" "$(date -u +%s)" true "$(size_of "$out")" "$(basename "$out"), listed back"
        log "logical dump $(basename "$out")"
    else
        rm -f "$out.partial"
        unset PGOPTIONS
        record backup pg_dump "$started" "$(date -u +%s)" false "" "pg_dump failed"
        log "logical dump FAILED"
        return 1
    fi
}

# Keep $BACKUP_KEEP_DAYS days: a chain (a full backup and the incrementals after it) goes only
# when a newer full exists and its newest member is older than that; then the WAL from before the
# oldest base backup kept, which no restore can use any more.
prune() {
    find "$BACKUP_DIR/dump" -name 'netcorenoc-*.dump' -mtime +"$BACKUP_KEEP_DAYS" -exec rm -f {} +
    fulls=$(find "$BACKUP_DIR/base" -mindepth 1 -maxdepth 1 -type d -name '*-full' | sort)
    count=$(printf '%s\n' "$fulls" | grep -c . || true)
    i=0
    for full in $fulls; do
        i=$((i + 1))
        [ "$i" -lt "$count" ] || break                     # the newest chain always stays
        next=$(printf '%s\n' "$fulls" | sed -n "$((i + 1))p")
        chain=$(find "$BACKUP_DIR/base" -mindepth 1 -maxdepth 1 -type d ! -name '.*' | sort \
            | awk -v a="$full" -v b="$next" '$0 >= a && $0 < b')
        newest=$(printf '%s\n' "$chain" | tail -n 1)
        if [ "$(age_days "$newest")" -gt "$BACKUP_KEEP_DAYS" ]; then
            log "removing the chain from $(basename "$full") (older than $BACKUP_KEEP_DAYS days)"
            printf '%s\n' "$chain" | while read -r dir; do rm -rf "$dir"; done
        fi
    done
    oldest=$(find "$BACKUP_DIR/base" -mindepth 1 -maxdepth 1 -type d -name '*-full' | sort | head -n 1)
    if [ -n "$oldest" ] && [ -f "$oldest/backup_label" ]; then
        segment=$(sed -n 's/^START WAL LOCATION: .*(file \([0-9A-F]*\)).*/\1/p' "$oldest/backup_label")
        [ -z "$segment" ] || pg_archivecleanup -x .gz "$BACKUP_DIR/wal" "$segment" 2>&1 || true
        [ -z "$segment" ] || pg_archivecleanup "$BACKUP_DIR/wal" "$segment" 2>&1 || true
    fi
}

# Finished segments, gzipped: 16 MiB each, mostly a few hundred KiB compressed. Only names of
# exactly 24 hex digits — never the segment being written (.partial) or a timeline's .history.
compress_wal() {
    find "$BACKUP_DIR/wal" -maxdepth 1 -type f -name '????????????????????????' \
        | grep -E '/[0-9A-F]{24}$' | while read -r segment; do gzip -n "$segment"; done
}

cycle() {
    stamp=$(date -u +%Y%m%dT%H%M%SZ)
    log "backup $stamp starting"
    status=0
    base_backup "$stamp" || status=1
    dump "$stamp" || status=1
    compress_wal || true
    prune
    log "backup $stamp finished ($([ "$status" = 0 ] && echo ok || echo 'with a failure'))"
    return "$status"
}

# -- a restore drill (ADR #556) --------------------------------------------------------------------

# The newest backup restored into a scratch directory on this volume (`netcorenoc-restore
# --verify`), a server started on it with no network listener, the schema read back, the server
# stopped and the directory removed; recorded as a `restore_drill`, timed. What a drill on a fresh
# host proves, short of the host: the chain combines, the WAL replays, and the data is there.
drill() {
    started=$(date -u +%s)
    scratch="$BACKUP_DIR/.drill"
    rm -rf "$scratch"
    mkdir -p "$scratch"
    full=$(latest '*-full')
    if [ -z "$full" ]; then
        record restore_drill netcorenoc-restore "$started" "$(date -u +%s)" false "" "no base backup to restore yet"
        log "restore drill: no base backup yet"
        return 1
    fi
    need=$(( $(du -sk "$BACKUP_DIR/base" | awk '{print $1}') + $(du -sk "$BACKUP_DIR/wal" | awk '{print $1}') ))
    free=$(df -Pk "$BACKUP_DIR" | awk 'NR == 2 {print $4}')
    if [ "$free" -lt "$need" ]; then
        record restore_drill netcorenoc-restore "$started" "$(date -u +%s)" false "" \
            "not enough space on the backup volume for a drill: $((free / 1024)) MiB free, $((need / 1024)) MiB needed"
        log "restore drill: not enough space ($((free / 1024)) MiB free, $((need / 1024)) MiB needed)"
        return 1
    fi
    log "restore drill: restoring from $(basename "$full")"
    ok=false
    detail="the restore failed (netcorenoc-restore); see the backup service's log"
    if sh /usr/local/bin/netcorenoc-restore "$scratch/pgdata" --from "$BACKUP_DIR" --verify 2>&1; then
        detail="the restored server did not open; see the backup service's log"
        # No listener, no archiving, little memory. max_connections and the other limits recovery
        # checks stay the primary's: below them PostgreSQL aborts the recovery.
        if pg_ctl -D "$scratch/pgdata" -l "$scratch/server.log" -w -t 900 -o "-c listen_addresses='' \
                -c unix_socket_directories='$scratch' -c port=5499 -c archive_mode=off \
                -c shared_buffers=32MB -c ssl=off -c synchronous_standby_names=''" start; then
            set -- -h "$scratch" -p 5499 -X -At -v ON_ERROR_STOP=1
            i=0
            while [ "$(psql "$@" -c 'SELECT pg_is_in_recovery()' 2>/dev/null)" != f ] && [ "$i" -lt 900 ]; do
                sleep 2
                i=$((i + 2))
            done
            tables=$(psql "$@" -c "SELECT count(*) FROM pg_tables WHERE schemaname = '$NETCORENOC_DB_SCHEMA'" 2>/dev/null || echo 0)
            elements=$(psql "$@" -c "SELECT count(*) FROM \"$NETCORENOC_DB_SCHEMA\".ne" 2>/dev/null || echo "?")
            if [ "${tables:-0}" -gt 0 ]; then
                ok=true
                detail="restored $(basename "$full") and its WAL, read back: $tables tables, $elements elements"
            else
                detail="the restored server opened, but schema $NETCORENOC_DB_SCHEMA was not there"
            fi
            pg_ctl -D "$scratch/pgdata" -m fast -w stop >/dev/null 2>&1 || true
        else
            grep -E 'FATAL|PANIC|ERROR' "$scratch/server.log" 2>/dev/null | tail -n 5 || true
        fi
    fi
    rm -rf "$scratch"
    record restore_drill netcorenoc-restore "$started" "$(date -u +%s)" "$ok" "" "$detail"
    log "restore drill: $detail ($(( $(date -u +%s) - started )) s)"
    [ "$ok" = true ]
}

# -- what the console asks for (ADR #556) ------------------------------------------------------------

take_request() {
    printf '%s\n' "SELECT :\"schema\".take_backup_request();" \
        | psql -X -q -At -v ON_ERROR_STOP=1 -v schema="$NETCORENOC_DB_SCHEMA" 2>/dev/null || true
}

serve_requests() {
    while kind=$(take_request) && [ -n "$kind" ]; do
        case "$kind" in
            backup) log "a backup asked for from the console"; cycle || true ;;
            restore_drill) log "a restore drill asked for from the console"; drill || true ;;
        esac
    done
}

seconds_until() {  # the next $1 (HH:MM, UTC)
    now=$(date -u +%s)
    at=$(date -u -d "$(date -u +%Y-%m-%d) $1:00" +%s)
    [ "$at" -gt "$now" ] || at=$((at + 86400))
    echo $((at - now))
}

case "${1:-run}" in
    receive)
        receive
        ;;
    once)
        cycle
        ;;
    drill)
        drill
        ;;
    run)
        # Ignore the signal first: `kill 0` reaches this shell too, and would run the trap again
        # until Docker's grace period ends in a SIGKILL.
        trap 'trap "" TERM INT; log "stopping"; kill 0 2>/dev/null; exit 0' TERM INT
        receive &
        if [ -z "$(latest '*-full')" ]; then
            log "no base backup yet: taking the first one now"
            cycle || true
        fi
        while :; do
            next=$(( $(date -u +%s) + $(seconds_until "$BACKUP_AT") ))
            log "next backup at $BACKUP_AT UTC, in $(( (next - $(date -u +%s)) / 60 )) min"
            while [ "$(date -u +%s)" -lt "$next" ]; do
                serve_requests
                left=$(( next - $(date -u +%s) ))
                [ "$left" -le "$REQUEST_POLL_S" ] || left=$REQUEST_POLL_S
                [ "$left" -gt 0 ] || break
                sleep "$left" &
                wait $! || true
            done
            cycle || true
        done
        ;;
    *)
        echo "usage: $0 [run|receive|once|drill]" >&2
        exit 2
        ;;
esac
