"""A plugin ready to work: its document read, its secrets opened, its trust checked (ADR #581).

Everything a plugin does goes through :func:`opened`, whoever asks — the outbox, a routine, an
agent, a person pressing "Try it" — so there is one place where a plugin that is not what somebody
trusted is refused. Its methods block on the network: call them in a thread, never under
``store.lock``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.plugins import call, mcpcall, settings, signin, template, trust
from netcorenoc.engine.plugins.call import CallError, Taken
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import Manifest, Reading, Request, Rule, Ticket
from netcorenoc.engine.plugins.ticketdoc import TOKEN

__all__ = ["Live", "NotTrustedError", "Said", "There", "compiled", "opened", "secrets_of"]

#: The most of an answer that is kept or handed on.
MAX_ANSWER = 20_000


class NotTrustedError(Exception):
    """It is not what somebody said yes to, or nobody has."""


@dataclass(frozen=True)
class Said:
    """One message read back from the other side."""

    id: str
    text: str
    author: str
    at: float | None
    answers: str  # the saved value of the message it answers, if any
    cursor: str


@dataclass(frozen=True)
class There:
    """A ticket as it is on the other side now."""

    ticket: str
    status: str
    over: bool
    mark: str  # differs when something on it changed
    item: Any


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def _moment(value: Any) -> float | None:
    """An instant as the other side writes it: seconds since 1970, or an ISO date, in UTC when it
    names no zone."""
    seconds = _float(value)
    if seconds is not None or not isinstance(value, str):
        return seconds
    try:
        at = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).timestamp()


def compiled(manifest: Manifest, values: Mapping[str, Any]) -> dict[str, Any]:
    """``values`` with the document's own words and texts, each made from those before it."""
    out = dict(values)
    for name, word in manifest.words.items():
        said = word.to.get(template.written(out.get(word.of)), word.other)
        out[f"words.{name}"] = template.fill(said, out)
    for name, text in manifest.texts.items():
        chosen = text.text if template.holds(text.only_if, out) else text.other
        out[f"texts.{name}"] = template.fill(chosen, out)
    return out


