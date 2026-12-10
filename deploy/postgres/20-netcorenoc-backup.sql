-- The backup service's role, and what the appliance may read of the cluster's health (ADR #540).
--
-- Run by the postgres image when its data directory is first initialised, after
-- 10-netcorenoc-role.sql. A cluster made before this file existed runs it once by hand
-- (MIGRATION.md); it may be run again — it creates what is missing and sets the password from
-- the generated file:
--
--   docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/netcorenoc-secrets/db_admin_password)" \
--     psql -U postgres -d netcorenoc -f /docker-entrypoint-initdb.d/20-netcorenoc-backup.sql'
--
--   netcorenoc_backup  REPLICATION: streams WAL (pg_receivewal) and takes base backups; and
--                      pg_read_all_data: pg_dump reads every table and writes none. `db migrate`
--                      lets it call record_backup_run (NETCORENOC_DB_BACKUP_ROLE), and nothing else.
--   netcorenoc_app     pg_monitor: Settings → Availability reads its standbys' state and lag, and
--                      the replication slots; it reads statistics and settings, and changes none.
\set ON_ERROR_STOP on
\set backup_password `cat /run/netcorenoc-secrets/db_backup_password`
SELECT 'CREATE ROLE netcorenoc_backup LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE REPLICATION'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'netcorenoc_backup') \gexec
ALTER ROLE netcorenoc_backup LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE REPLICATION
    PASSWORD :'backup_password';
GRANT pg_read_all_data TO netcorenoc_backup;
GRANT CONNECT ON DATABASE netcorenoc TO netcorenoc_backup;
GRANT pg_monitor TO netcorenoc_app;
