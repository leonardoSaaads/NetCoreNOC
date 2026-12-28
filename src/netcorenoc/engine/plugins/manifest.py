"""A plugin's document, checked whole (ADR #579).

:func:`parse` answers a :class:`~netcorenoc.engine.plugins.model.Manifest` or raises
:class:`~netcorenoc.engine.plugins.yamldoc.DocumentError` with the first thing wrong, its path and
its line. Nothing is stored or run that did not come through here, and what comes through is only
data: the texts are filled by `template.py`, the requests made by `call.py`.

The document says its keys in this order, all but the first four optional::

    plugin: 1            the format
    id, name, for        what it is, and on which tabs of a customer's page it is offered
    version, about
    fields               the screen
    words, texts         ways of saying a value, and texts used more than once
    cases                which cases it is told about
    signin               how a token is asked for with the plugin's own credentials
    requests             the headers and the login of every request that does not say its own
    answers              how an answer is read, for every request that does not say it itself
    actions              what it can do
    on                   what it does when something happens
    hear                 how what people write there is read back
    ticket               how a case's ticket there is named, found and read again
    inventory            the customer's own record of its devices, cables and circuits
    find                 how the screen lists what a field accepts
    test                 what "Try it" does
    mcp                  the MCP server whose tools it brings
    pace                 seconds between two requests

Pure; the last documents read are remembered, since the outbox asks for the same few all day.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import replace
from functools import lru_cache

from netcorenoc.engine.plugins import actiondoc, inventorydoc, parts, template, ticketdoc
from netcorenoc.engine.plugins.actiondoc import READING, Usual
from netcorenoc.engine.plugins.model import (
    ANY_CASE,
    EVENTS,
    FIELD_TYPES,
    FORMAT,
    PLACES,
    SECRET_TYPES,
    VALUES,
    Chooser,
    Field,
    Hear,
    Manifest,
    Mcp,
    Text,
    Word,
)
from netcorenoc.engine.plugins.parts import At, Names
from netcorenoc.engine.plugins.yamldoc import read

__all__ = ["parse"]

_ID = re.compile(r"[a-z][a-z0-9-]{1,39}")
_CHOICE = re.compile(r"[A-Za-z0-9_.-]{1,40}")
_WEB = re.compile(r"https://[^\s\"'<>]{1,1000}")
_TOP = {
    "plugin", "id", "name", "for", "version", "about", "fields", "words", "texts", "cases",
    "signin", "requests", "answers", "actions", "on", "hear", "ticket", "inventory", "find",
    "test", "mcp", "pace",
}  # fmt: skip
#: Seconds between two requests, unless the document says otherwise.
PACE_S = 1.0


def _field(name: str, at: At, others: Names) -> Field:
    found = at.keys(
        {
            "label", "type", "secret", "required", "default", "placeholder", "help", "link",
            "choices", "generated", "if",
        },
        {"label"},
    )  # fmt: skip
    kind = found["type"].one_of(FIELD_TYPES) if "type" in found else "text"
    secret = found["secret"].flag() if "secret" in found else False
    if secret and kind not in SECRET_TYPES:
        found["secret"].fail(f"a {kind} field holds no secret")
    choices = {}
    if (kind in ("one", "many")) != ("choices" in found):
        at.fail("choices go with type one or many, and with nothing else")
    for value, words in found["choices"].each(40, _CHOICE).items() if "choices" in found else ():
        choices[value] = words.text(80)
    default = found["default"].value if "default" in found else None
    if default is not None:
        _default(found["default"], kind, secret, choices)
    link = None
    if "link" in found:
        parts_of = found["link"].keys({"text", "url"}, {"text", "url"})
        link = (
            parts_of["text"].text(60),
            parts_of["url"].text(1000, _WEB, "an https address"),
        )
    required = found["required"].flag() if "required" in found else kind not in ("switch", "many")
    return Field(
        name=name,
        label=found["label"].text(60),
        type=kind,
        secret=secret,
        required=required and kind != "switch",
        default=default,
        placeholder=found["placeholder"].text(120) if "placeholder" in found else "",
        help=found["help"].text(300) if "help" in found else "",
        link=link,
        choices=choices,
        generated=found["generated"].flag() if "generated" in found else False,
        shown_if=parts.condition(found["if"], others) if "if" in found else {},
    )


def _default(at: At, kind: str, secret: bool, choices: Mapping[str, str]) -> None:
    if secret or kind == "image":
        at.fail("a secret or a picture has no default")
    if kind == "switch":
        at.flag()
    elif kind == "many":
        for one in at.list(40) if at.value else []:
            one.one_of(choices)
    elif kind == "one":
        at.one_of(choices)
    elif kind == "number":
        if isinstance(at.value, bool) or not isinstance(at.value, int | float):
            at.fail("a number")
    else:
        at.text(2000)


def _fields(at: At | None) -> dict[str, Field]:
    out: dict[str, Field] = {}
    for name, value in at.each(24).items() if at is not None else ():
        plain = {n for n, f in out.items() if f.type != "image"}
        secrets = {n for n, f in out.items() if f.secret}
        out[name] = _field(name, value, Names(plain, secrets, ()))
    return out


def _words(at: At | None, names: Names) -> dict[str, Word]:
    out = {}
    for name, value in at.each(20).items() if at is not None else ():
        found = value.keys({"of", "is", "else"}, {"of", "is"})
        of = found["of"].text(60)
        if not names.has(of) or of in names.secrets:
            found["of"].fail(f"nothing is called {of!r}")
        said = {k: names.text(v, 200) for k, v in found["is"].each(40, None).items()}
        out[name] = Word(of, said, names.text(found["else"], 200) if "else" in found else "")
    return out


def _texts(at: At | None, names: Names) -> dict[str, Text]:
    """Each may use those above it: read once from top to bottom, no text can name itself."""
    out: dict[str, Text] = {}
    for name, value in at.each(20).items() if at is not None else ():
        above = names | {f"texts.{n}" for n in out}
        if isinstance(value.value, str):
            out[name] = Text(above.text(value, 8000))
            continue
        found = value.keys({"if", "text", "else"}, {"if", "text"})
        out[name] = Text(
            above.text(found["text"], 8000),
            parts.condition(found["if"], above),
            above.text(found["else"], 8000) if "else" in found else "",
        )
    return out


def _hear(at: At, names: Names, saved: set[str], usual: Usual) -> Hear:
    found = at.keys(
        {
            "every", "request", "items", "id", "text", "author", "at", "skip", "cursor", "plus",
            "room", "reply_to", "if",
        }
        | READING,
        {"request", "items", "id", "text"},
    )  # fmt: skip
    within = names | {"cursor"}

    def path(key: str) -> tuple[str, ...]:
        return found[key].path_in_answer() if key in found else ()

    room = reply = None
    if "room" in found:
        said = found["room"].keys({"from", "is"}, {"from", "is"})
        room = (said["from"].path_in_answer(), names.text(said["is"], 200))
    if "reply_to" in found:
        said = found["reply_to"].keys({"from", "saved"}, {"from", "saved"})
        reply = (said["from"].path_in_answer(), str(said["saved"].one_of(sorted(saved) or [""])))
    plus = found["plus"].value if "plus" in found else 0
    if plus not in (0, 1) or isinstance(plus, bool):
        found["plus"].fail("0 or 1")
    return Hear(
        request=actiondoc.request(found["request"], within, usual),
        items=path("items"),
        id=path("id"),
        text=path("text"),
        author=path("author"),
        at=path("at"),
        skip=path("skip"),
        cursor=path("cursor"),
        plus=plus,
        room=room,
        reply_to=reply,
        every=found["every"].seconds(2, 3600) if "every" in found else 5.0,
        only_if=parts.condition(found["if"], names) if "if" in found else {},
        reading=actiondoc.reading(found, usual),
    )


def _find(
    at: At | None,
    fields: Mapping[str, Field],
    names: Names,
    usual: Usual,
) -> dict[str, Chooser]:
    out = {}
    for name, value in at.each(5).items() if at is not None else ():
        if name not in fields or fields[name].secret or fields[name].type not in ("text", "host"):
            value.fail("the name of a text field that is no secret")
        found = value.keys(
            {"request", "items", "value", "label", "empty"} | READING, {"request", "items", "value"}
        )
        picked = found["value"].path_in_answer()
        out[name] = Chooser(
            request=actiondoc.request(found["request"], names, usual),
            items=found["items"].path_in_answer(),
            value=picked,
            label=found["label"].path_in_answer() if "label" in found else picked,
            empty=found["empty"].text(200) if "empty" in found else "",
            reading=actiondoc.reading(found, usual),
        )
    return out


def _mcp(at: At, names: Names, types: Mapping[str, str]) -> Mcp:
    found = at.keys({"url", "headers", "basic"}, {"url"})
    return Mcp(
        actiondoc.address(found["url"], names, types),
        actiondoc.headers(found["headers"], names) if "headers" in found else {},
        actiondoc.pair(found["basic"], names) if "basic" in found else None,
    )


def _requests(at: At, names: Names, usual: Usual) -> Usual:
    found = at.keys({"headers", "basic"})
    return replace(
        usual,
        headers=actiondoc.headers(found["headers"], names) if "headers" in found else {},
        basic=actiondoc.pair(found["basic"], names) if "basic" in found else None,
    )


@lru_cache(maxsize=256)
def parse(document: str) -> Manifest:
    data, lines = read(document)
    top = At(data, "", lines).keys(_TOP, ("plugin", "id", "name", "for"))
    if top["plugin"].value != FORMAT:
        top["plugin"].fail(f"this version reads format {FORMAT}")
    fields = _fields(top.get("fields"))
    types = {n: f.type for n, f in fields.items() if f.type != "image"}
    images = {n for n, f in fields.items() if f.type == "image"}
    secrets = {n for n, f in fields.items() if f.secret}
    names = Names(set(types) | images | set(VALUES), secrets, {"kept"}, images)
    words = _words(top.get("words"), names)
    names |= {f"words.{n}" for n in words}
    texts = _texts(top.get("texts"), names)
    names |= {f"texts.{n}" for n in texts}
    usual, signin = Usual(types), None
    if "answers" in top:
        usual = replace(usual, reading=actiondoc.reading(top["answers"].keys(READING), usual))
    if "signin" in top:
        signin = ticketdoc.signin(top["signin"], names, usual)
        names = names.secretly(ticketdoc.TOKEN)
    if "requests" in top:
        usual = _requests(top["requests"], names, usual)
    actions = {
        name: actiondoc.action(name, at, names, usual, images, mcp="mcp" in top)
        for name, at in (top["actions"].each(24).items() if "actions" in top else ())
    }
    on = {
        event: tuple(actiondoc.rule(one, names, actions, mcp="mcp" in top) for one in at.list(8))
        for event, at in (top["on"].keys({*EVENTS, ANY_CASE}).items() if "on" in top else ())
    }
    saved = {name for a in actions.values() for name in a.save}
    digest = hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()
    return Manifest(
        id=top["id"].text(40, _ID, "lower-case letters, digits and -"),
        name=top["name"].text(60),
        version=top["version"].text(20) if "version" in top else "1",
        about=top["about"].text(300) if "about" in top else "",
        places=tuple(at.one_of(PLACES) for at in top["for"].list(len(PLACES))),
        fields=fields,
        words=words,
        texts=texts,
        cases=parts.condition(top["cases"], names) if "cases" in top else {},
        actions=actions,
        on=on,
        mcp=_mcp(top["mcp"], names, types) if "mcp" in top else None,
        hear=_hear(top["hear"], names, saved, usual) if "hear" in top else None,
        ticket=ticketdoc.ticket(top["ticket"], names, usual, actions) if "ticket" in top else None,
        inventory=inventorydoc.inventory(top["inventory"], names, usual)
        if "inventory" in top
        else None,
        signin=signin,
        find=_find(top.get("find"), fields, names, usual),
        test=actiondoc.rule(top["test"], names, actions, mcp=False) if "test" in top else None,
        pace=top["pace"].seconds(0.1, 60) if "pace" in top else PACE_S,
        digest=digest,
    )


assert all(template.FULL_NAME.fullmatch(name) for name in VALUES), "every value can be named"
