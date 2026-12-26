# 263. A schema probe at `open()`, not an `OperationalError` per write

Release: v0.16.1

- **Decision**: `Store._has_bag_key` is answered once by `PRAGMA table_info(feedback)` after the
  migrations, exactly as `_has_lifecycle` is (#250). On a database frozen below `0015`,
  `add_feedback` issues the v0.16.0 statement byte-for-byte.
- **Reason**: `tests/test_upgrade.py` runs the **current** store against a frozen migration
  directory, which is what makes *"the migration changes behaviour and the code does not"*
  checkable at all. Without the probe that fixture does not fail — it **hangs**, because the
  `OperationalError` escapes into a started engine whose task nobody cancels, which is Appendix B's
  *"a red that was a hang"* and cost this release ten minutes of a `SIGKILL` bisect.
- **Trade-off**: one branch on the busiest write path in the API layer, and a second probe query at
  startup. Accepted for the reason #250 accepted the first: a caught exception per call infers the
  schema from a failure instead of asking once.
- **Measured**: six of twelve `test_upgrade.py` tests hung before the probe; twelve pass after it,
  and the six pinned literals moved from `latest_schema_version() == 14` to `== 15`, which is this
  release's only intended diff in that file.
