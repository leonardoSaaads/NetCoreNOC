"""The migrations are immutable, gapless and indexed (ADR #559).

Every installed database records each step's SHA-256, so a step edited after it reached `main` turns
into a warning on every appliance that already applied it — and a second file with a number that is
taken is worse: the runner sees the number as done and skips it in silence. These hold the folder to
the rules its README states.
"""

from __future__ import annotations

import re

from netcorenoc.store import Store
from netcorenoc.store.core.types import MIGRATIONS_DIR

import pins

_NAME = re.compile(r"^(\d{4})_[a-z0-9]+(?:_[a-z0-9]+)*\.sql$")


def _scripts() -> list[str]:
    return sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))


def test_every_step_is_named_numbered_once_and_leaves_no_gap() -> None:
    numbers = []
    for name in _scripts():
        found = _NAME.match(name)
        assert found, f"{name}: a migration is NNNN_<noun>.sql"
        numbers.append(int(found[1]))
    assert numbers == list(range(31, 31 + len(numbers))), (
        "the steps are not 0031, 0032, … one file each: the runner skips a number it has applied"
    )
    assert numbers[-1] == Store.latest_schema_version()


def test_the_runner_reads_this_folder_and_nothing_is_kept_below_it() -> None:
    nested = [str(p.relative_to(MIGRATIONS_DIR)) for p in MIGRATIONS_DIR.rglob("*.sql")]
    assert sorted(nested) == _scripts(), "a script below migrations/ is never applied"


def test_no_step_changed_after_it_was_released() -> None:
    """`sha256sum -c`'s own format, so the same file checks a checkout by hand."""
    pinned, actual = pins.pinned_migrations(), pins.migrations()
    changed = sorted(name for name in pinned if actual.get(name) != pinned[name])
    assert not changed, (
        f"{changed} changed or went missing. Every installed database holds the old checksum: put "
        "the file back and write the change as the next step."
    )
    assert sorted(actual) == sorted(pinned), (
        f"no checksum for {sorted(set(actual) - set(pinned))}: python tests/support/pins.py --write"
    )


def test_every_step_says_why_and_is_in_the_index() -> None:
    index = (MIGRATIONS_DIR / "README.md").read_text(encoding="utf-8")
    listed = re.findall(r"^\| `(\d{4}_\w+\.sql)` \|", index, re.M)
    assert listed == _scripts(), "migrations/README.md's table is not the folder, in order"
    for name in _scripts():
        first = (MIGRATIONS_DIR / name).read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("-- "), f"{name} opens without saying what it is for"