@dataclass(frozen=True)
class Live:
    ref: str
    name: str
    manifest: Manifest
    config: Mapping[str, Any]
    secrets: Mapping[str, str]
    tools: Mapping[str, Mapping[str, Any]]
    inside: bool

    def _values(self, more: Mapping[str, Any]) -> dict[str, Any]:
        base = {"plugin.name": self.name, **self.config, **self.secrets}
        return compiled(self.manifest, {**base, **more})

    def _token(self, values: Mapping[str, Any], refused: str = "") -> str:
        """The token its document signs in for, or none; ``refused`` is one that no longer works."""
        way = self.manifest.signin
        if way is None or not template.holds(way.only_if, values):
            return ""
        secrets = self.secrets.values()
        return signin.token(way, self.ref, values, secrets, inside=self.inside, refused=refused)

    def _send(
        self,
        request: Request,
        reading: Reading,
        values: Mapping[str, Any],
        message: str = "",
        brings: str = "",
        asked: str = "",
    ) -> Taken:
        """One request, signed in when its document says how. A token refused is asked for once
        more, and what was refused with it is sent again."""

        def sent(token: str) -> Taken:
            given, secrets = {**values, TOKEN: token}, [*self.secrets.values(), token]
            return call.send(
                request,
                reading,
                given,
                secrets,
                inside=self.inside,
                message=message,
                brings=brings,
                asked=asked,
            )

        token = self._token(values)
        try:
            return sent(token)
        except CallError as refused:
            if refused.status != 401 or not token:
                raise
        return sent(self._token(values, refused=token))

    def fires(self, rule: Rule, more: Mapping[str, Any]) -> bool:
        return template.holds(rule.only_if, self._values(more))

    def wants(self, more: Mapping[str, Any]) -> bool:
        """Whether the document asks to be told of a case like this one."""
        return template.holds(self.manifest.cases, self._values(more))

    def changes(self, name: str) -> bool:
        """Whether an action may change something there; a tool may, for all that is known here."""
        action = self.manifest.actions.get(name)
        return action is None or action.changes

    def do(self, rule: Rule, more: Mapping[str, Any]) -> tuple[Taken, dict[str, str]]:
        """What a rule says to do, with the inputs it gives."""
        values = self._values(more)
        given = {name: template.fill(text, values) for name, text in rule.give.items()}
        return self.act(rule.do, given, more)

    def act(
        self, name: str, given: Mapping[str, Any], more: Mapping[str, Any]
    ) -> tuple[Taken, dict[str, str]]:
        """One action, or one tool of its MCP server: what came back, and what to remember."""
        action = self.manifest.actions.get(name)
        if action is None:
            return self._tool(name, given, more), {}
        inputs = {k: given.get(k) or spec.default for k, spec in action.inputs.items()}
        lacking = [k for k, spec in action.inputs.items() if spec.required and not inputs[k]]
        if lacking:
            raise CallError(f"{action.label} needs {', '.join(lacking)}", again=False)
        for k, spec in action.inputs.items():
            if spec.file and inputs[k] and not isinstance(inputs[k], template.Sent):
                raise CallError(f"{action.label}: {k} is a file of a case", again=False)
        values = self._values({**more, **inputs})
        if action.request is None:
            shape = action.arguments if action.arguments is not None else {}
            taken = self._tool(action.tool, call.filled(shape, values), more)
        else:
            message = f"{self.ref}_{more.get('event.key') or ''}_{name}"
            asked = message if more.get("event.key") else ""
            brings = template.fill(action.brings, values)
            taken = self._send(action.request, action.reading, values, asked, brings)
            if action.save and taken.data is None and not taken.ignored:
                raise CallError(f"{action.label}: it did not answer in JSON")
        saved = {
            key: template.written(found)[:400]
            for key, paths in action.save.items()
            if (found := _found(taken.data, paths, values)) not in (None, "")
        }
        if action.answer:
            said = _found(taken.data, action.answer, values)
            taken = replace(taken, text=call.redact(template.written(said), self.secrets.values()))
        return replace(taken, text=taken.text[:MAX_ANSWER]), saved

    def _server(self, more: Mapping[str, Any]) -> mcpcall.Server:
        if self.manifest.mcp is None:
            raise CallError("there is no such action", again=False)
        values = self._values(more)
        token = self._token(values)
        given, secrets = {**values, TOKEN: token}, [*self.secrets.values(), token]
        return mcpcall.Server(self.manifest.mcp, given, secrets, inside=self.inside)

    def _tool(self, name: str, given: Mapping[str, Any], more: Mapping[str, Any]) -> Taken:
        known = self.tools.get(name)
        if known is None:
            raise CallError(f"nobody has trusted a tool called {name}", again=False)
        return self._server(more).call(name, _typed(given, known["schema"]), known)

    def server_tools(self) -> dict[str, dict[str, Any]]:
        """The tools its MCP server lists now; none for a document without one."""
        return self._server({}).tools() if self.manifest.mcp is not None else {}

    def listen(self, cursor: str) -> list[Said]:
        """What was written there past ``cursor``, oldest first."""
        hear = self.manifest.hear
        if hear is None or not template.holds(hear.only_if, self._values({})):
            return []
        values = self._values({"cursor": cursor})
        taken = self._send(hear.request, hear.reading, values)
        items = call.dig(taken.data, hear.items)
        room = None if hear.room is None else template.fill(hear.room[1], values)
        found = []
        for item in items if isinstance(items, list) else ():
            mark = template.written(call.dig(item, hear.cursor))
            if hear.plus and mark.isdigit():
                mark = str(int(mark) + hear.plus)
            here = hear.room is None or template.written(call.dig(item, hear.room[0])) == room
            dull = any(call.dig(item, (path,)) for path in hear.skip)
            answers = "" if hear.reply_to is None else call.dig(item, hear.reply_to[0])
            text = template.written(call.dig(item, hear.text)) if here and not dull else ""
            found.append(
                Said(
                    id=template.written(call.dig(item, hear.id))[:200],
                    text=text,
                    author=_line(call.dig(item, hear.author))[:80],
                    at=_moment(call.dig(item, hear.at)),
                    answers=template.written(answers),
                    cursor=mark[:400],
                )
            )
        if all(_float(s.cursor) is not None for s in found):
            found.sort(key=lambda s: _float(s.cursor) or 0.0)
        return found

    def _ticket(self) -> Ticket:
        if self.manifest.ticket is None:
            raise CallError("this plugin has no tickets", again=False)
        return self.manifest.ticket

    def called(self, kept: Mapping[str, str], more: Mapping[str, Any]) -> tuple[str, str, str]:
        """The ticket among what was saved of a case: what it is there, its name for people and
        the address that opens it; all empty when nothing names one."""
        ticket = self._ticket()
        its = kept.get(ticket.saved, "")
        if not its:
            return "", "", ""
        values = self._values({**more, **{f"kept.{k}": v for k, v in kept.items()}})
        name = _line(template.fill(ticket.name, values))[:200] or its[:200]
        return its, name, call.address(ticket.url, values)[:1000] if ticket.url else ""

    def tickets(self, linked: Sequence[str]) -> dict[str, There]:
        """The linked tickets as they are there now, by name; one that is not there is left out.
        A document that asks for them one at a time is given one."""
        ticket = self._ticket()
        asked: dict[str, Any] = {"tickets": list(linked)} if ticket.items else {"ticket": linked[0]}
        values = self._values(asked)
        try:
            data = self._send(ticket.request, ticket.reading, values).data
        except CallError as refused:
            if ticket.items or refused.status not in (404, 410):
                raise
            return {}
        listed = call.dig(data, ticket.items) if ticket.items else [data]
        if not isinstance(listed, list) or data is None:
            raise CallError("its tickets are not where the document says")
        found = {}
        for item in listed:
            its = template.written(call.dig(item, ticket.id))
            if its in linked:
                found[its] = There(
                    ticket=its,
                    status=_line(call.dig(item, ticket.status))[:120],
                    over=call.meets(item, ticket.over, values),
                    mark=_mark(item, ticket),
                    item=item,
                )
        return found

    def notes(self, there: There) -> list[Said]:
        """What people wrote on a ticket, oldest first, without what this plugin wrote itself."""
        notes = self._ticket().notes
        if notes is None:
            return []
        values, data = self._values({"ticket": there.ticket}), there.item
        if notes.request is not None:
            data = self._send(notes.request, notes.reading, values).data
        listed = call.dig(data, notes.items)
        mine = _line(template.fill(notes.mine, values)).lower()
        found = []
        for item in listed if isinstance(listed, list) else ():
            text = template.written(call.dig(item, notes.text)).strip()
            if not text or _line(text).lower().startswith(mine):
                continue
            if not call.meets(item, notes.only, values):
                continue
            said, author = call.dig(item, notes.at), _line(call.dig(item, notes.author))[:80]
            its = template.written(call.dig(item, notes.id))
            if not its:  # a note with no name of its own is known by what it says
                its = hashlib.sha256(f"{said}\n{author}\n{text}".encode()).hexdigest()[:32]
            found.append(Said(its[:120], text, author, _moment(said), "", ""))
        if all(note.at is not None for note in found):
            found.sort(key=lambda note: note.at or 0.0)
        return found

    def ask(self, request: Request, reading: Reading, asked: str = "") -> Any:
        """The data one request of its document brings; ``asked`` as in `call.send`."""
        return self._send(request, reading, self._values({}), asked=asked).data

    def choices(self, name: str) -> tuple[list[tuple[str, str]], str]:
        """What a field accepts, as ``(value, words)``, and what to say when there is nothing."""
        chooser = self.manifest.find[name]
        values = self._values({})
        taken = self._send(chooser.request, chooser.reading, values)
        items = call.dig(taken.data, chooser.items)
        found: dict[str, str] = {}
        for item in reversed(items) if isinstance(items, list) else ():
            value = template.written(call.dig(item, chooser.value))[:200]
            if value:
                found.setdefault(value, template.written(call.dig(item, chooser.label))[:120])
        return [(v, words or v) for v, words in found.items()][:100], chooser.empty


