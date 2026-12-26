# 209. What is a layer directory, what stays at the package root, and what keeps its name

Release: v0.15.1

- **Decision**: three layer directories are created — `engine/`, `ingest/`, `crosscutting/` — and
  two existing packages **are** their layer and keep their names: `api/` is http, `store/` is data.
  The package root holds exactly four modules, and they are the process entry surface:
  `__init__.py`, `__main__.py`, `main.py`, `runner.py`. Rejected: `http/api/` and `data/store/`.
  (v0.15.1)
- **Reason**: `python -m netcorenoc.main` is a **public interface** — the `Dockerfile`,
  `deploy/netcorenoc.service`, `flake.nix`, `docker-compose.yml`, `README.md` and the bug-report
  template all print it — so moving `main.py` is a behaviour change, which this release makes none
  of. And `api/routes/static.py` and `store/types.py` locate `ui/` and `migrations/` as
  `Path(__file__).parent.parent / …`: moving either package changes a line that is not an import,
  and the alternative — moving the 47 UI files and 13 migrations too — is churn that buys no layer.
- **The cost, stated**: `api/` and `store/` are directories not named for their layer, so two of
  the guard's five rows stay declarations. Five, not 62 — and every row names a directory, so the
  property the release is for still holds for every module in the tree.
