#!/bin/sh
# Run once by Patroni, on the member that initialises the cluster, after initdb and before any
# standby is cloned from it (docker-compose.ha.yml, ADR #540): the same database and roles the
# single database gets from docker-entrypoint-initdb.d, from the same SQL files
# (deploy/postgres/10-netcorenoc-role.sql, 20-netcorenoc-backup.sql), mounted under
# /etc/netcorenoc/initdb by the compose file.
#
# Patroni passes the superuser's connection string as $1 and sets PGPASSFILE; psql reads the
# application roles' passwords from their files itself, so none is on a command line.
set -eu

url=$1
initdb=${NETCORENOC_INITDB_DIR:-/etc/netcorenoc/initdb}

psql -X -q -v ON_ERROR_STOP=1 -d "$url" -c 'CREATE DATABASE netcorenoc'
for sql in "$initdb"/*.sql; do
    [ -e "$sql" ] || { echo "netcorenoc-post-bootstrap: no SQL file in $initdb" >&2; exit 1; }
    echo "netcorenoc-post-bootstrap: $sql"
    { printf '\\connect netcorenoc\n'; cat "$sql"; } | psql -X -q -v ON_ERROR_STOP=1 -d "$url"
done
