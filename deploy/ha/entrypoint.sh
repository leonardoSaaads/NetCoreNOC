#!/bin/sh
# Start Patroni for one PostgreSQL member of the highly available pair (docker-compose.ha.yml,
# ADR #540).
#
# Patroni reads every YAML file of a directory, in name order. The settings shared by every member
# are /etc/patroni/patroni.yml, from the image; the credentials are written here, at each start,
# from the password files db-secret generated — into /tmp, a tmpfs only this process's user can
# read (umask 077). So no password is in the image, in this container's environment, or on a
# command line. The member's own name and addresses come from PATRONI_NAME (Patroni's own
# variables, which override the files).
set -eu

secrets=${NETCORENOC_SECRETS_DIR:-/run/netcorenoc-secrets}
conf=/tmp/patroni
: "${PATRONI_NAME:?set PATRONI_NAME to this member's name, e.g. pg1}"

# A password as a single-quoted YAML scalar: a quote inside it is doubled.
password() {
    [ -s "$secrets/$1" ] || { echo "netcorenoc-patroni: $secrets/$1 is missing or empty" >&2; exit 1; }
    printf "'%s'" "$(sed "s/'/''/g" "$secrets/$1")"
}

umask 077
mkdir -p "$conf"
cp /etc/patroni/patroni.yml "$conf/10-netcorenoc.yml"
api=$(password patroni_api_password)
cat > "$conf/20-credentials.yml" <<EOF
restapi:
  authentication:
    username: patroni
    password: $api
ctl:
  authentication:
    username: patroni
    password: $api
postgresql:
  authentication:
    superuser:
      username: postgres
      password: $(password db_admin_password)
    replication:
      username: replicator
      password: $(password db_replication_password)
    rewind:
      username: rewinder
      password: $(password db_rewind_password)
EOF

export PATRONI_RESTAPI_CONNECT_ADDRESS="${PATRONI_RESTAPI_CONNECT_ADDRESS:-$PATRONI_NAME:8008}"
export PATRONI_POSTGRESQL_CONNECT_ADDRESS="${PATRONI_POSTGRESQL_CONNECT_ADDRESS:-$PATRONI_NAME:5432}"
exec patroni "$conf"
