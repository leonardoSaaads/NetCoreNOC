# 559. Every layer in folders by subject, every screen in a folder of its own

Release: v0.31.0

- **Context**: `store/` held 49 modules side by side, `crosscutting/` 25, `ingest/` 15 and
  `ui/app/` 41 beside `views/<plane>/parts/`, a folder of 114 parts whose names alone said which
  screen each belonged to. `noc_`, `mw_` and `maintenance_` prefixes did a folder's work, and the
  console's test of 4 800 lines and 480 lines of pinned hashes inside a test did the same to
  `tests/`. #536 had already done this for `api/`.
- **Decision**: moves only, as #536 — nothing rewritten, names kept but for a prefix the folder now
  says (`store/noc_cases.py` → `store/noc/cases.py`).
  - `store/`: `core`, `situations`, `learning`, `network`, `maintenance`, `access`, `noc`,
    `upkeep`, `cli`. `crosscutting/`: `identity`, `rbac`, `shaping`, `auditing`, `mailing`,
    `sealing`, `process`. `ingest/`: `wire`, `vocabulary`, `pipeline`.
  - `ui/app/`: `core`, `shell`, `signin`, `widgets`, `charts`, and `views/<plane>/<screen>/` with
    the screen and the parts only it uses.
  - `migrations/` stays flat and its files untouched: each installed database holds their SHA-256,
    and the runner reads that one folder. It gains an index (`README.md`) and a guard: gapless
    numbers, one file each — the runner would skip the second in silence — and no change after
    release.
  - `tests/`: the console's test is one module per screen; the byte pins are files under
    `fixtures/`, rewritten by `make pins`.
  - `eval/` and `tools/` keep their layout: their paths are commands people type and guides quote,
    and nine tools with a table are not a tree to search.
- **Consequences**: an import of a moved module changes; the package's own API (`netcorenoc.store`,
  the CLI, the HTTP surface) does not — the behaviour record differs only in the moved files' paths.
  History (the changelog, these entries, `docs/analysis/`) keeps the paths it was written with.
  A database whose address is a socket or a loopback reads "postgres" on Availability, not its
  address, which also makes that record the same on every developer's machine.
