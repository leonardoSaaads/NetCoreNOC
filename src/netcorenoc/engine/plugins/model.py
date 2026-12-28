"""What a plugin is once its document is read: its parts, and the words they may use (ADR #579).

The tables below are the whole vocabulary. The checks (`parts.py`), the console's reference panel
and `docs/plugins.md` are all made from them, so a value or an event cannot exist in one and not in
the others. Pure.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "ANY_CASE",
    "CASE_EVENTS",
    "CASE_VALUES",
    "EVENTS",
    "FIELD_TYPES",
    "FILE_WORDS",
    "FORMAT",
    "INVENTORY",
    "PLACES",
    "SECRET_TYPES",
    "VALUES",
    "Action",
    "Chooser",
    "Field",
    "Hear",
    "Input",
    "Inventory",
    "Listing",
    "Manifest",
    "Mcp",
    "Notes",
    "Reading",
    "Request",
    "Rule",
    "SignIn",
    "Text",
    "Ticket",
    "Word",
]

#: The format this version reads (the document's first key, ``plugin: 1``).
FORMAT = 1

#: Where on a customer's page a plugin is offered.
PLACES: dict[str, str] = {
    "access": "How its systems are reached",
    "communications": "How it is talked to",
    "routines": "What troubleshooting may use",
}

#: What happens on a case, in the order that decides when one change is several of them.
CASE_EVENTS: dict[str, str] = {
    "case.resolved": "The case is resolved",
    "case.opened": "A case is opened",
    "case.late": "Nobody took it in the time its priority allows",
    "case.people": "The agents handed it to a person",
    "case.raised": "Its priority went up",
    "case.message": "Somebody wrote to everyone on the case",
    "case.changed": "It was taken, is waiting, or went back to the queue",
}
#: The rules of every case event the document does not list by itself.
ANY_CASE = "case.*"
EVENTS: dict[str, str] = {
    **CASE_EVENTS,
    "message.posted": "What somebody wrote outside is in its case",
    "message.asked": "Somebody named a case and wrote nothing more",
    "message.unmatched": "Somebody named no open case, or more than one",
    "ticket.asked": "Somebody asked for a ticket on the case",
}

CASE_VALUES: dict[str, str] = {
    "case.id": "Its number",
    "case.title": "Its title",
    "case.priority": "Its priority: critical, major or minor",
    "case.status": "Its status, in words",
    "case.over": "Whether it is resolved: true or false",
    "case.owner": "Who has it",
    "case.customer": "The customer's name",
    "case.url": "The address that opens it",
    "case.command": "What to type to write in it, as in /case_42",
    "case.key": "The same for every notice about it, and nobody else's",
    "case.opened": "When it was opened (UTC)",
    "case.description": "Its description",
    "case.summary": "Its executive summary",
    "case.analysis": "Its current analysis",
    "case.next_step": "What the NOC does next",
    "case.solution": "How it was solved",
}
VALUES: dict[str, str] = {
    **CASE_VALUES,
    "event.name": "What happened: opened, late, people, raised, message, changed, resolved",
    "event.line": "What happened, in a sentence",
    "event.key": "The same on every attempt to tell it",
    "event.at": "When (UTC)",
    "message.text": "What was written",
    "message.author": "Who wrote it, by role: NOC engineer, NOC agent, Customer",
    "message.name": "Who wrote it, by name",
    "message.id": "The other side's name for a message it sent",
    "cases.list": "The customer's open cases, a line each with its command",
    "plugin.name": "What this plugin is called here",
}

FIELD_TYPES: dict[str, str] = {
    "text": "One line",
    "long": "Several lines",
    "number": "A number",
    "url": "An address, https://…",
    "host": "A host's name or address",
    "switch": "On or off",
    "one": "One of a list",
    "many": "Any of a list",
    "image": "A picture, up to 300 KB",
}
#: What an action says to take a file of the case, or to bring one (ADR #604).
FILE_WORDS: dict[str, str] = {
    "type: file": "An input that is a file of the case",
    "ends: [pcap, pcapng]": "How the names of the files it reads end",
    "brings: now.pcapng": "Its answer is a file, kept by this name",
}
#: The kinds of field that may hold a secret.
SECRET_TYPES = frozenset({"text", "long", "url"})

Condition = Mapping[str, Any]


#: What each list of an inventory may give, by name: whether it must, and what it is.
INVENTORY: dict[str, dict[str, tuple[bool, str]]] = {
    "devices": {
        "id": (True, "What the other lists call the device"),
        "name": (False, "Its name, given to an element that has none"),
        "address": (False, "Its address, by which it is found here first"),
    },
    "links": {
        "a": (True, "The device at one end"),
        "a_port": (False, "Its port"),
        "z": (True, "The device at the other end"),
        "z_port": (False, "That one's port"),
    },
    "circuits": {
        "id": (True, "What `ends` calls the circuit"),
        "designation": (True, "The circuit's name, as the customer says it"),
        "a_end": (False, "Where it begins"),
        "z_end": (False, "Where it ends"),
        "bandwidth": (False, "Its capacity"),
        "service": (False, "What kind it is"),
        "status": (False, "How it is there"),
        "owner": (False, "Whose it is"),
        "provider": (False, "Who gives it"),
        "rfs_date": (False, "Since when"),
        "cease_date": (False, "Until when"),
    },
    "ends": {
        "circuit": (True, "The circuit that ends there"),
        "device": (True, "The device it ends on"),
        "port": (False, "The port"),
        "side": (False, "Which end: A or Z"),
    },
}


@dataclass(frozen=True)
class Field:
    """One field of the screen a document draws."""

    name: str
    label: str
    type: str = "text"
    secret: bool = False
    required: bool = True
    default: Any = None
    placeholder: str = ""
    help: str = ""
    link: tuple[str, str] | None = None  # (words, address): where the value comes from
    choices: Mapping[str, str] = field(default_factory=dict)
    generated: bool = False  # a random value is as good as any: the screen offers one
    shown_if: Condition = field(default_factory=dict)


@dataclass(frozen=True)
class Word:
    """A value said in another's place: a priority as an emoji, or as Jira's name for it."""

    of: str
    to: Mapping[str, str]
    other: str = ""


@dataclass(frozen=True)
class Text:
    text: str
    only_if: Condition = field(default_factory=dict)
    other: str = ""


@dataclass(frozen=True)
class Request:
    """One HTTP request, its values still in braces."""

    method: str
    url: str
    query: Mapping[str, str] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)
    json: Any = None
    form: Mapping[str, str] | None = None
    files: Mapping[str, str] = field(default_factory=dict)  # part → an image field or a file input
    file: str = ""  # a file input whose bytes are the whole body
    text: str | None = None
    basic: tuple[str, str] | None = None
    sign: str = ""  # a Standard Webhooks secret


@dataclass(frozen=True)
class Reading:
    """How an answer is read, beyond its status."""

    ok: Mapping[str, Any] = field(default_factory=dict)  # path → what it must be
    error: tuple[str, ...] = ()  # where the reason is
    ignore: tuple[str, ...] = ()  # reasons that are no failure
    retry: tuple[str, ...] = ()  # reasons worth trying again
    wait: tuple[str, ...] = ()  # where it says how many seconds
    moved: Mapping[str, tuple[str, ...]] = field(default_factory=dict)  # field → its new value


@dataclass(frozen=True)
class Input:
    about: str = ""
    required: bool = True
    default: str = ""
    file: bool = False  # a file of the case, not a text (ADR #604)
    ends: tuple[str, ...] = ()  # how the names of the files it reads end; empty: any


@dataclass(frozen=True)
class Action:
    """One thing the plugin can do: a request of its own, or a tool of its MCP server."""

    name: str
    label: str
    about: str = ""
    inputs: Mapping[str, Input] = field(default_factory=dict)
    request: Request | None = None
    tool: str = ""
    arguments: Any = None
    reading: Reading = Reading()
    save: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    answer: tuple[str, ...] = ()
    brings: str = ""  # its answer is a file, by this name
    changes: bool = True  # it writes, sends or switches something there
    offer: bool = False  # routines and agents may be let use it, not only the document


@dataclass(frozen=True)
class Rule:
    do: str
    give: Mapping[str, str] = field(default_factory=dict)
    only_if: Condition = field(default_factory=dict)


@dataclass(frozen=True)
class Hear:
    """How what people write there is read back: asked for every few seconds."""

    request: Request
    items: tuple[str, ...]
    id: tuple[str, ...]
    text: tuple[str, ...]
    author: tuple[str, ...] = ()
    at: tuple[str, ...] = ()
    skip: tuple[str, ...] = ()
    cursor: tuple[str, ...] = ()
    plus: int = 0
    room: tuple[tuple[str, ...], str] | None = None  # (where, what it must be)
    reply_to: tuple[tuple[str, ...], str] | None = None  # (where, the saved value it names)
    every: float = 5.0
    only_if: Condition = field(default_factory=dict)
    reading: Reading = Reading()


@dataclass(frozen=True)
class Chooser:
    """How the screen lists what a field accepts: the chats a bot is in."""

    request: Request
    items: tuple[str, ...]
    value: tuple[str, ...]
    label: tuple[str, ...]
    empty: str = ""
    reading: Reading = Reading()


@dataclass(frozen=True)
class Notes:
    """How what people write on a ticket is read back."""

    items: tuple[str, ...]
    text: tuple[str, ...]
    mine: str  # how a note this plugin wrote begins: it is not read back
    request: Request | None = None  # None: they come with the ticket
    id: tuple[str, ...] = ()
    author: tuple[str, ...] = ()
    at: tuple[str, ...] = ()
    only: Condition = field(default_factory=dict)  # path → what it must be
    reading: Reading = Reading()


@dataclass(frozen=True)
class Ticket:
    """A case's ticket on the other side: what names it, and how it is read again."""

    saved: str  # the saved value that is its name there
    name: str
    request: Request
    id: tuple[str, ...]
    status: tuple[str, ...]
    over: Condition  # path → what it is once the ticket is over there
    url: str = ""
    items: tuple[str, ...] = ()  # none: one request for each ticket
    changed: tuple[str, ...] = ()  # none: whatever came with it
    notes: Notes | None = None
    link: Rule | None = None  # finds the ticket somebody typed
    every: float = 30.0
    reading: Reading = Reading()


