"""The words the integrations share: what happened, the notice about it, and what a kind is.

Pure: no network, no database. `catalogue.py` holds the kinds, and each adapter turns a
:class:`Notice` into its system's own request.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

__all__ = [
    "EVENTS",
    "PRIORITY_RANK",
    "TEST",
    "Connection",
    "Field",
    "IntegrationError",
    "Kind",
    "Notice",
    "Place",
    "Places",
    "SendError",
    "Sent",
]

#: What a destination may hear, in the order that decides when one change is several of them.
EVENTS: dict[str, str] = {
    "resolved": "Resolved",
    "opened": "New case",
    "late": "Not taken in time",
    "people": "Needs a person",
    "raised": "Priority raised",
    "moved": "Taken, waiting, back in the queue",
}
#: The one event nobody chooses: a person asked for a test message.
TEST = "test"
PRIORITY_RANK: dict[str, int] = {"minor": 0, "major": 1, "critical": 2}


class IntegrationError(ValueError):
    """Settings that cannot work, in a sentence that names the field and never its value."""


class SendError(Exception):
    """A notice that was not taken, in a sentence for the person who set the destination up.

    ``again`` says what to do with it: True while the destination is at fault (no answer, a limit,
    a token revoked) — it and everything behind it waits, ``after`` seconds when the other side
    said how long; False when this one notice will never be accepted, so the next may go.
    """

    def __init__(self, text: str, *, again: bool = True, after: float | None = None) -> None:
        super().__init__(text)
        self.again = again
        self.after = after


@dataclass(frozen=True)
class Field:
    """One field of a kind's form. The console draws the form from these and knows none by name."""

    name: str
    label: str
    secret: bool = False
    #: A secret typed in the open: an address has to be read to be checked.
    legible: bool = False
    placeholder: str = ""
    help: str = ""
    #: ``(words, address)`` of the page where the value comes from.
    link: tuple[str, str] | None = None
    #: ``(value, words)``; the first is the default.
    choices: tuple[tuple[str, str], ...] = ()
    #: The appliance makes the value itself: the form offers a new one and a way to copy it.
    generated: bool = False
    #: The destination can list what this field accepts (:attr:`Kind.find`).
    found: bool = False
    max_len: int = 200


@dataclass(frozen=True)
class Connection:
    """A destination as an adapter needs it: its settings, its opened secrets, its own name."""

    ref: str
    config: Mapping[str, str]
    secrets: Mapping[str, str]


@dataclass(frozen=True)
class Notice:
    """What to tell, already decided: an adapter only chooses how it looks there."""

    key: str  # the same on every attempt
    event: str
    loud: bool  # False: only bring what was already sent up to date
    at: float
    line: str  # what happened, in one sentence
    case_id: int
    priority: str
    status: str  # the case's status now, in words
    held: bool  # somebody has it
    over: bool  # it is resolved
    title: str | None = None
    customer: str | None = None
    owner: str | None = None
    url: str | None = None
    thread: str | None = None  # what `Sent.thread` said the first time

    @property
    def subject(self) -> str:
        """The case in a few words, whatever may be said of it."""
        name = f"Case #{self.case_id}"
        return f"{name}: {self.title}" if self.title else name


@dataclass(frozen=True)
class Sent:
    """Taken. ``thread`` finds the message again; ``config`` holds what the system moved; a test
    message says ``place``, where it landed in words a person knows."""

    thread: str | None = None
    config: Mapping[str, str] | None = None
    place: str = ""


@dataclass(frozen=True)
class Place:
    """Somewhere a notice may go: a chat the bot is in."""

    value: str
    label: str


@dataclass(frozen=True)
class Places:
    """What a destination listed, and where to go when the one wanted is not there yet."""

    found: tuple[Place, ...]
    link: tuple[str, str] | None = None


@dataclass(frozen=True)
class Kind:
    id: str
    label: str
    about: str
    fields: tuple[Field, ...]
    send: Callable[[Connection, Notice], Sent]
    #: What a new one hears unless its person says otherwise.
    events: tuple[str, ...]
    min_priority: str
    #: Seconds between two notices, under the limit the system publishes.
    pace_s: float
    #: It keeps one message for a case, updated in silence between the notices that make a sound.
    follows: bool
    #: Checks the settings and the secrets given, either half alone; raises
    #: :class:`IntegrationError`.
    clean: Callable[[Mapping[str, str], Mapping[str, str]], None]
    find: Callable[[Connection], Places] | None = None

    def describe(self) -> dict[str, Any]:
        """What the console draws the form from."""
        return {
            "id": self.id,
            "label": self.label,
            "about": self.about,
            "events": list(self.events),
            "min_priority": self.min_priority,
            "updates": self.follows,
            "fields": [
                {
                    "name": f.name,
                    "label": f.label,
                    "secret": f.secret,
                    "legible": f.legible or not f.secret,
                    "placeholder": f.placeholder,
                    "help": f.help,
                    "link": None if f.link is None else {"label": f.link[0], "url": f.link[1]},
                    "choices": [{"value": v, "label": words} for v, words in f.choices],
                    "generated": f.generated,
                    "found": f.found,
                    "max_len": f.max_len,
                }
                for f in self.fields
            ],
        }
