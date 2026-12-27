"""A plugin ready to work: its document read, its secrets opened, its trust checked (ADR #581).

Everything a plugin does goes through :func:`opened`, whoever asks — the outbox, a routine, an
agent, a person pressing "Try it" — so there is one place where a plugin that is not what somebody
trusted is refused. Its methods block on the network: call them in a thread, never under
``store.lock``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.plugins import call, mcpcall, settings, template, trust
from netcorenoc.engine.plugins.call import CallError, Taken
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import Manifest, Rule

__all__ = ["Live", "NotTrustedError", "Said", "compiled", "opened", "secrets_of"]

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


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except TypeError, ValueError:
        return None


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

    def fires(self, rule: Rule, more: Mapping[str, Any]) -> bool:
        return template.holds(rule.only_if, self._values(more))

    def wants(self, more: Mapping[str, Any]) -> bool:
        """Whether the document asks to be told of a case like this one."""
        return template.holds(self.manifest.cases, self._values(more))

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
        values = self._values({**more, **inputs})
        if action.request is None:
            shape = action.arguments if action.arguments is not None else {}
            taken = self._tool(action.tool, call.filled(shape, values), more)
        else:
            message = f"{self.ref}_{more.get('event.key') or ''}_{name}"
            taken = call.send(
                action.request,
                action.reading,
                values,
                self.secrets.values(),
                inside=self.inside,
                message=message if more.get("event.key") else "",
            )
        saved = {
            key: template.written(found)[:400]
            for key, paths in action.save.items()
            if (found := call.dig(taken.data, paths)) not in (None, "")
        }
        if action.answer:
            said = call.dig(taken.data, action.answer)
            taken = replace(taken, text=call.redact(template.written(said), self.secrets.values()))
        return replace(taken, text=taken.text[:MAX_ANSWER]), saved

    def _server(self, more: Mapping[str, Any]) -> mcpcall.Server:
        if self.manifest.mcp is None:
            raise CallError("there is no such action", again=False)
        values = self._values(more)
        return mcpcall.Server(self.manifest.mcp, values, self.secrets.values(), inside=self.inside)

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
        taken = call.send(
            hear.request, hear.reading, values, self.secrets.values(), inside=self.inside
        )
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
                    author=" ".join(template.written(call.dig(item, hear.author)).split())[:80],
                    at=_float(call.dig(item, hear.at)),
                    answers=template.written(answers),
                    cursor=mark[:400],
                )
            )
        if all(_float(s.cursor) is not None for s in found):
            found.sort(key=lambda s: _float(s.cursor) or 0.0)
        return found

    def choices(self, name: str) -> tuple[list[tuple[str, str]], str]:
        """What a field accepts, as ``(value, words)``, and what to say when there is nothing."""
        chooser = self.manifest.find[name]
        values = self._values({})
        taken = call.send(
            chooser.request, chooser.reading, values, self.secrets.values(), inside=self.inside
        )
        items = call.dig(taken.data, chooser.items)
        found: dict[str, str] = {}
        for item in reversed(items) if isinstance(items, list) else ():
            value = template.written(call.dig(item, chooser.value))[:200]
            if value:
                found.setdefault(value, template.written(call.dig(item, chooser.label))[:120])
        return [(v, words or v) for v, words in found.items()][:100], chooser.empty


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
