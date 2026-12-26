"""How each part of a plugin's document is checked (ADR #579).

:class:`At` is a place in the document: what stands there, its path, and the sentence that names
both when it is wrong, with its line. `manifest.py` checks the document as a whole; each part is
checked here. What a text may name is decided once (:class:`Names`): a misspelt ``{case.titel}`` is
found when the document is saved, not on the night it should have said something.

**Where a request goes can only be written, or typed into an address field.** The host of a URL is
never filled from a case, a message or an input: nothing that arrives from outside can choose where
a customer's token is sent. Pure.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any, NoReturn, TypeVar

from netcorenoc.engine.plugins import template
from netcorenoc.engine.plugins.model import Action, Input, Reading, Request, Rule
from netcorenoc.engine.plugins.yamldoc import DocumentError, Lines

__all__ = [
    "NAME",
    "READING",
    "At",
    "Names",
    "action",
    "address",
    "condition",
    "headers",
    "pair",
    "reading",
    "request",
    "rule",
]

T = TypeVar("T")
NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
_PATH = re.compile(r"[A-Za-z0-9_@$-]+(?:\.[A-Za-z0-9_@$-]+)*")
_TOOL = re.compile(r"[A-Za-z0-9_.-]{1,128}")
_HEADER = re.compile(r"[A-Za-z0-9-]{1,64}\??")
_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
#: The request's own business: a document that sets these would argue with the client.
_NOT_YOURS = frozenset({"host", "content-length", "transfer-encoding", "connection"})
READING = {"ok", "error", "ignore", "retry", "wait", "moved"}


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

    def path_in_answer(self) -> tuple[str, ...]:
        """One path into an answer (``result.chat.id``), or several, the first that is there."""
        found = self.list(6) if isinstance(self.value, list) else [self]
        return tuple(at.text(200, _PATH, "a path, as in result.message_id") for at in found)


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
    for name, wanted in at.each(12, template.FULL_NAME).items():
        if not names.has(name):
            wanted.fail(f"nothing is called {name!r}")
        if name in names.secrets:
            wanted.fail("a secret decides nothing")
        out[name] = _wanted(wanted, names)
    return out


def _wanted(at: At, names: Names) -> Any:
    if isinstance(at.value, bool | str | int | float):
        return at.value
    if isinstance(at.value, list):
        for one in at.list(50):
            if not isinstance(one.value, str | int | float | bool):
                one.fail("a word or a number")
        return at.value
    found = at.keys({"in", "not"})
    if len(found) != 1:
        at.fail("a word, a list of them, {in: a field} or {not: …}")
    if "not" in found:
        return {"not": _wanted(found["not"], names)}
    listed = found["in"].text(40, NAME)
    if not names.has(listed):
        found["in"].fail(f"no field is called {listed!r}")
    return {"in": listed}


def _leaves(at: At, names: Names, depth: int = 0) -> Any:
    """A JSON body: any shape, every text in it checked."""
    if depth > 10:
        at.fail("nested too deep")
    if isinstance(at.value, dict):
        return {k: _leaves(v, names, depth + 1) for k, v in at.each(100, None).items()}
    if isinstance(at.value, list):
        inside = at.list(100) if at.value else []
        return [_leaves(v, names, depth + 1) for v in inside]
    if isinstance(at.value, str) and at.value:
        return names.text(at, 8000, secrets=True)
    return at.value


def address(at: At, names: Names, addresses: Mapping[str, str]) -> str:
    """A URL whose host is written out or typed into an address field (``addresses``: the fields and
    the type of each)."""
    text = names.text(at, 1000, secrets=True)
    whole = re.match(r"\{([a-z0-9_]+)\}(?=$|[/?])", text)
    if whole is not None:
        if addresses.get(whole.group(1)) != "url":
            at.fail(f"{{{whole.group(1)}}} is not a field of type url")
        return text
    split = re.fullmatch(r"(https?)://([^/?#]+)(?:[/?].*)?", text, re.DOTALL)
    if split is None or " " in text or "\n" in text:
        at.fail("an address, as in https://api.example.com/v1/{thing}")
    host = split.group(2)
    for name, through in template.names(host):
        if addresses.get(name) not in ("host", "one") or through:
            at.fail(f"where a request goes is written out or typed in a host field, not {{{name}}}")
    if not re.fullmatch(r"[A-Za-z0-9.:\[\]-]+", re.sub(r"\{[^{}]*\}", "x", host)):
        at.fail("that host is not one")
    return text


def pair(at: At, names: Names) -> tuple[str, str]:
    found = at.keys({"user", "password"}, {"user", "password"})
    return (
        names.text(found["user"], 300, secrets=True),
        names.text(found["password"], 300, secrets=True),
    )


def headers(at: At, names: Names) -> dict[str, str]:
    out = {}
    for name, value in at.each(20, None).items():
        if not _HEADER.fullmatch(name) or name.lower().rstrip("?") in _NOT_YOURS:
            value.fail("not a header a plugin sets")
        out[name] = names.text(value, 1000, secrets=True)
    return out


def request(at: At, names: Names, addresses: Mapping[str, str], images: Iterable[str]) -> Request:
    bodies = {"json", "form", "files", "text"}
    found = at.keys({"method", "url", "headers", "basic", "sign"} | bodies, {"url"})
    given = bodies & set(found)
    if given - {"form", "files"} and len(given) > 1:
        at.fail("one body: json, form (with files) or text")
    files = {}
    for name, value in found["files"].each(5, None).items() if "files" in found else ():
        if value.value not in set(images):
            value.fail("the name of an image field")
        files[name] = str(value.value)

    def optional(key: str, make: Callable[[At], T]) -> T | None:
        return make(found[key]) if key in found else None

    form = optional(
        "form",
        lambda a: {k: names.text(v, 8000, secrets=True) for k, v in a.each(50, None).items()},
    )
    method = found["method"].one_of(_METHODS) if "method" in found else "POST" if given else "GET"
    if given and method == "GET":
        found["method"].fail("a GET carries no body")
    return Request(
        method=method,
        url=address(found["url"], names, addresses),
        headers=optional("headers", lambda a: headers(a, names)) or {},
        json=optional("json", lambda a: _leaves(a, names)),
        form=form,
        files=files,
        text=optional("text", lambda a: names.text(a, 8000, secrets=True)),
        basic=optional("basic", lambda a: pair(a, names)),
        sign=optional("sign", lambda a: names.text(a, 100, secrets=True)) or "",
    )


def reading(found: Mapping[str, At], fields: Iterable[str], usual: Reading) -> Reading:
    """The keys that say how an answer is read, beside whatever else stands there; one that is not
    there is as the document's ``answers`` has it (``usual``)."""

    def phrases(key: str) -> tuple[str, ...]:
        if key not in found:
            return getattr(usual, key)  # type: ignore[no-any-return]
        return tuple(one.text(200).lower() for one in found[key].list(20))

    ok = {} if "ok" in found else dict(usual.ok)
    moved = {} if "moved" in found else dict(usual.moved)
    for path, value in found["ok"].each(5, _PATH).items() if "ok" in found else ():
        if not isinstance(value.value, str | int | float | bool):
            value.fail("a word, a number, true or false")
        ok[path] = value.value
    for name, value in found["moved"].each(5).items() if "moved" in found else ():
        if name not in set(fields):
            value.fail(f"no field is called {name!r}")
        moved[name] = value.path_in_answer()
    return Reading(
        ok=ok,
        error=found["error"].path_in_answer() if "error" in found else usual.error,
        ignore=phrases("ignore"),
        retry=phrases("retry"),
        wait=found["wait"].path_in_answer() if "wait" in found else usual.wait,
        moved=moved,
    )


