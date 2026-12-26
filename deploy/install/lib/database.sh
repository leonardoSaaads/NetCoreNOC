# shellcheck shell=bash
# The database question (ADR #547): its own PostgreSQL, or one the operator already runs.

db::ask() {
  ui::choose db "Which PostgreSQL?" bundled \
    "bundled|Its own PostgreSQL 18, set up and backed up by NetCoreNOC" \
    "managed|One you already run: Supabase, RDS, Cloud SQL, Azure, Neon, your own cluster"
  [ "${CFG[db]}" = managed ] || return 0
  ui::hint "Supabase: Project Settings → Database → Connection string → Session pooler (port 5432;"
  ui::hint "not the transaction pooler, port 6543). Give the URL without its password."
  ui::ask db_url "Its connection URL" ""
  case ${CFG[db_url]} in
    postgresql://*@* | postgres://*@*) ;;
    postgresql://* | postgres://*) ui::die "the database URL names no user: postgresql://USER@HOST:5432/DATABASE" ;;
    *) ui::die "the database URL starts with postgresql://" ;;
  esac
  case ${CFG[db_url]#*://} in
    *:*@*) ui::die "the URL holds a password: give it without (it is asked next, and kept in a file)" ;;
    *.supabase.co*:6543*) ui::die "port 6543 is Supabase's transaction pooler: it shares one connection among clients, and the lock that keeps one appliance per database needs its own. Use the session pooler, port 5432" ;;
  esac
  ui::hint "Its CA certificate proves who answers (Supabase: Database → Settings → SSL → Download)."
  ui::ask db_ca_file "The file with it (- : none; encrypted, the server's identity not checked)" "-"
  if [ "${CFG[db_ca_file]}" = - ]; then
    CFG[db_ca_file]=""
  else
    [ -r "${CFG[db_ca_file]}" ] || ui::die "--db-ca-file ${CFG[db_ca_file]}: not a readable file"
    grep -q 'BEGIN CERTIFICATE' "${CFG[db_ca_file]}" || ui::die "--db-ca-file ${CFG[db_ca_file]}: not a PEM certificate"
  fi
}

# db::url USER CA — the URL as the appliance uses it: that user (empty: the URL's own), and TLS
# always: verified against the CA mounted at CA, or without one encrypted at least (left alone, the
# driver would go on in clear text with a server that offers no TLS). A mode already chosen is kept.
db::url() {
  local url=${CFG[db_url]} user=$1 ca=$2 rest query="" pair kept=""
  rest=${url#*://}
  [ -n "$user" ] && url="${url%%://*}://$user@${rest#*@}"
  case $url in *\?*) query=${url#*\?} url=${url%%\?*} ;; esac
  while [ -n "$query" ]; do
    pair=${query%%&*}
    case $query in *\&*) query=${query#*&} ;; *) query="" ;; esac
    case $pair in
      sslmode=* | sslrootcert=*) [ -n "$ca" ] || kept+="&$pair" ;;
      *) kept+="&$pair" ;;
    esac
  done
  if [ -n "$ca" ]; then
    kept+="&sslmode=verify-full&sslrootcert=$ca"
  else
    case $kept in *"&sslmode="*) ;; *) kept+="&sslmode=require" ;; esac
  fi
  printf '%s?%s' "$url" "${kept#&}"
}

# db::runtime_user — the role the appliance runs as, which the migration makes (ADR #576). Through
# Supabase's pooler a user is ROLE.PROJECT, whichever role owns the schema.
db::runtime_user() {
  local user=${CFG[db_url]#*://}
  user=${user%%@*}
  case $user@${CFG[db_url]#*@} in
    netcorenoc_app[.@]*) ui::die "the database URL is the owner's (Supabase: postgres): netcorenoc_app is the role made for the appliance" ;;
    postgres.*@* | *.*@*.pooler.supabase.com[:/]*) printf 'netcorenoc_app.%s' "${user##*.}" ;;
    *) printf 'netcorenoc_app' ;;
  esac
}

# db::password DEST — the managed database's password, into a file only root reads.
db::password() { ui::secret db_password_file "The database password" "$1"; }