@dataclass(frozen=True)
class Listing:
    """One list of the other side, read page by page."""

    request: Request
    items: tuple[str, ...]
    take: Mapping[str, tuple[str, ...]]  # what each item gives → where it stands
    next: tuple[str, ...] = ()  # the address of the next page; none: one page is all
    reading: Reading = Reading()


@dataclass(frozen=True)
class Inventory:
    """The customer's own record of its network: what is read of it, and how often."""

    lists: Mapping[str, Listing]
    every: float = 3600.0


@dataclass(frozen=True)
class SignIn:
    """A token asked for with the plugin's own credentials, and kept until it ends."""

    request: Request
    token: tuple[str, ...]
    lasts: tuple[str, ...] = ()
    only_if: Condition = field(default_factory=dict)
    reading: Reading = Reading()


@dataclass(frozen=True)
class Mcp:
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    basic: tuple[str, str] | None = None


@dataclass(frozen=True)
class Manifest:
    id: str
    name: str
    version: str
    about: str
    places: tuple[str, ...]
    fields: Mapping[str, Field]
    words: Mapping[str, Word]
    texts: Mapping[str, Text]
    cases: Condition
    actions: Mapping[str, Action]
    on: Mapping[str, tuple[Rule, ...]]
    mcp: Mcp | None
    hear: Hear | None
    ticket: Ticket | None
    inventory: Inventory | None
    signin: SignIn | None
    find: Mapping[str, Chooser]
    test: Rule | None
    pace: float
    #: The digest of the document's data: the same whatever its comments and spacing are.
    digest: str

    def requests(self) -> list[Request]:
        """Every request the document can make."""
        out = [a.request for a in self.actions.values() if a.request is not None]
        out += [c.request for c in self.find.values()]
        out += [part.request for part in (self.hear, self.ticket, self.signin) if part is not None]
        out += (
            [listing.request for listing in self.inventory.lists.values()] if self.inventory else []
        )
        notes = None if self.ticket is None else self.ticket.notes
        return out + ([notes.request] if notes is not None and notes.request is not None else [])

    def rules(self, event: str) -> tuple[Rule, ...]:
        """What it does when ``event`` happens."""
        if event in self.on:
            return self.on[event]
        return self.on.get(ANY_CASE, ()) if event in CASE_EVENTS else ()
