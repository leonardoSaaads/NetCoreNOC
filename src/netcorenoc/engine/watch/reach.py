"""When an element's silence is news: the decision, without a clock, a socket or a database.

Three rules, and each is there because its absence floods a control room (ADR #605):

* **Only one that has answered can fall silent.** An element behind a firewall that drops the
  question is known by its traps; that it says nothing here is how its network is built.
* **One lost answer is not silence.** It is asked again at every turn and is silent after as many
  in a row as its broker says.
* **When nobody answers at once, the way there is the likelier fault.** Then it takes twice as
  many. It is still said in the end: a site without power looks exactly the same from here.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass

from netcorenoc.ingest.wire.echo import Sweep

__all__ = ["ALL_AT_ONCE", "Element", "Policy", "Verdict", "judge", "meta_key", "together"]

#: So many elements with not one answer among them are asked twice as often before it is said.
ALL_AT_ONCE = 3
_META = "config.watch.broker."


def meta_key(broker_id: int) -> str:
    return f"{_META}{int(broker_id)}"


@dataclass(frozen=True)
class Policy:
    """How a broker's elements are asked."""

    on: bool = True
    every_s: int = 60
    after: int = 3

    @classmethod
    def stored(cls, text: str | None) -> Policy:
        """What an admin saved; the defaults for none, or for one this version cannot read."""
        try:
            said = json.loads(text or "{}")
            return cls(bool(said.get("on", True)), int(said["every_s"]), int(said["after"]))
        except ValueError, KeyError, TypeError, AttributeError:
            return cls()

    def document(self) -> str:
        return json.dumps(asdict(self))


@dataclass
class Element:
    """One element and what its answers have been."""

    ne_id: int
    broker_id: int
    ip: str
    via: str = ""
    latency_ms: float | None = None
    answered_at: float | None = None
    silent_since: float | None = None
    #: Its alarm is up (or, once it answers, down): seen in the database, not only sent.
    said: bool = False
    missed: int = 0
    #: How often the alarm was sent since the state last changed, and when last.
    sent: int = 0
    sent_at: float = 0.0
    #: `answered_at` as the database has it.
    saved_at: float = 0.0


@dataclass(frozen=True)
class Verdict:
    silent: tuple[Element, ...] = ()
    back: tuple[Element, ...] = ()


def judge(elements: Iterable[Element], heard: Sweep, now: float, policy: Policy) -> Verdict:
    """Take one turn's answers in; who has just fallen silent, and who is back."""
    listed = [e for e in elements if e.ip not in heard.unasked]
    known = [e for e in listed if e.via]
    nobody = len(known) >= ALL_AT_ONCE and not any(e.ip in heard.answers for e in known)
    needed = policy.after * (2 if nobody else 1)
    silent, back = [], []
    for element in listed:
        answer = heard.answers.get(element.ip)
        if answer is not None:
            element.latency_ms, element.via = answer
            element.answered_at, element.missed = now, 0
            if element.silent_since is not None:
                element.silent_since, element.said, element.sent = None, False, 0
                back.append(element)
        elif element.via:
            element.missed += 1
            if element.silent_since is None and element.missed >= needed:
                element.silent_since = element.answered_at or now
                element.said, element.sent, element.latency_ms = False, 0, None
                silent.append(element)
    return Verdict(tuple(silent), tuple(back))


def together(
    news: Iterable[Element], silent: Mapping[int, Element], links: Iterable[tuple[int, int]]
) -> dict[int, str]:
    """For each element that fell silent, the address of the one it fell silent with.

    Named in its alarm, so the correlation sees one event and not many: where the wiring is known,
    the silent neighbour nearest to what still answers — the one whose failure explains the
    others; where it is not, the first of three or more that stopped in the same turn.
    """
    news = list(news)
    beside: dict[int, set[int]] = {}
    edge: set[int] = set()  # silent, with a neighbour that is not
    for a, z in links:
        for one, other in ((a, z), (z, a)):
            if one in silent and other in silent:
                beside.setdefault(one, set()).add(other)
            elif one in silent:
                edge.add(one)
    out: dict[int, str] = {}
    for element in news:
        seen, front = {element.ne_id}, [element.ne_id]
        while front:
            front = [n for one in front for n in beside.get(one, ()) if n not in seen]
            seen.update(front)
        first = min(seen, key=lambda n: (n not in edge, silent[n].silent_since or 0.0, n))
        if first != element.ne_id:
            out[element.ne_id] = silent[first].ip
    by_broker: dict[int, list[Element]] = {}
    for element in news:
        by_broker.setdefault(element.broker_id, []).append(element)
    for same in by_broker.values():
        lead = min(same, key=lambda e: e.ne_id)
        if len(same) >= ALL_AT_ONCE:
            for element in same:
                if element is not lead:
                    out.setdefault(element.ne_id, lead.ip)
    return out
