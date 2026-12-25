"""The byte pins, in one place, and the one command that rewrites them (ADR #559).

A pin turns "did anything move?" into a line a reviewer reads. Each is a text file under
`tests/fixtures/`, compared by the test that owns it and **recomputed over the whole tree**, never
against the entries already there::

    python tests/support/pins.py --write     # after a deliberate change to src/

* `src-tree.txt` — every file under `src/` but the version's, as one digest and a count; compared
  by `tests/repo/test_architecture.py`.
* `ui-files.txt` — each console file: SHA-256, bytes, path; by `tests/ui/test_build_step.py`.
* `migrations.sha256` — each migration, in `sha256sum`'s format; by
  `tests/store/test_migrations.py`.

A migration's checksum is written once: every installed database holds it, so `--write` adds a new
step's and refuses to replace one. The HTTP surface has its own record and command
(`tests/support/behaviour_identity.py --write`), because it needs a running appliance.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import paths

__all__ = [
    "MIGRATIONS",
    "SRC_TREE",
    "UI_FILES",
    "is_source",
    "migrations",
    "pinned_migrations",
    "pinned_src",
    "pinned_ui",
    "src_tree",
    "ui_files",
]

SRC_TREE = paths.FIXTURES / "src-tree.txt"
UI_FILES = paths.FIXTURES / "ui-files.txt"
MIGRATIONS = paths.FIXTURES / "migrations.sha256"
_UI = paths.PKG / "ui"
_MIGRATIONS = paths.PKG / "migrations"
#: The one file under `src/` a release always touches: `__version__` and nothing else.
_VERSION_FILE = "src/netcorenoc/__init__.py"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_source(relative: str) -> bool:
    """Tracked source only: `__pycache__` and `*.egg-info` appear from merely importing it."""
    parts = relative.split("/")
    built = any(part == "__pycache__" or part.endswith(".egg-info") for part in parts)
    return not built and not relative.endswith(".pyc") and relative != _VERSION_FILE


def src_tree() -> tuple[str, int]:
    """The digest over `src/`, and how many files it covers.

    Each path is hashed beside its contents, so a **move** changes it even when no byte of any file
    did. Sorted by the POSIX string: the order is part of the pin."""
    found = sorted(
        relative
        for path in paths.SRC.rglob("*")
        if path.is_file() and is_source(relative := path.relative_to(paths.REPO_ROOT).as_posix())
    )
    digest = hashlib.sha256()
    for relative in found:
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256((paths.REPO_ROOT / relative).read_bytes()).digest())
    return digest.hexdigest(), len(found)


def ui_files() -> dict[str, tuple[str, int]]:
    """Every shipped console file: path → (SHA-256, bytes)."""
    return {
        path.relative_to(_UI).as_posix(): (_sha256(path), path.stat().st_size)
        for path in sorted(_UI.rglob("*"), key=lambda p: p.relative_to(_UI).as_posix())
        if path.is_file() and ".well-known" not in path.parts
    }


def migrations() -> dict[str, str]:
    """Every migration: file name → SHA-256, as `schema_migrations` records it."""
    return {path.name: _sha256(path) for path in sorted(_MIGRATIONS.glob("*.sql"))}


def pinned_src() -> tuple[str, int]:
    digest, count = SRC_TREE.read_text(encoding="ascii").split()
    return digest, int(count)


def pinned_ui() -> dict[str, tuple[str, int]]:
    pinned = {}
    for line in UI_FILES.read_text(encoding="utf-8").splitlines():
        digest, size, path = line.split(maxsplit=2)
        pinned[path] = (digest, int(size))
    return pinned


def pinned_migrations() -> dict[str, str]:
    lines = MIGRATIONS.read_text(encoding="ascii").splitlines()
    return {name: digest for digest, name in (line.split("  ", 1) for line in lines)}


def write() -> int:
    was = pinned_migrations() if MIGRATIONS.exists() else {}
    now = migrations()
    changed = sorted(name for name, digest in was.items() if now.get(name) != digest)
    if changed:
        print(f"refused: {', '.join(changed)} is already applied somewhere; write the next step")
        return 1
    MIGRATIONS.write_text("".join(f"{now[n]}  {n}\n" for n in sorted(now)), encoding="ascii")
    ui = ui_files()
    UI_FILES.write_text(
        "".join(f"{digest} {size:>7} {path}\n" for path, (digest, size) in ui.items()),
        encoding="utf-8",
    )
    digest, count = src_tree()
    SRC_TREE.write_text(f"{digest} {count}\n", encoding="ascii")
    print(f"src/ {digest[:12]}… {count} files; ui/ {len(ui)} files; {len(now)} migrations")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] != ["--write"]:
        raise SystemExit("usage: python tests/support/pins.py --write")
    raise SystemExit(write())
