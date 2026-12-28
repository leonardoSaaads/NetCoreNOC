"""How a plugin's texts are filled, and how its conditions are read (ADR #579).

A text names a value as ``{case.title}``, or through filters, ``{message.text|short|html}``; ``{{``
and ``}}`` are braces. **Nothing is evaluated**: there is no arithmetic, no call and no code, so a
document can say what to put where and nothing else. Where a value goes decides how it is written
(`call.py`): into an address it is percent-encoded, into JSON it is one JSON value, whatever it
holds. A filter is for the text inside — HTML that Telegram reads, Slack's own marks.

A file of the case (:class:`Sent`) is its name in a text, and its bytes through ``base64``.

A condition is a mapping from a value's name to what it must be; all of it must hold::

    if: {case.priority: [critical, major], event.name: {in: tell}, talk: true}

Pure.
"""

from __future__ import annotations

import base64
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from html import escape
from typing import Any

__all__ = [
    "FILTERS",
    "FILTER_WORDS",
    "FULL_NAME",
    "Sent",
    "Values",
    "fill",
    "holds",
    "lacks",
    "names",
    "slug",
    "typed",
    "written",
]

#: What a text may name: a text, a number, a switch or a list of chosen words.
Values = Mapping[str, Any]
FULL_NAME = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)?")
_HOLE = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")
#: The longest any one filled text may be; past it the text is cut.
MAX_FILLED = 16_000


class Sent(str):
    """A file of the case given to a plugin (ADR #604): its name, wherever a text names it, and
    the bytes behind it."""

    __slots__ = ("data",)
    data: bytes

    @classmethod
    def of(cls, name: str, data: bytes) -> Sent:
        sent = cls(name)
        sent.data = data
        return sent


def _base64(text: str) -> str:
    raw = text.data if isinstance(text, Sent) else text.encode()
    return base64.b64encode(raw).decode("ascii")


def _contents(text: str) -> str:
    return text.data.decode("utf-8", "replace") if isinstance(text, Sent) else text


def slug(text: str) -> str:
    """``Caso Exemplo`` as a person types it after a slash: ``caso-exemplo``. Accents go, and the
    letters of any alphabet stay."""
    apart = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in apart if not unicodedata.combining(c)).lower()
    return re.sub(r"[\W_]+", "-", plain).strip("-")


def _slack(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _cut(longest: int) -> Callable[[str], str]:
    return lambda t: t if len(t) <= longest else t[: longest - 1] + "…"


#: What a value goes through on its way into a text. `number` matters where a value keeps its type
#: (:func:`typed`), `path` where an address is made (`call.address`).
FILTERS: dict[str, Callable[[str], str]] = {
    "html": lambda t: escape(t, quote=True),
    "slack": _slack,
    "upper": str.upper,
    "lower": str.lower,
    "slug": slug,
    "line": lambda t: " ".join(t.split()),
    "short": _cut(300),
    "long": _cut(3000),
    "number": lambda t: t,
    "path": lambda t: "/".join(p for p in t.split("/") if p not in ("", ".", "..")),
    "last": lambda t: re.split(r"[?#]", t, maxsplit=1)[0].rstrip("/").rpartition("/")[2],
    "base64": _base64,
    "contents": _contents,
    "csv": lambda t: ",".join(p.strip() for p in t.split(",")),
}
#: What each does, for the console's reference and `docs/plugins.md`.
FILTER_WORDS: dict[str, str] = {
    "html": "As a text inside HTML: < becomes &lt;",
    "slack": "As a text inside Slack's own formatting",
    "upper": "In capitals",
    "lower": "In small letters",
    "slug": "As a name in a command: caso-exemplo",
    "line": "On one line",
    "short": "Its first 300 characters",
    "long": "Its first 3000 characters",
    "number": "As a number in JSON, not a text",
    "path": "As an address's path, which cannot climb out of it",
    "last": "The last part of an address: NOC-12 of …/browse/NOC-12?focusedId=1",
    "base64": "In base64; of a file, its bytes",
    "contents": "What is written in a file, in place of its name",
    "csv": "A list with nothing but commas between",
}


def written(value: Any) -> str:
    """A value as it reads inside a text; a file stays one, for a filter that wants its bytes."""
    if isinstance(value, Sent):
        return value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list | tuple):
        return ", ".join(written(v) for v in value)
    return str(value)


def names(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """``(name, filters)`` of every value ``text`` names; :class:`ValueError` for a stray brace, a
    name no value could have or a filter there is not."""
    found = []
    for hole in _HOLE.finditer(text):
        if hole.group(0) in ("{{", "}}"):
            continue
        name, *through = (hole.group(1) or "").split("|")
        if not FULL_NAME.fullmatch(name):
            raise ValueError(f"{hole.group(0)!r} names no value; a brace itself is written twice")
        for one in through:
            if one not in FILTERS:
                raise ValueError(f"there is no filter {one!r}: {', '.join(sorted(FILTERS))}")
        found.append((name, tuple(through)))
    return found


def lacks(text: str, values: Values) -> bool:
    """Whether ``text`` names a value there is nothing for."""
    return any(not written(values.get(name)) for name, _ in names(text))


def _as_is(text: str, _through: Sequence[str]) -> str:
    return text


def fill(text: str, values: Values, write: Callable[[str, Sequence[str]], str] = _as_is) -> str:
    """``text`` with each value in its place, through its filters and then through ``write``, which
    is told them. A name nothing was given for is empty: a case with no owner has none to name."""

    def one(hole: re.Match[str]) -> str:
        if hole.group(0) in ("{{", "}}"):
            return hole.group(0)[0]
        name, *through = (hole.group(1) or "").split("|")
        said = written(values.get(name))
        for one_of in through:
            said = FILTERS[one_of](said)
        return write(said, through)

    filled = _HOLE.sub(one, text)
    if len(filled) > MAX_FILLED and not any(
        isinstance(values.get(name), Sent) for name, _through in names(text)
    ):  # half a file is no file
        return filled[:MAX_FILLED]
    return filled


def _number(said: str) -> int | float | None:
    try:
        return int(said) if re.fullmatch(r"-?[0-9]+", said) else float(said)
    except ValueError:
        return None


def typed(text: str, values: Values) -> Any:
    """``text`` filled, keeping the value's own type when it is all the text there is: a switch
    stays true or false, a list a list, and ``{kept.message|number}`` is a number."""
    whole = re.fullmatch(r"\{([^{}|]+)(\|number)?\}", text)
    if whole is None:
        return fill(text, values)
    value = values.get(whole.group(1))
    if whole.group(2):
        return _number(written(value))
    return "" if value is None else value


def _is(value: Any, wanted: Any, values: Values) -> bool:
    if isinstance(wanted, bool):
        return (written(value) not in ("", "false")) is wanted
    if isinstance(wanted, list):
        return any(_is(value, one, values) for one in wanted)
    if isinstance(wanted, Mapping):
        if "not" in wanted:
            return not _is(value, wanted["not"], values)
        listed = values.get(str(wanted["in"])) or []
        return written(value) in [written(v) for v in listed]
    said = fill(wanted, values) if isinstance(wanted, str) else written(wanted)
    return written(value).lower() == said.lower()


def holds(condition: Mapping[str, Any], values: Values) -> bool:
    """Whether every part of ``condition`` holds; an empty one always does."""
    return all(_is(values.get(name), wanted, values) for name, wanted in condition.items())
