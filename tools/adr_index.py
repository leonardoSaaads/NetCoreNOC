"""Write or check `docs/adr/INDEX.md`, the list of every decision by release (ADR #566).

A decision is one file, `docs/adr/NNNN-its-title.md`: a `# N. Title` heading, a `Release:` line,
then the entry. The index is derived from those files and never edited by hand.

    python tools/adr_index.py           # write it (make adr-index)
    python tools/adr_index.py --check   # exit 1 when it is not what the files say

`tests/repo/test_documentation.py` runs the check, and refuses a file whose name and number
disagree or a number used twice.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

ADR = Path(__file__).resolve().parent.parent / "docs" / "adr"
INDEX = "INDEX.md"
_NAME = re.compile(r"(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*\.md")
_HEADING = re.compile(r"# (\d+)\. (\S.*)")
_RELEASE = re.compile(r"Release: (\S.*)")

INTRO = """# Decisions, by release

Written by `make adr-index` from the files of this folder; do not edit it. `#N`, `ADR #N` and
`DECISIONS #N` anywhere in this repository name the file whose name starts with that number. The
rules are in [`README.md`](README.md).
"""


class Decision(NamedTuple):
    number: int
    title: str
    release: str
    file: str


def read(path: Path) -> Decision:
    """One decision's file, or a ValueError saying what its shape lacks."""
    name = _NAME.fullmatch(path.name)
    lines = path.read_text(encoding="utf-8").split("\n", 3)
    heading = _HEADING.fullmatch(lines[0])
    release = _RELEASE.fullmatch(lines[2]) if len(lines) > 2 else None
    if name is None or heading is None or release is None or lines[1]:
        raise ValueError(
            f"{path.name}: a decision is NNNN-title.md, holding `# N. Title`, a blank line and "
            "`Release: vX.Y.Z`"
        )
    if int(name[1]) != int(heading[1]):
        raise ValueError(f"{path.name}: its name says {int(name[1])}, its heading {heading[1]}")
    return Decision(int(heading[1]), heading[2], release[1].split(" · ")[0], path.name)


def decisions(folder: Path = ADR) -> list[Decision]:
    """Every decision, by number; a ValueError when two share one."""
    found = sorted(read(p) for p in folder.glob("[0-9]*.md"))
    numbers = [d.number for d in found]
    twice = sorted({n for n in numbers if numbers.count(n) > 1})
    if twice:
        raise ValueError(f"decision numbers used twice: {twice}")
    return found


def _newest_first(releases: Iterable[str]) -> list[str]:
    return sorted(releases, key=lambda r: [int(n) for n in re.findall(r"\d+", r)], reverse=True)


def render(found: list[Decision]) -> str:
    out = [INTRO]
    for release in _newest_first({d.release for d in found}):
        out.append(f"\n## {release}\n\n")
        out += [f"- [{d.number}]({d.file}) {d.title}\n" for d in found if d.release == release]
    return "".join(out)


def main(argv: list[str]) -> int:
    if {"-h", "--help"} & set(argv):
        print(__doc__)
        return 0
    try:
        text = render(decisions())
    except ValueError as exc:
        print(f"adr-index: {exc}", file=sys.stderr)
        return 1
    if "--check" not in argv:
        (ADR / INDEX).write_text(text, encoding="utf-8")
        return 0
    if (ADR / INDEX).read_text(encoding="utf-8") == text:
        return 0
    print(f"adr-index: docs/adr/{INDEX} is not what the files say: make adr-index", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
