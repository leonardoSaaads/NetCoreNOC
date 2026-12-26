# 278. `api/routes/`, derived from the import graph, and the guard that would have gone quiet

Release: v0.16.2

- **Decision** (decision 6): the twelve `routes_*.py` modules move to `api/routes/` and drop the
  prefix — `api/routes/read.py`, `api/routes/lifecycle.py`. The seven that remain at `api/` are the
  machinery every route consumes: `app`, `context`, `declare`, `models`, `perimeter`,
  `governance_cache`, `__init__`. The HTTP surface is unchanged and the behaviour record is the gate.
- **Reason, derived rather than chosen**: v0.15.1's method is to read the import graph, and it gives
  exactly **one** boundary here. Every route module imports `context`, `declare` and `models`; the
  machinery imports no route module except `app.py`, which assembles them; and **no route module
  imports another** — measured, twelve of twelve. A functional five-way split (read / operate /
  model / administer / public) would be a grouping the code does not exhibit, and five directories
  averaging 2.4 files is worse navigation than one list of twelve.
- **What the move found, which is the reason it earned its place**: `tests/apisource.py` — the corpus
  four text-scanning guards read (F28, F34, F39, and the scorer caveat) — globs `PKG_DIR.glob("*.py")`,
  **non-recursively**, and asserts the concatenation exceeds `MIN_SOURCE_CHARS = 60 000`. The seven
  machinery modules alone are 74 640 characters, so a move into a subdirectory would have dropped
  every route module from the corpus and left all four guards passing over source that contains no
  routes. Both halves are repaired in the move's own commit: the walk is recursive, and the floor is
  raised to a figure a subset cannot clear. F98.
- **Trade-off accepted**: twelve renames and every path-pinning reference updated in the same commit.
  Nothing else changes; `MODULE_ORDER` keeps registration order, which is what makes the scanning
  guards' slices mean what they meant.