def _inputs(at: At, taken: Names) -> dict[str, Input]:
    out = {}
    for name, value in at.each(12).items():
        if name in taken.known:
            value.fail("a field already has that name")
        if isinstance(value.value, str):
            out[name] = Input(value.text(300))
            continue
        found = value.keys({"about", "required", "default"})
        default = found["default"].text(500) if "default" in found else ""
        out[name] = Input(
            about=found["about"].text(300) if "about" in found else "",
            required=found["required"].flag() if "required" in found else not default,
            default=default,
        )
    return out


def action(
    name: str,
    at: At,
    names: Names,
    addresses: Mapping[str, str],
    images: Iterable[str],
    usual: Reading,
    *,
    mcp: bool,
) -> Action:
    own = {"label", "about", "inputs", "request", "tool", "arguments", "save", "answer"}
    found = at.keys(own | {"changes", "offer"} | READING)
    if ("request" in found) == ("tool" in found):
        at.fail("either a request or a tool of its MCP server")
    if "tool" in found and not mcp:
        found["tool"].fail("the document names no MCP server (mcp:)")
    inputs = _inputs(found["inputs"], names) if "inputs" in found else {}
    within = names | inputs
    saved = found["save"].each(10) if "save" in found else {}
    made = None
    if "request" in found:
        made = request(found["request"], within, addresses, images)
    return Action(
        name=name,
        label=found["label"].text(60) if "label" in found else name.replace("_", " ").capitalize(),
        about=found["about"].text(300) if "about" in found else "",
        inputs=inputs,
        request=made,
        tool=found["tool"].text(128, _TOOL) if "tool" in found else "",
        arguments=_leaves(found["arguments"], within) if "arguments" in found else None,
        reading=reading(found, addresses, usual),
        save={key: value.path_in_answer() for key, value in saved.items()},
        answer=found["answer"].path_in_answer() if "answer" in found else (),
        changes=found["changes"].flag() if "changes" in found else True,
        offer=found["offer"].flag() if "offer" in found else False,
    )


def rule(at: At, names: Names, actions: Mapping[str, Action], *, mcp: bool) -> Rule:
    found = at.keys({"do", "with", "if"}, {"do"})
    name = found["do"].text(128, _TOOL, "the name of an action")
    act = actions.get(name)
    if act is None and not mcp:
        found["do"].fail(f"no action is called {name!r}")
    given = found["with"].each(12, None) if "with" in found else {}
    give = {key: names.text(value, 8000) for key, value in given.items()}
    if act is not None:
        for key, value in given.items():
            if key not in act.inputs:
                value.fail(f"{name} takes no {key!r}")
        for key, spec in act.inputs.items():
            if spec.required and key not in give:
                at.fail(f"{name} needs {key!r}")
    return Rule(name, give, condition(found["if"], names) if "if" in found else {})
