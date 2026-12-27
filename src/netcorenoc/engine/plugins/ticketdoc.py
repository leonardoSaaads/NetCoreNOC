"""The two parts of a document that make a ticket desk of it, checked (ADRs #584, #585).

``ticket`` says which saved value names a case's ticket on the other side, and how the linked ones
are read again: all in one request (``items``, and ``{tickets}`` in the request) or one at a time
(``{ticket}``). ``signin`` says how the plugin asks for a token with its own credentials: the token
is ``{signin.token}``, a secret as any other. Pure.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from netcorenoc.engine.plugins import actiondoc, parts, template
from netcorenoc.engine.plugins.actiondoc import READING, Usual
from netcorenoc.engine.plugins.model import Action, Notes, Request, SignIn, Ticket
from netcorenoc.engine.plugins.parts import At, Names

__all__ = ["TOKEN", "signin", "ticket"]

#: The value ``signin`` gives.
TOKEN = "signin.token"  # nosec B105 - its name


def _expected(at: At, names: Names) -> dict[str, Any]:
    """Paths into an answer, each with what must stand there."""
    out = {}
    for path, wanted in at.each(6, None).items():
        if not parts.PATH.fullmatch(path) or "{" in path:
            wanted.fail("a path, as in fields.status.name")
        out[path] = parts.wanted(wanted, names)
    return out


def signin(at: At, names: Names, usual: Usual) -> SignIn:
    found = at.keys({"request", "token", "lasts", "if"} | READING, {"request", "token"})
    return SignIn(
        request=actiondoc.request(found["request"], names, usual),
        token=found["token"].path_in_answer(),
        lasts=found["lasts"].path_in_answer() if "lasts" in found else (),
        only_if=parts.condition(found["if"], names) if "if" in found else {},
        reading=actiondoc.reading(found, usual),
    )


def _asked(request: Request) -> set[str]:
    """What a request names in its address and its body."""
    texts = [request.url, *request.query.values(), request.text or ""]
    texts += (request.form or {}).values()
    shapes: list[Any] = [request.json]
    while shapes:
        shape = shapes.pop()
        if isinstance(shape, str):
            texts.append(shape)
        elif isinstance(shape, Mapping):
            shapes += shape.values()
        elif isinstance(shape, list):
            shapes += shape
    return {name for text in texts for name, _filters in template.names(text)}


def _notes(at: At, names: Names, usual: Usual) -> Notes:
    found = at.keys(
        {"request", "items", "id", "text", "author", "at", "mine", "only"} | READING,
        {"items", "text", "mine"},
    )

    def path(key: str) -> tuple[str, ...]:
        return found[key].path_in_answer() if key in found else ()

    request = None
    if "request" in found:
        request = actiondoc.request(found["request"], names | {"ticket"}, usual)
    return Notes(
        items=path("items"),
        text=path("text"),
        mine=names.text(found["mine"], 200),
        request=request,
        id=path("id"),
        author=path("author"),
        at=path("at"),
        only=_expected(found["only"], names | {"ticket"}) if "only" in found else {},
        reading=actiondoc.reading(found, usual),
    )


def ticket(at: At, names: Names, usual: Usual, actions: Mapping[str, Action]) -> Ticket:
    found = at.keys(
        {"is", "name", "url", "request", "items", "id", "status", "over", "changed", "notes"}
        | {"link", "every"}
        | READING,
        {"is", "request", "id", "status", "over"},
    )
    saves = sorted({name for action in actions.values() for name in action.save})
    saved = found["is"].one_of(saves or [""])
    many = "items" in found
    named = "tickets" if many else "ticket"
    request = actiondoc.request(found["request"], names | {named}, usual)
    if named not in _asked(request):
        found["request"].fail(
            "with items it asks for {tickets}, all the linked ones; without, for {ticket}"
        )
    notes = _notes(found["notes"], names, usual) if "notes" in found else None
    if notes is not None and notes.request is not None and "changed" not in found:
        at.fail("changed is missing: its notes are asked for only when that differs")
    link = None
    if "link" in found:
        link = actiondoc.rule(found["link"], names | {"ticket"}, actions, mcp=False)
        if saved not in actions[link.do].save:
            found["link"].fail(f"{link.do} saves no {saved}")
    return Ticket(
        saved=saved,
        name=names.text(found["name"], 200) if "name" in found else f"{{kept.{saved}}}",
        request=request,
        id=found["id"].path_in_answer(),
        status=found["status"].path_in_answer(),
        over=_expected(found["over"], names),
        url=actiondoc.address(found["url"], names, usual.addresses) if "url" in found else "",
        items=found["items"].path_in_answer() if many else (),
        changed=found["changed"].path_in_answer() if "changed" in found else (),
        notes=notes,
        link=link,
        every=found["every"].seconds(10, 3600) if "every" in found else 30.0,
        reading=actiondoc.reading(found, usual),
    )
