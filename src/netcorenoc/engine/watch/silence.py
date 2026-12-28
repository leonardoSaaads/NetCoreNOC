"""An element that stops answering raises an alarm, with no trap to say so (ADR #605).

One turn: ask every element of the brokers that are due (`echo.sweep`), judge the answers
(`reach.judge`), and say what changed. The elements behind a remote proxy are asked **by the
proxy**, which reports here (:meth:`Watch.heard`): this appliance often cannot reach them, and a
silence seen from the wrong side of a firewall would be a false one. A proxy that stops calling
reports nothing, so nothing is judged — its own silence is the broker's page's to show.

**The alarm is an ordinary one.** It goes on the engine's queue as a trap does, so planned
maintenance suppresses it, the correlation joins it to what else is happening, and it becomes a
case. Two things make that safe without a second spool: the state is in `ne_reach`, and an alarm is
sent again at the next turn until the database shows it — a crash in between costs one turn.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.watch import reach
from netcorenoc.engine.watch.reach import Element, Policy
from netcorenoc.ingest.vocabulary import own
from netcorenoc.ingest.wire import echo
from netcorenoc.ingest.wire.events import TrapEvent, Varbind

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.store import Store

__all__ = ["LOOK_S", "Watch", "event"]

log = logging.getLogger("netcorenoc")

LOOK_S = 5.0
#: How often the elements and the settings are read again; at once when somebody changes them.
LOAD_S = 30.0
#: The most addresses one proxy is given: its answers are one request of at most 1 MiB.
HOSTS = 20_000
#: `answered_at` is written when it is this old: every turn would write every element every minute.
SAVE_S = 300.0
#: An alarm the database does not show after so many sends is held back by a maintenance window.
SENDS = 3
#: And what was sent this long ago should be in the database by now.
RESEND_S = 30.0

Sweeper = Callable[[Mapping[str, str]], echo.Sweep]


def event(
    element: Element, now: float, beside: str | None = None, note: str | None = None
) -> TrapEvent:
    """The alarm of an element that is silent, or its recovery when it is not."""
    silent = element.silent_since is not None
    said = [Varbind(oid=own.SEVERITY, kind="own", value="critical" if silent else "cleared")]
    if silent:
        since = time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(element.silent_since))
        said.append(Varbind(oid=own.SILENT_SINCE, kind="own", value=since))
    if beside:
        said.append(Varbind(oid=own.SILENT_WITH, kind="own", value=beside))
    if note:
        said.append(Varbind(oid=own.MESSAGE, kind="own", value=note))
    return TrapEvent(
        device=element.ip,
        trap_oid=own.SILENT if silent else f"{own.SILENT}.0",
        ts=now,
        varbinds=said,
        broker=element.broker_id,
        own=True,
    )


class Watch:
    """Every element's state in memory, and the loop that keeps it true."""

    def __init__(
        self,
        store: Store,
        say: Callable[[TrapEvent], Awaitable[None]],
        sweep: Sweeper = echo.sweep,
    ) -> None:
        self.store, self.say, self.sweep = store, say, sweep
        self.elements: dict[int, Element] = {}
        self.policies: dict[int, Policy] = {}
        self.direct: frozenset[int] = frozenset()  # the brokers this appliance asks itself
        self.turned: dict[int, float] = {}  # when each of those was last asked
        self.patience = echo.Patience()
        self.loaded_at = 0.0
        self.links: list[tuple[int, int]] = []
        self.lists: dict[int, tuple[str, dict[str, Any]]] = {}  # each proxy's, with its revision
        self.reported: dict[int, float] = {}  # the last turn each proxy told of
        self.dropped: dict[int, Element] = {}  # no longer asked, with an alarm still up

    def policy(self, broker_id: int) -> Policy:
        return self.policies.get(broker_id, Policy())

    async def load(self) -> None:
        """The elements, brokers and settings as they are now; what is known of each is kept."""
        async with self.store.reading():
            rows = await self.store.reach_elements()
            brokers = await self.store.broker_routes()
            self.policies = {
                int(b["id"]): Policy.stored(await self.store.get_meta(reach.meta_key(int(b["id"]))))
                for b in brokers
            }
            self.links = await self.store.link_pairs()
        self.direct = frozenset(int(b["id"]) for b in brokers if b["intake"] != "proxy")
        kept = {}
        for row in rows:
            ne_id, broker_id, ip = int(row["ne_id"]), int(row["broker_id"]), str(row["ip"])
            if not self.policy(broker_id).on:
                continue
            element = self.elements.get(ne_id)
            if element is None or element.broker_id != broker_id:
                element = Element(ne_id, broker_id, ip, saved_at=row["answered_at"] or 0.0)
                for name in ("via", "latency_ms", "answered_at", "silent_since", "said"):
                    setattr(element, name, row[name])
            kept[ne_id] = element
        self.elements = kept
        self.dropped = {n: e for n, e in self.dropped.items() if n not in kept}
        self.lists = {
            int(b["id"]): self._list(int(b["id"])) for b in brokers if b["intake"] == "proxy"
        }
        self.loaded_at = time.monotonic()

    def _list(self, broker_id: int) -> tuple[str, dict[str, Any]]:
        policy = self.policy(broker_id)
        hosts = {e.ip: e.via for e in self.of(broker_id)[:HOSTS]}
        asked = {"every_s": policy.every_s, "hosts": hosts}
        return hashlib.sha256(json.dumps(asked).encode()).hexdigest()[:16], asked

    def stale(self) -> None:
        """Somebody changed a setting: the next turn reads it."""
        self.loaded_at = 0.0

    def of(self, broker_id: int) -> list[Element]:
        return [e for e in self.elements.values() if e.broker_id == broker_id]

    def asked(self, broker_id: int) -> tuple[str, dict[str, Any]]:
        """What a broker's proxy is to ask and how often, with its revision: a proxy that has this
        revision is not sent the list again."""
        return self.lists.get(broker_id, ("", {}))

    async def told(
        self, broker_id: int, answers: echo.Answers, silent: list[str], turn: float
    ) -> None:
        """One turn of a broker's proxy: who answered it and who did not. The same turn told twice
        counts once, and an element it was not given to ask is neither."""
        if self.reported.get(broker_id) == turn or not self.policy(broker_id).on:
            return
        self.reported[broker_id] = turn
        known = {e.ip for e in self.of(broker_id)}
        now = time.time()
        unasked = frozenset(known - set(answers) - set(silent))
        await self._judge(broker_id, echo.Sweep(answers, unasked), now)
        await self.settle(now)

    async def turn(self, now: float) -> None:
        """Ask the brokers that are due, and say what changed."""
        if not self.loaded_at or time.monotonic() - self.loaded_at >= LOAD_S:
            await self.load()
        due = [
            b
            for b in sorted(self.direct)
            if now - self.turned.get(b, 0.0) >= self.policy(b).every_s and self.of(b)
        ]
        asking: dict[str, str] = {}
        twice: set[str] = set()  # one address in two networks: an answer would not say whose
        for broker_id in self.direct:
            for element in self.of(broker_id):
                if element.ip in asking:
                    twice.add(element.ip)
                asking[element.ip] = element.via
        wanted = {
            e.ip for b in due for e in self.of(b) if e.via or self.patience.due(e.ip, now)
        } - twice
        if wanted:
            answers = await asyncio.to_thread(self.sweep, {ip: asking[ip] for ip in wanted})
            unasked = answers.unasked | (set(asking) - wanted)
            answers = echo.Sweep(answers.answers, frozenset(unasked))
            for broker_id in due:
                self.turned[broker_id] = now
                await self._judge(broker_id, answers, now)
        await self.settle(now)

    async def _judge(self, broker_id: int, answers: echo.Sweep, now: float) -> None:
        elements = self.of(broker_id)
        before = {e.ne_id: (e.via, e.silent_since) for e in elements}
        verdict = reach.judge(elements, answers, now, self.policy(broker_id))
        changed = [
            e
            for e in elements
            if before[e.ne_id] != (e.via, e.silent_since)
            or (e.answered_at or 0.0) - e.saved_at >= SAVE_S
        ]
        if verdict.silent:
            silent = {n: e for n, e in self.elements.items() if e.silent_since is not None}
            beside = reach.together(verdict.silent, silent, self.links)
            for element in verdict.silent:
                await self._send(element, now, beside.get(element.ne_id))
        for element in verdict.back:
            await self._send(element, now)
        await self._save(changed)

    async def _send(
        self, element: Element, now: float, beside: str | None = None, note: str | None = None
    ) -> None:
        element.sent, element.sent_at = element.sent + 1, now
        self.store.not_heard(element.ne_id, element.broker_id, element.ip, now)
        await self.say(event(element, now, beside, note))

    async def _save(self, elements: list[Element]) -> None:
        if not elements:
            return
        async with self.store.lock:
            await self.store.reach_save(
                (e.ne_id, e.via, e.latency_ms, e.answered_at, e.silent_since, e.said)
                for e in elements
            )
            await self.store.commit()
        for element in elements:
            element.saved_at = element.answered_at or 0.0

    async def settle(self, now: float) -> None:
        """Send again what the database does not show yet: a silent element without its alarm, and
        an alarm of one that answers."""
        async with self.store.reading():
            up = await self.store.alarmed_elements(own.SILENT)
        for ne_id in set(up) - set(self.elements):  # nobody asks it any more: its alarm would stay
            element = self.dropped.setdefault(ne_id, Element(ne_id, *up[ne_id]))
            if self._again(element, now):
                await self._send(element, now, note="no longer watched")
        shown = []
        for element in self.elements.values():
            silent = element.silent_since is not None
            if silent and element.said:
                continue
            if silent == (element.ne_id in up):
                if silent:
                    element.said = True
                    shown.append(element)
            elif element.via and self._again(element, now):
                await self._send(element, now)
        await self._save(shown)

    @staticmethod
    def _again(element: Element, now: float) -> bool:
        return element.sent < SENDS and now - element.sent_at >= RESEND_S

    async def loop(self) -> None:
        """The supervised loop (`runner.py`)."""
        while True:
            await self.turn(time.time())
            await asyncio.sleep(LOOK_S)
