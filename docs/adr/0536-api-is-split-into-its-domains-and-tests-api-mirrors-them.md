# 536. `api/` is split into its domains, and `tests/api/` mirrors them

Release: v0.31.0

- **Context**: the owner deferred this split from the round of ADR #535 and asked for it now.
  `api/` held 51 modules at its root and 57 route modules in `api/routes/`. DECISIONS #278 kept one
  flat `routes/` because, at 15 route modules, no route module imported another and a functional
  grouping averaged 2.4 files. At 108 modules both premises had gone: two route modules import
  another (`brokers/broker_snmp` → `settings/snmp`, `cases/case_feed` → `cases/case_email`), and
  the helpers each route group imports already formed clusters in the import graph.
- **Decision**:
  1. **One package per domain, derived from the import graph and each route's URL prefix**: `core/`
     (the machinery every route module imports), `models/` (the request models, `models_x.py`
     becoming `models/x.py`), and eleven domains: `web`, `access`, `settings`, `situations`,
     `learning`, `network`, `brokers`, `noc`, `cases`, `customers`, `agents`. A view or gate lives
     in the domain that uses it; `core/` holds what several domains share. This is package by
     feature, the layout FastAPI's larger code bases converge on, and it spends the second nesting
     level the way `engine/` already does (DECISIONS #210): `api/<domain>/<module>.py`.
  2. **A move, not a rewrite.** Module names are kept except where two would collide in one
     package (`routes/mcp.py` → `agents/mcp_endpoint.py`, beside `agents/mcp.py`). `app.py`
     registers each route module in the same order, as `<domain>.<module>.register(app, ctx)`, so
     the route baseline is unchanged; each domain's `__init__.py` imports its route modules for it,
     as `routes/__init__.py` did.
  3. **`core/` and `models/` import no domain**, which
     `tests/repo/test_layers.py::test_the_api_core_imports_no_domain` asserts from the AST. The
     domains may import each other where the graph says they do (`cases` → `noc` for its gate,
     `agents` → `cases` to close a case).
  4. **`tests/api/` gets the same folders.** Five test modules imported a helper from another test
     module, which only worked while they shared a folder: three moved beside what they import
     (`test_active` beside `test_activity`, `test_noc_automation` beside the routine tests, the
     customer-access tests together under `access/`), and the scope helper two folders use moved to
     `tests/support/scopeutil.py`, since a test module is not a helper library.
- **Consequences**: no behaviour change. The OpenAPI document grows by the few characters handler
  docstrings gained naming their new paths, which moves the behaviour record's schema lines and
  nothing else; the src pin moves with the tree.
