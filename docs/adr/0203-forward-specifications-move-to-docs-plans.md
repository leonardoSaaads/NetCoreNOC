# 203. Forward specifications move to `docs/plans/`

Release: v0.15.0

- **Decision**: `docs/architecture/` becomes `docs/plans/`, and `docs/architecture.md` is the
  reader-facing description of what exists.
- **Reason**: the two are different jobs and the old name was doing both. `docs/architecture.md`
  beside a `docs/architecture/` directory is a tree a reader has to guess at; "what is built" and
  "what is specified but not built" is a distinction worth putting in the path.
