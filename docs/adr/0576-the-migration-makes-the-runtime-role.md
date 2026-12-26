# 576. On a managed database, the migration makes the role the appliance runs as

Release: v0.32.0

- **Context**: the appliance runs as a role that owns nothing (#453). The bundled PostgreSQL creates it and
  CloudNativePG keeps it; a managed database has the owner its provider made and nothing else. On Kubernetes
  the installer gave the chart that owner twice, and a chart that required a CA nobody had been asked for:
  **`--db managed` on k3s had never installed**, and would have run as the owner.
- **Decision**: `db migrate`, already running as the owner, makes `netcorenoc_app` when it is given that
  role's URL and password (`NETCORENOC_DB_RUNTIME_URL`), then grants as before. The installer makes the
  password and derives the URL (`postgres.<project>` becomes `netcorenoc_app.<project>`); the chart passes it.
- **The password is never sent**: the server gets a SCRAM verifier computed here, as `psql`'s `\password`
  does. A server that logs DDL would keep `CREATE ROLE … PASSWORD '…'` as it was typed. Supabase logs DDL and
  masks it (`'{REDACTED}'`, seen in a project's logs); PostgreSQL by itself does not.
- **A role that signs in is left alone**: an upgrade changes nothing. One whose password is refused gets the
  one given; a pooler with no connection left says nothing about the password, and changes nothing.
- **TLS is always asked for**: `--db-ca-file` verifies who answers. Without it the URL says
  `sslmode=require`, since the driver's own default goes on in clear text with a server that offers no TLS,
  and the installer says that the identity is not checked.
- **Supabase's port 6543 is refused** before anything is installed; the appliance refuses it too (#575).
- **The screen knows it**: Availability drew no database at all with one outside the cluster, and told the
  reader to run installer commands that refuse a managed one. It is drawn beside the cluster, and the fix of
  the backup and drill checks is to record what the provider did.
- **What keeps it working**: CI renders the chart with the values the installer writes, for each answer about
  the database. That is the check that was missing.
