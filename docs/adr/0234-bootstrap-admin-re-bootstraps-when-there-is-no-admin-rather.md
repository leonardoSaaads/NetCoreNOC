# 234. `bootstrap_admin` re-bootstraps when there is no admin, rather than when there are no users

Release: v0.15.3

- **Decision**: guard on `count_enabled_admins() == 0`, not `count_users() > 0`, and give the
  recovered account a free username (`admin`, else `recovery-admin`, else `recovery-admin-2`…) so
  it cannot collide with the demoted one. A CLI recovery command was considered and rejected.
- **Reason**: the function's own docstring said *"create the initial admin"* and its guard asked a
  different question; this is that guard corrected, not a new mechanism. A CLI command needs the
  locked-out operator to have shell access **and** to know the command exists, which is exactly what
  the person in F79 does not have — they have a browser and a restart. Security cost, stated: an
  attacker who can restart the process and read its log already owns the appliance, so minting an
  admin on a database with none lowers no barrier that was still standing.
- **Measured**: on the F79 database — two users, zero enabled admins — the shipped guard returns
  `None` and the corrected one mints a password. **The operator who is locked out today restarts
  the appliance and reads the new password from the log**; `docs/troubleshoot.md` says so.
