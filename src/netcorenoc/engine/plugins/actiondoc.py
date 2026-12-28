"""What a document asks the other side for, checked: its requests, how their answers are read, and
the actions made of them (ADR #579).

**Where a request goes can only be written, or typed into an address field.** The host of a URL is
never filled from a case, a message or an input: nothing that arrives from outside can choose where
a customer's token is sent. Pure.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar

from netcorenoc.engine.plugins import template
from netcorenoc.engine.plugins.model import Action, Input, Reading, Request, Rule
from netcorenoc.engine.plugins.parts import PATH, At, Names, condition

__all__ = [
    "READING",
    "Usual",
    "action",
    "address",
    "headers",
    "pair",
    "reading",
    "request",
    "rule",
]

T = TypeVar("T")
_TOOL = re.compile(r"[A-Za-z0-9_.-]{1,128}")
_HEADER = re.compile(r"[A-Za-z0-9-]{1,64}\??")
#: How a file's name ends, without the dot.
_END = re.compile(r"[a-z0-9]{1,12}")
_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
#: The request's own business: a document that sets these would argue with the client.
_NOT_YOURS = frozenset({"host", "content-length", "transfer-encoding", "connection"})
READING = {"ok", "error", "ignore", "retry", "wait", "moved"}


@dataclass(frozen=True)
class Usual:
    """What holds for every request of a document that does not say it itself: how it signs in and
    how its answer is read (``requests`` and ``answers``). ``addresses`` are the document's fields,
    each with its type: only some may say where a request goes."""

    addresses: Mapping[str, str]
    reading: Reading = field(default_factory=Reading)
    headers: Mapping[str, str] = field(default_factory=dict)
    basic: tuple[str, str] | None = None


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


def request(
    at: At, names: Names, usual: Usual, images: Iterable[str] = (), sent: Iterable[str] = ()
) -> Request:
    """One request. ``images`` are the picture fields, ``sent`` the inputs that are a file of the
    case: only these are bytes a form's part, or the whole body, can be."""
    bodies = {"json", "form", "files", "text", "file"}
    found = at.keys({"method", "url", "query", "headers", "basic", "sign"} | bodies, {"url"})
    given = bodies & set(found)
    if given - {"form", "files"} and len(given) > 1:
        at.fail("one body: json, form (with files), text or file")
    images, sent = set(images), set(sent)
    files = {}
    for name, value in found["files"].each(5, None).items() if "files" in found else ():
        if value.value not in images | sent:
            value.fail("the name of an image field, or of an input of type file")
        files[name] = str(value.value)

    if "file" in found and found["file"].value not in sent:
        found["file"].fail("the name of an input of type file")

    def optional(key: str, make: Callable[[At], T]) -> T | None:
        return make(found[key]) if key in found else None

    def texts(at: At) -> dict[str, str]:
        return {k: names.text(v, 8000, secrets=True) for k, v in at.each(50, None).items()}

    method = found["method"].one_of(_METHODS) if "method" in found else "POST" if given else "GET"
    if given and method == "GET":
        found["method"].fail("a GET carries no body")
    return Request(
        method=method,
        url=address(found["url"], names, usual.addresses),
        query=optional("query", texts) or {},
        headers={**usual.headers, **(optional("headers", lambda a: headers(a, names)) or {})},
        json=optional("json", lambda a: _leaves(a, names)),
        form=optional("form", texts),
        files=files,
        file=str(found["file"].value) if "file" in found else "",
        text=optional("text", lambda a: names.text(a, 8000, secrets=True)),
        basic=optional("basic", lambda a: pair(a, names)) or usual.basic,
        sign=optional("sign", lambda a: names.text(a, 100, secrets=True)) or "",
    )


def reading(found: Mapping[str, At], every: Usual) -> Reading:
    """The keys that say how an answer is read, beside whatever else stands there; one that is not
    there is as the document's ``answers`` has it."""
    usual = every.reading

    def phrases(key: str) -> tuple[str, ...]:
        if key not in found:
            return getattr(usual, key)  # type: ignore[no-any-return]
        return tuple(one.text(200).lower() for one in found[key].list(20))

    ok = {} if "ok" in found else dict(usual.ok)
    moved = {} if "moved" in found else dict(usual.moved)
    for path, value in found["ok"].each(5, PATH).items() if "ok" in found else ():
        if not isinstance(value.value, str | int | float | bool):
            value.fail("a word, a number, true or false")
        ok[path] = value.value
    for name, value in found["moved"].each(5).items() if "moved" in found else ():
        if name not in every.addresses:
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
        found = value.keys({"about", "required", "default", "type", "ends"})
        file = "type" in found and found["type"].one_of(("text", "file")) == "file"
        if file and "default" in found:
            found["default"].fail("a file has no default")
        if "ends" in found and not file:
            found["ends"].fail("only a file's name ends in one of these: say type: file")
        default = found["default"].text(500) if "default" in found else ""
        out[name] = Input(
            about=found["about"].text(300) if "about" in found else "",
            required=found["required"].flag() if "required" in found else not default,
            default=default,
            file=file,
            ends=tuple(at.text(12, _END, "as in pcapng") for at in found["ends"].list(12))
            if "ends" in found
            else (),
        )
    return out


def names_file(at: At, names: Names) -> str:
    """The name a file is kept by, which may hold values: `{node}.conf`."""
    return names.text(at, 120) or at.fail("the name of the file, as in {node}.conf")


def action(
    name: str,
    at: At,
    names: Names,
    usual: Usual,
    images: Iterable[str],
    *,
    mcp: bool,
) -> Action:
    own = {"label", "about", "inputs", "request", "tool", "arguments", "save", "answer", "brings"}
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
        sent = [key for key, spec in inputs.items() if spec.file]
        made = request(found["request"], within, usual, images, sent)
    if "brings" in found and ("tool" in found or "answer" in found or "save" in found):
        found["brings"].fail(
            "a request's whole answer is the file: no tool, answer or save with it"
        )
    return Action(
        name=name,
        label=found["label"].text(60) if "label" in found else name.replace("_", " ").capitalize(),
        about=found["about"].text(300) if "about" in found else "",
        inputs=inputs,
        request=made,
        tool=found["tool"].text(128, _TOOL) if "tool" in found else "",
        arguments=_leaves(found["arguments"], within) if "arguments" in found else None,
        reading=reading(found, usual),
        save={key: value.path_in_answer(within) for key, value in saved.items()},
        answer=found["answer"].path_in_answer(within) if "answer" in found else (),
        brings=names_file(found["brings"], within) if "brings" in found else "",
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
            if spec.file and (spec.required or key in give):
                at.fail(f"{name} takes a file, which only a routine, an agent or a person gives")
            if spec.required and key not in give:
                at.fail(f"{name} needs {key!r}")
    return Rule(name, give, condition(found["if"], names) if "if" in found else {})
