"""Which open case somebody outside means (ADR #582). Pure.

A message names its case in one of three ways: it answers one the plugin sent about it; it starts
with its number, ``/42``, ``/case_42``, ``/case-42``; or with its title as a person types it,
``/caso-exemplo`` for "Caso Exemplo", in full or as far as it takes to be the only one. ``!`` does
as well as ``/``: Slack keeps the slash for itself. Whatever follows is what they have to say.

**Only the customer's own open cases are looked among**: the caller gives them, read for the
plugin's customer. A name that is another customer's case is a name of nothing here, and the answer
is the same as for one that never was.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from netcorenoc.engine.plugins.template import slug

__all__ = ["ASKED", "MANY", "NONE", "Heard", "understand"]

#: ``/word``, the bot's own name Telegram adds behind it, and the rest.
_COMMAND = re.compile(r"\s*[/!]([\w-]{1,120})(?:@\w+)?(?:[\s:,]+(.*))?\s*", re.DOTALL)
_NUMBER = re.compile(r"(?:case[-_]?)?([0-9]{1,18})", re.IGNORECASE)
#: What a chat's own menu sends, and what asks for the list.
_MENU = frozenset({"start", "help", "cases", "casos"})
#: The shortest beginning of a title that may stand for it.
_SHORTEST = 3
#: Why a message is in no case, as they are told.
NONE = "No open case goes by that name."
MANY = "More than one open case goes by that name: use its number."
ASKED = "The open cases:"


@dataclass(frozen=True)
class Heard:
    """``case`` is None when no one open case goes by that name, and ``why`` says so; ``text`` is
    empty when they only named it."""

    case: int | None
    text: str
    why: str = ""


def _named(word: str, cases: Sequence[Mapping[str, Any]]) -> list[int]:
    """The cases that go by ``word``: its number, its title, or a beginning only it has."""
    number = _NUMBER.fullmatch(word)
    if number is not None:
        wanted = int(number.group(1))
        return [wanted] if any(c["situation_id"] == wanted for c in cases) else []
    said = slug(word)
    if not said:
        return []
    titles = [(slug(str(c["title"])), int(c["situation_id"])) for c in cases]
    if whole := [sid for title, sid in titles if title == said]:
        return whole
    return [sid for title, sid in titles if len(said) >= _SHORTEST and title.startswith(said)]


def understand(text: str, answers: int | None, cases: Sequence[Mapping[str, Any]]) -> Heard | None:
    """What a message is about: ``answers`` is the case of the message it answers, if it does. None
    when it is people talking to each other."""
    command = _COMMAND.fullmatch(text)
    if command is not None:
        word, rest = command.group(1), (command.group(2) or "").strip()
        if word.lower() in _MENU:
            return Heard(None, "", ASKED)
        found = _named(word, cases)
        if len(found) == 1:
            return Heard(found[0], rest)
        return Heard(None, rest, MANY if found else NONE)
    if answers is not None and any(c["situation_id"] == answers for c in cases):
        return Heard(answers, text.strip()) if text.strip() else None
    return None
