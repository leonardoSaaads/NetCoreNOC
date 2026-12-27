"""What every part of a plugin's document is checked with (ADR #579).

:class:`At` is a place in the document: what stands there, its path, and the sentence that names
both when it is wrong, with its line. What a text may name is decided once (:class:`Names`): a
misspelt ``{case.titel}`` is found when the document is saved, not on the night it should have said
something. `manifest.py` checks the document as a whole, `actiondoc.py` what it asks the other side
for and `ticketdoc.py` its tickets. Pure.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, NoReturn

from netcorenoc.engine.plugins import template
from netcorenoc.engine.plugins.yamldoc import DocumentError, Lines

__all__ = ["NAME", "PATH", "At", "Names", "condition", "wanted"]

NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
_KEY = r"[A-Za-z0-9_@$-]+"
#: ``result.chat.id``; ``items.0.id``; and of a list the one that is what is asked,
#: ``transitions[to.name=Done].id``.
_ONE_OF = rf"\[{_KEY}(?:\.{_KEY})*=[^\[\]\n]{{1,120}}\]"
_STEP = rf"(?:{_KEY}(?:{_ONE_OF})?|{_ONE_OF})"
PATH = re.compile(rf"{_STEP}(?:\.{_STEP})*")


class At:
    """What stands at one path of the document."""

    def __init__(self, value: Any, path: str, lines: Lines) -> None:
        self.value, self.path, self.lines = value, path, lines

    def fail(self, why: str) -> NoReturn:
        path = self.path
        while path and path not in self.lines:
            path = path.rpartition(".")[0]
        raise DocumentError(why, line=self.lines.get(path), path=self.path)

    def _at(self, key: str | int, value: Any) -> At:
        return At(value, f"{self.path}.{key}" if self.path else str(key), self.lines)

    def each(self, most: int, names: re.Pattern[str] | None = NAME) -> dict[str, At]:
        """Its keys, any that ``names`` allows."""
        if not isinstance(self.value, dict):
            self.fail("a mapping: names, each with what it is")
        if len(self.value) > most:
            self.fail(f"at most {most}")
        for key in self.value:
            if names is not None and not names.fullmatch(key):
                self._at(key, None).fail("a name is lower-case letters, digits and _")
        return {key: self._at(key, value) for key, value in self.value.items()}

    def keys(self, allowed: Iterable[str], required: Iterable[str] = ()) -> dict[str, At]:
        """Its keys, none but ``allowed``."""
        allowed = set(allowed)
        found = self.each(len(allowed), None)
        for key in found:
            if key not in allowed:
                found[key].fail(f"not known here; it may be {', '.join(sorted(allowed))}")
        for key in required:
            if key not in found:
                self.fail(f"{key} is missing")
        return found

    def list(self, most: int) -> list[At]:
        if not isinstance(self.value, list) or not 1 <= len(self.value) <= most:
            self.fail(f"a list of one to {most}")
        return [self._at(i, value) for i, value in enumerate(self.value)]

    def text(self, longest: int, pattern: re.Pattern[str] | None = None, what: str = "") -> str:
        value = self.value
        if isinstance(value, int | float) and not isinstance(value, bool):
            value = str(value)
        if not isinstance(value, str):
            self.fail("a text")
        if not value.strip() or len(value) > longest:
            self.fail(f"one to {longest} characters")
        if pattern is not None and not pattern.fullmatch(value):
            self.fail(what or "not written as it should be")
        return value

    def one_of(self, choices: Iterable[str]) -> str:
        listed = list(choices)
        if self.value not in listed:
            self.fail(f"one of {', '.join(listed)}")
        return str(self.value)

    def flag(self) -> bool:
        if not isinstance(self.value, bool):
            self.fail("true or false")
        return self.value

    def seconds(self, low: float, high: float) -> float:
        value = self.value
        if isinstance(value, bool) or not isinstance(value, int | float):
            self.fail("a number of seconds")
        if not low <= value <= high:
            self.fail(f"{low:g} to {high:g} seconds")
        return float(value)

    def path_in_answer(self, names: Names | None = None) -> tuple[str, ...]:
        """One path into an answer (``result.chat.id``), or several, the first that is there. With
        ``names``, what one of a list is asked to be may name a value: ``[number={number}]``."""
        found = self.list(6) if isinstance(self.value, list) else [self]
        paths = tuple(at.text(200, PATH, "a path, as in result.message_id") for at in found)
        for at, path in zip(found, paths, strict=True):
            if names is not None:
                names.text(at, 200)
            elif "{" in path:
                at.fail("no value goes in this path")
        return paths


class Names:
    """What the document's texts may name, and which of it is a secret."""

    def __init__(
        self,
        known: Iterable[str],
        secrets: Iterable[str],
        groups: Iterable[str],
        pictures: Iterable[str] = (),
    ) -> None:
        self.known, self.secrets = frozenset(known), frozenset(secrets)
        self.pictures = frozenset(pictures)
        #: Prefixes with any name behind them: ``kept.`` is whatever an action saves.
        self.groups = frozenset(groups)

    def __or__(self, more: Iterable[str]) -> Names:
        return Names(self.known | frozenset(more), self.secrets, self.groups, self.pictures)

    def secretly(self, name: str) -> Names:
        """With one more secret among them."""
        secrets = self.secrets | {name}
        return Names(self.known | {name}, secrets, self.groups, self.pictures)

    def has(self, name: str) -> bool:
        return name in self.known or name.partition(".")[0] in self.groups

    def text(self, at: At, longest: int, *, secrets: bool = False) -> str:
        """A text whose values all exist; a secret only where a request is made of it."""
        text = at.text(longest)
        try:
            found = template.names(text)
        except ValueError as exc:
            at.fail(str(exc))
        for name, _filter in found:
            if not self.has(name):
                at.fail(f"nothing is called {{{name}}}")
            if name in self.secrets and not secrets:
                at.fail(f"{{{name}}} is a secret: only a request may hold it")
            if name in self.pictures:
                at.fail(f"{{{name}}} is a picture: it goes under files, or in a condition")
        return text


def condition(at: At, names: Names) -> dict[str, Any]:
    out = {}
    for name, asked in at.each(12, template.FULL_NAME).items():
        if not names.has(name):
            asked.fail(f"nothing is called {name!r}")
        if name in names.secrets:
            asked.fail("a secret decides nothing")
        out[name] = wanted(asked, names)
    return out


def wanted(at: At, names: Names) -> Any:
    """What a condition asks something to be: a word, or another value (``"{ticket}"``)."""
    if isinstance(at.value, str) and "{" in at.value:
        return names.text(at, 300)
    if isinstance(at.value, bool | str | int | float):
        return at.value
    if isinstance(at.value, list):
        for one in at.list(50):
            if not isinstance(one.value, str | int | float | bool):
                one.fail("a word or a number")
            if isinstance(one.value, str) and "{" in one.value:
                names.text(one, 300)
        return at.value
    found = at.keys({"in", "not"})
    if len(found) != 1:
        at.fail("a word, a list of them, {in: a field} or {not: …}")
    if "not" in found:
        return {"not": wanted(found["not"], names)}
    listed = found["in"].text(40, NAME)
    if not names.has(listed):
        found["in"].fail(f"no field is called {listed!r}")
    return {"in": listed}
