"""What a syslog message means: the shipped messages, and an admin's own (ADR #606).

**A message is written as the device writes it**, never as a regular expression: ``{port}`` stands
for one word that names what is down, ``{what...}`` for the rest of the line, ``{*}`` for anything.
A template becomes a row of plain texts to find one after another, so reading a line costs one pass
over it for each template and no line can make it slower — a pattern a person types can, and the
trap path is no place for one.

The names between braces are the alarm's instance: the port, the peer, the slot. A message's
`raise` and `clear` name the same ones, or the clear would close nothing; that is checked when the
document is read, for the shipped file as for an admin's.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

import yaml

from netcorenoc.ingest.vocabulary import own

__all__ = [
    "MAX_TEMPLATE",
    "SEVERITIES",
    "Message",
    "Template",
    "TemplateError",
    "build",
    "compile_template",
    "shipped",
]

MAX_TEMPLATE = 300
_MAX_VALUE = 120
_SPACES = re.compile(r"\s+")
_HOLE = re.compile(r"\{(\*|[a-z][a-z0-9_]{0,23}(?:\.\.\.)?)\}")
SEVERITIES = ("critical", "major", "minor", "warning")


class TemplateError(ValueError):
    """A template that cannot be used, in the words an admin reads."""


@dataclass(frozen=True)
class Template:
    """Texts to find in order, and what stands between them."""

    texts: tuple[str, ...]
    holes: tuple[str, ...]

    @property
    def names(self) -> frozenset[str]:
        return frozenset(h.removesuffix("...") for h in self.holes if h != "*")

    def read(self, line: str, low: str) -> dict[str, str] | None:
        """What stands in each named hole of ``line`` (``low`` is it in lower case), or None."""
        at = low.find(self.texts[0])
        if at < 0:
            return None
        at += len(self.texts[0])
        out: dict[str, str] = {}
        for hole, text in zip(self.holes, self.texts[1:], strict=True):
            end = low.find(text, at) if text else len(line)
            if end < 0:
                return None
            value = line[at:end]
            if hole == "*":
                pass
            elif hole.endswith("..."):
                out[hole[:-3]] = value.strip()[:_MAX_VALUE]
            else:
                word = value.strip()
                if not text:  # the last thing in the template: one word of what is left
                    word = word.split(" ", 1)[0].rstrip(".,;:)]\"'")
                if not word or " " in word or len(word) > _MAX_VALUE:
                    return None
                out[hole] = word
            at = end + len(text)
        return out


def plain(text: str) -> str:
    """A line or a template with its spacing made one: vendors differ in nothing but that."""
    return _SPACES.sub(" ", text).replace(" : ", ": ")


def compile_template(text: str) -> Template:
    if not isinstance(text, str) or not text.strip():
        raise TemplateError("write the message as the device writes it")
    if len(text) > MAX_TEMPLATE:
        raise TemplateError(f"at most {MAX_TEMPLATE} characters")
    pieces = _HOLE.split(plain(text))
    texts, holes = [p.lower() for p in pieces[::2]], pieces[1::2]
    if any("{" in t or "}" in t for t in texts):
        raise TemplateError("inside braces goes one short name, such as {port}, or *")
    if len(texts[0].strip()) < 3:
        raise TemplateError("begin with a few letters of the message itself, before the first {")
    if any(not t for t in texts[1:-1]):
        raise TemplateError("two braces need some text between them")
    if len(set(holes) - {"*"}) != len([h for h in holes if h != "*"]):
        raise TemplateError("a name can be used once")
    if any(h.endswith("...") for h in holes[:-1]) or (
        holes and holes[-1].endswith("...") and texts[-1]
    ):
        raise TemplateError("a name with ... takes the rest of the line: it goes last")
    return Template(tuple(texts), tuple(holes))


@dataclass(frozen=True)
class Message:
    """One event: its OID, how serious it is, and the lines that raise and clear it."""

    oid: str
    clear_oid: str | None
    name: str
    severity: str
    raised: tuple[Template, ...]
    cleared: tuple[Template, ...]

    def read(self, line: str, low: str) -> tuple[str, dict[str, str]] | None:
        """``("raise" | "clear", the names' values)`` when ``line`` is this message."""
        for template in self.cleared:  # first: a clear may repeat the words of the raise
            values = template.read(line, low)
            if values is not None:
                return "clear", values
        for template in self.raised:
            values = template.read(line, low)
            if values is not None:
                return "raise", values
        return None


def build(oid: str, clear_oid: str | None, row: Mapping[str, Any]) -> Message:
    """One message of a document, or :class:`TemplateError` saying what to change."""
    name = str(row.get("name") or "").strip()
    if not 1 <= len(name) <= 80:
        raise TemplateError("give the alarm a name of at most 80 characters")
    severity = str(row.get("severity") or "major")
    if severity not in SEVERITIES:
        raise TemplateError(f"the severity is one of {', '.join(SEVERITIES)}")
    raised = tuple(compile_template(t) for t in row.get("raise") or ())
    cleared = tuple(compile_template(t) for t in row.get("clear") or ())
    if not raised:
        raise TemplateError("write the message that raises it")
    names = {t.names for t in (*raised, *cleared)}
    if len(names) > 1:
        raise TemplateError("the message that clears it names the same things in braces")
    return Message(oid, clear_oid if cleared else None, name, severity, raised, cleared)


#: The standard notification a `trap` is cleared by, where the shipped file names one.
_CLEARED_BY = {
    "1.3.6.1.6.3.1.1.5.3": "1.3.6.1.6.3.1.1.5.4",
    "1.3.6.1.2.1.15.7.2": "1.3.6.1.2.1.15.7.1",
}


@cache
def shipped() -> tuple[Message, ...]:
    """The messages this version ships (`syslog.yaml`), read once."""
    text = resources.files(__package__).joinpath("syslog.yaml").read_text(encoding="utf-8")
    out = []
    for row in yaml.safe_load(text):
        oid = str(row.get("trap") or f"{own.SYSLOG}.1.{int(row['id'])}")
        out.append(build(oid, _CLEARED_BY.get(oid) or own.clear_of(oid), row))
    return tuple(out)


def notifications(messages: Iterable[Message] | None = None) -> list[tuple[str, str, str]]:
    """(OID, name, severity) of the ones that have an OID of this appliance."""
    out = []
    for message in shipped() if messages is None else messages:
        if own.is_own(message.oid):
            out.append((message.oid, message.name, message.severity))
            if message.clear_oid:
                out.append((message.clear_oid, f"{message.name} — over", "cleared"))
    return out
