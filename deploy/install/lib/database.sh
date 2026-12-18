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
    postgresql://* | postgres://*) ;;
    *) ui::die "the database URL starts with postgresql://" ;;
  esac
  case ${CFG[db_url]#*://} in
    *:*@*) ui::die "the URL holds a password: give it without (it is asked next, and kept in a file)" ;;
  esac
}

# db::password DEST — the managed database's password, into a file only root reads.
db::password() { ui::secret db_password_file "The database password" "$1"; }
