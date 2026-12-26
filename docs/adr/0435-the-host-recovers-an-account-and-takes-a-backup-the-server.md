# 435. The host recovers an account and takes a backup; the server refuses arguments

Release: v0.28.0

- **Context**, from a novice and a team deploying from the README: no way back for an only admin who
  forgot a password; no documented backup (`cp` of a WAL database mid-write is not one); `audit
  verify` on a mistyped `NETCORENOC_DB` created an empty database and reported it OK;
  `python -m netcorenoc.main --help` started the server; and `NETCORENOC_TRAP_PORT` in `.env` was
  neither passed to the container nor mapped by `docker-compose.yml`.
- **Decision**: `python -m netcorenoc admin reset-password <user>` (one-time password, sessions
  revoked, audited — the trust boundary of #234) and `python -m netcorenoc backup <file>` (SQLite
  online backup, integrity-checked, never overwrites); every CLI command refuses a missing database;
  the server answers `--help`/`--version` and refuses other arguments; Compose passes and maps the
  trap port. The start-up log names the deciding model and the re-arm window.
