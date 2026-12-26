# 363. `tzdata` is an operating-system package, not a Python runtime dependency

Release: v0.21.0

- **The constraint was explicit**: mandatory time zones *"with no new Python dependency"*.
- `zoneinfo` is standard library since 3.9 and reads the **system** IANA database. So the appliance
  gains one `apt-get install tzdata` line in `Dockerfile`'s final stage and `pyproject.toml` is
  untouched. The PyPI `tzdata` wheel would have been a second copy of the same database on a
  release cadence nobody watches.
- **The risk this creates, and the instrument for it.** A host without the package has a
  `zoneinfo` that resolves nothing, and every window would fail to compile — silently, at runtime,
  on a machine no test ran on. `tests/test_timezones.py` asserts the curated list resolves on the
  **build** machine, which is not the same machine; :func:`timezone_selfcheck` runs in the
  **running appliance** against the `tzdata` that image actually has and reports a curated entry
  that does not resolve through the operator-warning channel that already carries eight others.
  This is `docs/findings.md` F131's shape exactly — a thing validated where it does not run.
