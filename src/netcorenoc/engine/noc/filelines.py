"""A text file of a case, read a part at a time and beside the one before it (ADR #602).

A log has more lines than a screen shows or a model should be given, so a reader asks for some of
them, or for those with a phrase in them. A configuration is read for what changed since the last
time the routine kept it. JSON that came on one line is laid out before it is numbered: nobody reads
it the other way.

Pure.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from contextlib import suppress
from difflib import SequenceMatcher
from typing import Any

from netcorenoc.engine.noc import casefiles

__all__ = ["MAX_LINES", "TEXTS", "changes", "lines_of", "part"]

#: The kinds that are read in lines.
TEXTS = frozenset({"text", "json"})
#: The most lines one reading gives, and the most of each.
MAX_LINES = 1000
_LINE = 2000
#: What stands around a change, the changes shown, and past how many lines apart two texts are only
#: compared as sets: finding where each line moved to would hold the process.
_AROUND, _CHANGES, _FAR = 3, 600, 4000
_LAID_OUT = 4 * 1024 * 1024


def lines_of(kind: str, data: bytes) -> list[str]:
    """A file's lines; JSON on few lines is laid out."""
    text = casefiles.readable(data) or ""
    if kind == "json" and len(data) <= _LAID_OUT and text.count("\n") < 3:
        with suppress(ValueError, RecursionError):  # not JSON after all: shown as it came
            text = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    return text.replace("\r\n", "\n").removesuffix("\n").split("\n")


def part(
    lines: Sequence[str], *, first: int = 1, most: int = 400, find: str = ""
) -> dict[str, Any]:
    """Some of the lines from line ``first`` on: with ``find``, those that hold it. ``next`` is the
    line to ask for after them, or None at the end."""
    most, first = min(max(most, 1), MAX_LINES), max(first, 1)
    wanted = find.lower()
    at: list[int] = []
    left = 0
    for number in range(first, len(lines) + 1):
        if wanted and wanted not in lines[number - 1].lower():
            continue
        if len(at) == most:
            left = number
            break
        at.append(number)
    found = sum(wanted in line.lower() for line in lines) if wanted else len(lines)
    return {
        "total": len(lines),
        "found": found,
        "at": at,
        "lines": [lines[n - 1][:_LINE] for n in at],
        "next": left or None,
    }


def _hunk(kind: str, number: int, line: str) -> dict[str, Any]:
    return {"kind": kind, "at": number, "line": line[:_LINE]}


def changes(before: Sequence[str], after: Sequence[str]) -> dict[str, Any]:
    """What is new and what is gone between two texts, with the lines around each: ``kind`` is
    ``new``, ``gone``, ``same`` or ``skip`` (lines left out)."""
    start = 0
    while start < min(len(before), len(after)) and before[start] == after[start]:
        start += 1
    end = 0
    while end < min(len(before), len(after)) - start and before[-1 - end] == after[-1 - end]:
        end += 1
    old, new = before[start : len(before) - end], after[start : len(after) - end]
    if max(len(old), len(new)) > _FAR:
        rows = _apart(old, new, start)
    else:
        rows = _beside(before, after, start, end)
    counted = Counter(row["kind"] for row in rows)
    return {
        "new": counted["new"],
        "gone": counted["gone"],
        "rows": rows[:_CHANGES],
        "more": len(rows) > _CHANGES,
    }


def _apart(old: Sequence[str], new: Sequence[str], start: int) -> list[dict[str, Any]]:
    """The lines only one of them has, when they are too long to be laid side by side."""
    left, right = Counter(old), Counter(new)
    gone, came = left - right, right - left
    rows = []
    for kind, lines, only in (("gone", old, gone), ("new", new, came)):
        for number, line in enumerate(lines, start + 1):
            if only[line] > 0:
                only[line] -= 1
                rows.append(_hunk(kind, number, line))
    return rows


def _beside(
    before: Sequence[str], after: Sequence[str], start: int, end: int
) -> list[dict[str, Any]]:
    """The changes in order, each with the few lines around it."""
    lead, tail = max(start - _AROUND, 0), max(end - _AROUND, 0)
    old, new = before[lead : len(before) - tail], after[lead : len(after) - tail]
    rows: list[dict[str, Any]] = []
    for group in SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(_AROUND):
        if rows:
            rows.append(_hunk("skip", 0, ""))
        for tag, a, b, c, d in group:
            if tag == "equal":
                rows += [_hunk("same", lead + n + 1, new[n]) for n in range(c, d)]
                continue
            rows += [_hunk("gone", lead + n + 1, old[n]) for n in range(a, b)]
            rows += [_hunk("new", lead + n + 1, new[n]) for n in range(c, d)]
    return rows
