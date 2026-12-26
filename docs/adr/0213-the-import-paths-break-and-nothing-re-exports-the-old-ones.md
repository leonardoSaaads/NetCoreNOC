# 213. The import paths break, and nothing re-exports the old ones

Release: v0.15.1

- **Decision**: `from netcorenoc.correlate import …` becomes
  `from netcorenoc.engine.correlate.correlate import …`, with no compatibility re-export in any
  `__init__.py`. `netcorenoc`, `netcorenoc.main`, `netcorenoc.api` and `netcorenoc.store` are
  unchanged, so every documented entry point still resolves. (v0.15.1)
- **Reason**: pre-alpha, zero users, and every importer is in this repository, so the whole cost
  is one mechanical rewrite `mypy --strict` and the suite verify. A re-export would make the old
  path work forever and the tree's truth optional — the defect this release exists to remove.
  `test_structure.py::SUBMODULES` enumerates the new paths, so one that does not resolve from the
  **installed** package is a red test rather than a runtime error.
