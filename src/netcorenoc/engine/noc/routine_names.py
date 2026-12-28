"""The words every check of a routine uses: its error, its texts, and what a text may name (ADR
#533).

Split from `routine_steps.py` at the 400-line guard: the checks of a step, of what it saves and of
the routine as a whole all say where something is wrong the same way, and ask the same
:class:`Names` whether a value exists.

Pure.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from netcorenoc.engine.noc.routine_eval import (
    CASE_VALUES,
    COMMON_FIELDS,
    FIELDS,
    KEPT_FIELDS,
    references,
)

__all__ = ["NAME", "OPEN", "Names", "PlaybookError", "bounded", "keys", "number", "strings", "text"]

NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
#: The actions whose answer has fields of its own naming: a routine's, a plugin's.
OPEN = ("plugin", "routine")


class PlaybookError(ValueError):
    """A routine this appliance will not store or run, with the path to what is wrong."""


def keys(
    where: str, value: Any, allowed: set[str], required: frozenset[str] | set[str] = frozenset()
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise PlaybookError(f"{where}: an object")
    extra = sorted(set(value) - allowed)
    if extra:
        raise PlaybookError(f"{where}: unknown key {extra[0]!r}")
    missing = sorted(required - set(value))
    if missing:
        raise PlaybookError(f"{where}: {missing[0]!r} is required")
    return value


def strings(where: str, value: Any, *, most: int, longest: int) -> list[str]:
    if not isinstance(value, list) or len(value) > most:
        raise PlaybookError(f"{where}: a list of at most {most}")
    if not all(isinstance(v, str) and 0 < len(v) <= longest for v in value):
        raise PlaybookError(f"{where}: each a non-empty text of at most {longest} characters")
    return value


def text(where: str, value: Any, longest: int) -> str:
    if not isinstance(value, str) or len(value) > longest:
        raise PlaybookError(f"{where}: a text of at most {longest} characters")
    return value


class Names:
    """What a text in this routine may name: the case's values, its inputs, what its steps save,
    and its steps' fields."""

    def __init__(
        self,
        inputs: set[str],
        saved: set[str],
        steps: Mapping[str, str | None],
        limited: frozenset[str] = frozenset(),
        keeping: frozenset[str] = frozenset(),
    ):
        self.plain = set(CASE_VALUES) | inputs | saved
        self.steps = steps  # step name → its action (None for an end)
        #: The readings that have a limit: what `within` may ask about (ADR #594).
        self.limited = limited
        #: The steps whose answer is a file of the case (ADR #602).
        self.keeping = keeping

    def check(self, where: str, text: str) -> str:
        try:
            names = references(text)
        except ValueError as exc:
            raise PlaybookError(f"{where}: {exc}") from None
        for name in names:
            self.known(where, name)
        return text

    def known(self, where: str, name: str) -> None:
        if "." not in name:
            if name not in self.plain:
                raise PlaybookError(
                    f"{where}: {{{name}}} is not the case's ip, port, interface, index, entity "
                    "or vendor, an input or a saved value"
                )
            return
        step, field = name.split(".", 1)
        action = self.steps.get(step)
        if action is None:
            raise PlaybookError(f"{where}: {{{name}}} — no step {step!r} that acts")
        if action in OPEN or field in FIELDS[action] | COMMON_FIELDS:
            return
        if field not in KEPT_FIELDS:
            raise PlaybookError(f"{where}: a {action} step has no field {field!r}")
        if step not in self.keeping:
            raise PlaybookError(f"{where}: {{{name}}} — step {step!r} does not `keep` its answer")


def number(where: str, value: Any) -> None:
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise PlaybookError(f"{where}: a number")


def bounded(where: str, args: Mapping[str, Any], key: str, low: int, high: int) -> None:
    value = args.get(key, low)
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise PlaybookError(f"{where}.{key}: {low} to {high}")