def _mark(item: Any, ticket: Ticket) -> str:
    """What says that a ticket changed: what the document names, or all of it as it came."""
    said = template.written(call.dig(item, ticket.changed))[:200]
    return said or hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()


def _line(value: Any) -> str:
    return " ".join(template.written(value).split())


def _found(data: Any, paths: Sequence[str], values: Mapping[str, Any]) -> Any:
    """What stands at the first of an action's paths, which may name the values of its request."""
    return call.dig(data, [template.fill(path, values) for path in paths])


def _typed(given: Mapping[str, Any], schema: Mapping[str, Any]) -> dict[str, Any]:
    """Arguments as the tool's own schema types them: a routine and a rule give texts."""
    props = schema.get("properties") if isinstance(schema.get("properties"), Mapping) else {}
    out: dict[str, Any] = {}
    for name, value in given.items():
        spec = (props or {}).get(name)
        kind = spec.get("type") if isinstance(spec, Mapping) else None
        if isinstance(value, str) and kind in ("integer", "number"):
            number = _float(value)
            if number is None:
                raise CallError(f"{name} is a number", again=False)
            value = int(number) if kind == "integer" else number
        elif isinstance(value, str) and kind == "boolean":
            value = value.strip().lower() in ("true", "yes", "1", "on")
        out[str(name)] = value
    return out


def secrets_of(row: Mapping[str, Any]) -> dict[str, str]:
    """Its secret fields, opened; :class:`VaultError` when the row is another customer's or was
    written by another key."""
    if row["sealed"] is None:
        return {}
    bound = settings.binding(int(row["organization_id"]), str(row["ref"]))
    return secretbox.current().open(bound, str(row["sealed"]))


def opened(row: Mapping[str, Any], *, untrusted: bool = False) -> Live:
    """The plugin in ``row``, or :class:`NotTrustedError`. ``untrusted``: somebody who may trust it
    is trying it before they do. Raises :class:`CallError` when its secret does not open."""
    manifest = parse(str(row["document"]))
    config = settings.complete(manifest, row["config"])
    try:
        secrets = secrets_of(row)
    except VaultError as exc:
        raise CallError(f"its secret does not open: {exc}") from exc
    known = {n: s for n, s in secrets.items() if n in manifest.fields}
    if not untrusted and not trust.trusted(row, manifest, trust.hosts(manifest, config | known)):
        raise NotTrustedError(f"{row['name']} is not what somebody trusted")
    return Live(
        ref=str(row["ref"]),
        name=str(row["name"]),
        manifest=manifest,
        config=config,
        secrets=known,
        tools=row["tools"],
        inside=bool(row["inside"]),
    )
