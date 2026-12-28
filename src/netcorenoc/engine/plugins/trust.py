"""What somebody is asked to trust, and the name of exactly that (ADR #581).

"Do you trust this plugin?" is a question only when it says what the answer allows. So the screen
shows what :func:`facts` reads out of the document, never what the document says of itself: the
hosts it sends to, what it learns about a case, whether it writes in one, what it can do there.

A yes is for :func:`digest`: the document's data and the hosts it reaches with today's settings.
Change either and the plugin stops until somebody who may say yes says it again. The digest is
worked out again each time the plugin is used, so no path that forgot to check can run one that is
not trusted. Pure.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import urlsplit

from netcorenoc.engine.plugins import call, template
from netcorenoc.engine.plugins.model import CASE_EVENTS, EVENTS, Manifest

__all__ = ["digest", "facts", "hosts", "offers", "state", "trusted"]

#: What a value tells whoever receives it, as the question says it. A name that carries nothing of
#: the case by itself — its key, a message's number on the other side — is not in it.
#: What reading an inventory brings into the console, for the person who trusts it.
_STOCKS = {
    "devices": "The names of its devices, for elements that have none",
    "links": "The cables between them",
    "circuits": "Its circuits, into this customer's book",
}
_LEARNT = {
    "case.id": "its number",
    "case.title": "its title",
    "case.priority": "its priority",
    "case.status": "its status",
    "case.owner": "who has it",
    "case.customer": "the customer's name",
    "case.url": "this console's address",
    "case.opened": "when it opened",
    "case.description": "its description",
    "case.summary": "its summary",
    "case.analysis": "its analysis",
    "case.next_step": "what happens next",
    "case.solution": "how it was solved",
    "message.text": "what is written in it",
    "message.author": "the role of who wrote",
    "message.name": "the name of who wrote",
    "cases.list": "the titles of its other open cases",
}


def hosts(manifest: Manifest, values: template.Values) -> list[str]:
    """Where it sends with these settings; an address nobody has typed yet is left out."""
    urls = [r.url for r in manifest.requests()]
    if manifest.mcp is not None:
        urls.append(manifest.mcp.url)
    found = set()
    for url in urls:
        try:
            host = urlsplit(call.address(url, values)).netloc
        except ValueError:
            continue
        if host and not host.startswith(".") and "{" not in host:
            found.add(host.lower())
    return sorted(found)


def digest(manifest: Manifest, reached: Iterable[str]) -> str:
    return hashlib.sha256("\n".join([manifest.digest, *sorted(reached)]).encode()).hexdigest()


def trusted(row: Mapping[str, Any], manifest: Manifest, reached: Iterable[str]) -> bool:
    """Whether what stands in ``row`` now is what somebody said yes to."""
    return row["trusted_digest"] is not None and row["trusted_digest"] == digest(manifest, reached)


def state(row: Mapping[str, Any]) -> str:
    """How it is, in one word: ``new``, ``changed`` since it was trusted, ``off``, ``failing`` or
    ``on``. From the row alone, for a list."""
    if row["trusted_digest"] is None:
        return "new"
    if row["trusted_digest"] != row["digest"]:
        return "changed"
    if not row["enabled"]:
        return "off"
    return "failing" if row["error"] else "on"


def _texts(shape: Any) -> Iterable[str]:
    if isinstance(shape, str):
        yield shape
    elif isinstance(shape, Mapping):
        for inside in shape.values():
            yield from _texts(inside)
    elif isinstance(shape, list | tuple):
        for inside in shape:
            yield from _texts(inside)


def _named(manifest: Manifest) -> set[str]:
    """Every value the document puts in something it sends."""
    found: set[str] = set()
    sent: list[Any] = [w.to for w in manifest.words.values()]
    found |= {w.of for w in manifest.words.values()}
    for text in manifest.texts.values():
        sent += [text.text, text.other]
    for request in manifest.requests():
        sent += [request.url, request.query, request.headers]
        sent += [request.json, request.form, request.text]
    sent += [a.arguments for a in manifest.actions.values()]
    sent += [rule.give for rules in manifest.on.values() for rule in rules]
    if manifest.ticket is not None and manifest.ticket.link is not None:
        sent.append(manifest.ticket.link.give)
    for said in _texts(sent):
        found |= {name for name, _ in template.names(said)}
    return found


def facts(manifest: Manifest) -> dict[str, Any]:
    """What the document does, read from the document."""
    named = _named(manifest) if manifest.on or manifest.actions else set()
    told = [EVENTS[e] for e in CASE_EVENTS if manifest.rules(e)]
    learns = [words for value, words in _LEARNT.items() if value in named]
    if any(spec.file for act in manifest.actions.values() for spec in act.inputs.values()):
        learns.append("the files of a case it is given")
    return {
        "told": ["Anything happens on a case"] if len(told) == len(CASE_EVENTS) else told,
        "learns": learns,
        "writes": manifest.hear is not None,
        "follows": manifest.ticket is not None,
        "stocks": []
        if manifest.inventory is None
        else [words for name, words in _STOCKS.items() if name in manifest.inventory.lists],
        "mcp": manifest.mcp is not None,
    }


def offers(manifest: Manifest, tools: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What routines and agents could be let use: the actions the document offers (``offer``), then
    its server's tools, each with the inputs it takes. An action without ``offer`` is the
    document's own, a step of what it does by itself."""
    out = []
    for name, act in manifest.actions.items():
        if not act.offer:
            continue
        out.append(
            {
                "name": name,
                "label": act.label,
                "about": act.about,
                "changes": act.changes,
                "proposed": True,
                "inputs": {
                    key: {
                        "about": spec.about,
                        "required": spec.required,
                        **({"type": "file"} if spec.file else {}),
                        **({"ends": list(spec.ends)} if spec.ends else {}),
                    }
                    for key, spec in act.inputs.items()
                },
            }
        )
    for name, tool in tools.items():
        if name in manifest.actions:
            continue
        schema = tool.get("schema") or {}
        needed = set(schema.get("required") or ())
        props = schema.get("properties") or {}
        out.append(
            {
                "name": name,
                "label": tool["label"],
                "about": tool["about"],
                "changes": not tool["reads"],
                "proposed": False,
                "inputs": {
                    str(key): {
                        "about": str((spec or {}).get("description") or "")[:300]
                        if isinstance(spec, Mapping)
                        else "",
                        "required": key in needed,
                    }
                    for key, spec in list(props.items())[:30]
                },
            }
        )
    return out
