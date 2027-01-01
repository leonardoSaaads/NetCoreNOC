"""Reading the ports that circuits pass, every minute, through their broker (ADR #614).

A trap says that a port went down, when it arrives. A customer asks whether the circuit is well
now, and since when. So the ports that the circuits' own paths name are read: whether each is up,
what passes there, its errors, and the light it receives. **Which ports** is the NOC's to say, and
this module is told (`wanted`); **reading them** is the broker's, with its own access, and only
where both sides agreed to it (ADR #613).

**A port found down is an ordinary alarm.** Two readings in a row, and no alarm of that port yet:
the same `linkDown` the device should have sent is raised, on the same instance, so that a trap
which comes late joins it instead of making another. It says that it was read. And a port read up
twice, after its last trap said that it was down, is up: the recovery that was lost is said too.
A port that somebody switched off is no fault, and raises nothing.

So the ports **in alarm** are read too, whoever passes them: a recovery that was lost would leave a
circuit affected for good, whether a trap or a syslog line told of the fault (ADR #615). That is
the broker's own business, with its own access, and asks nobody: the NOC sees the alarm end, and
not the port.

**A device that just spoke of a port is looked at again within seconds**, so that a circuit that is
repaired says so then, and not a minute later. That look only shows: a device may still answer what
it knew before, so an alarm is raised or ended by the readings of the minute alone.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.watch import interfaces, optics
from netcorenoc.engine.watch.reader import Job, Reader
from netcorenoc.ingest.vocabulary import own
from netcorenoc.ingest.wire.events import TrapEvent, Varbind
from netcorenoc.ingest.wire.reading import Reading
from netcorenoc.store.network.ports import BY_INDEX

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.store import Store

__all__ = ["EVERY_S", "LINK_DOWN", "LINK_UP", "Ports"]

log = logging.getLogger("netcorenoc")

EVERY_S = 60.0
#: How soon after a device spoke of a port its ports are looked at.
GLANCE_S = 3.0
#: How often the circuits' paths are looked at again, and at once when somebody changes one.
MARK_S = 300.0
#: How often a device is asked again which interface each port is, and where its power is read; and
#: a port it did not have, sooner.
FIND_S, FIND_AGAIN_S = 6 * 3600.0, 1800.0
SAMPLE_S = 300.0
#: The ports in alarm that are read, the newest: an outage is thousands at once.
MOST_IN_ALARM = 500
#: The longest a turn waits for a proxy: it calls every ten seconds, and reads for a few.
ROUND_S = 50.0
#: Readings in a row that say a port is down before it is an alarm.
DOWNS = 2
#: As in `silence.py`: an alarm the database does not show after so many sends is held back.
SENDS, RESEND_S = 3, 45.0

LINK_DOWN, LINK_UP = "1.3.6.1.6.3.1.1.5.3", "1.3.6.1.6.3.1.1.5.4"
_IF_ROW, _IF_ALIAS = "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1.18"
NOT_THERE = "the device has no port by that name"

Wanted = Callable[[], Awaitable[Mapping[int, Collection[str]]]]


@dataclass
class _Before:
    """The counters as the turn before read them."""

    at: float
    counts: interfaces.Counts


def rates(
    counts: interfaces.Counts, at: float, before: _Before | None
) -> tuple[float | None, float | None, float | None]:
    """Bits in and out, and errors, a second. Nothing on the first turn, after the device started
    again, or when a counter went round: a rate its port cannot carry is none."""
    if before is None or at <= before.at:
        return None, None, None
    took, was = at - before.at, before.counts

    def rate(now: int | None, then: int | None, most: float | None) -> float | None:
        if now is None or then is None or now < then:
            return None
        each = (now - then) / took
        return None if most and each > 1.05 * most else each

    bytes_s = counts.speed_bps / 8 if counts.speed_bps else None
    received = rate(counts.octets_in, was.octets_in, bytes_s)
    sent = rate(counts.octets_out, was.octets_out, bytes_s)
    return (
        None if received is None else 8 * received,
        None if sent is None else 8 * sent,
        rate(counts.errors, was.errors, None),
    )


def event(
    row: Mapping[str, Any], down: bool, now: float, note: str, instance: str = ""
) -> TrapEvent:
    """What the device should have said of this port. ``instance``: the alarm it is about, where
    that is not the port's number."""
    index = str(row["if_index"])
    bound = [("1", index), ("7", "1"), ("8", "2" if down else "1"), ("2", str(row["name"]))]
    said = [Varbind(oid=f"{_IF_ROW}.{c}.{index}", kind="own", value=v) for c, v in bound if v]
    if row.get("alias"):
        said.append(Varbind(oid=f"{_IF_ALIAS}.{index}", kind="own", value=str(row["alias"])))
    said.append(Varbind(oid=own.MESSAGE, kind="own", value=note))
    return TrapEvent(
        device=str(row["ip"]),
        trap_oid=LINK_DOWN if down else LINK_UP,
        instance=instance or index,
        ts=now,
        varbinds=said,
        broker=int(row["broker_id"]),
        own=True,
    )


class Ports:
    """The ports under watch, and the loop that reads them."""

    def __init__(
        self,
        store: Store,
        reader: Reader,
        say: Callable[[TrapEvent], Awaitable[None]],
        wanted: Wanted,
        spoke: Callable[[], Collection[int]] = tuple,
    ) -> None:
        self.store, self.reader, self.say, self.wanted = store, reader, say, wanted
        self.spoke = spoke  # the elements that said something of a port since this was last asked
        self.marked_at = self.sampled_at = 0.0
        self.before: dict[int, _Before] = {}  # each port on the turn before, not on a glance
        self.sent: dict[tuple[int, str], tuple[bool, int, float]] = {}

    def stale(self) -> None:
        """A circuit's path or a broker's share changed: the next turn looks again."""
        self.marked_at = 0.0

    async def turn(self, now: float) -> None:
        if now - self.marked_at >= MARK_S:
            wanted = {ne_id: set(ports) for ne_id, ports in (await self.wanted()).items()}
            async with self.store.reading():
                alarmed = await self.store.ports_in_alarm(LINK_DOWN, own.MESSAGE, MOST_IN_ALARM)
            for ne_id, port in alarmed:
                wanted.setdefault(ne_id, set()).add(port)
            async with self.store.lock:
                await self.store.watch_ports(wanted)
                await self.store.commit()
            self.marked_at = now
        async with self.store.reading():
            rows = await self.store.ports_watched()
        self.before = {r["id"]: self.before[r["id"]] for r in rows if r["id"] in self.before}
        await self._read(rows)
        now = max(now, time.time())
        async with self.store.lock:
            await self.store.ports_read(rows)
            if now - self.sampled_at >= SAMPLE_S:
                read = [
                    r["id"]
                    for r in rows
                    if not str(r["port"]).startswith(BY_INDEX)
                    and r["read_at"]
                    and now - r["read_at"] < 2 * EVERY_S
                ]
                await self.store.ports_sampled(read, now)
                self.sampled_at = now
            await self.store.commit()
        await self._tell(rows, now)

    async def glance(self, elements: Collection[int]) -> None:
        """How the ports of these elements are now: kept and shown, and no alarm comes of it."""
        async with self.store.reading():
            rows = [r for r in await self.store.ports_watched() if int(r["ne_id"]) in elements]
        if rows:
            await self._read(rows, glance=True)
            async with self.store.lock:
                await self.store.ports_read(rows)
                await self.store.commit()

    # -- reading ----------------------------------------------------------------------------------

    async def _read(self, rows: Collection[dict[str, Any]], *, glance: bool = False) -> None:
        """Every broker's, at once."""
        brokers: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            brokers[int(row["broker_id"])].append(row)
        await asyncio.gather(*(self._broker(of, glance) for of in brokers.values()))

    async def _broker(self, rows: list[dict[str, Any]], glance: bool) -> None:
        """Read one broker's: which interface each is, where that is not known, then all of them."""
        broker = {"id": rows[0]["broker_id"], "intake": rows[0]["intake"]}
        now, devices = time.time(), defaultdict(list)
        for row in rows:
            if row["silent"] or not row["readable"]:
                row["said"] = "it does not answer" if row["silent"] else "the broker has no access"
            else:
                devices[int(row["ne_id"])].append(row)
        lost = {n: of for n, of in devices.items() if any(self._to_find(r, now) for r in of)}
        if lost:
            await self._find(broker, lost)
        found = {n: [r for r in of if r["if_index"] is not None] for n, of in devices.items()}
        jobs = {
            n: Job(
                str(of[0]["ip"]),
                get=[
                    oid
                    for r in of
                    for oid in (*interfaces.asked(r["if_index"]), *optics.look(r["objects"]))
                ],
            )
            for n, of in found.items()
            if of
        }
        came = await self.reader.read(broker, jobs.values(), within=ROUND_S)
        now = time.time()
        for ne_id, job in jobs.items():
            for row in found[ne_id]:
                self._understand(row, came[job.id], now, glance)

    @staticmethod
    def _to_find(row: Mapping[str, Any], now: float) -> bool:
        every = FIND_S if row["if_index"] is not None else FIND_AGAIN_S
        return row["found_at"] is None or now - float(row["found_at"]) >= every

    async def _find(
        self, broker: Mapping[str, Any], devices: Mapping[int, list[dict[str, Any]]]
    ) -> None:
        """Ask each device for its interfaces, then for what tells where each one's power is."""
        first = {
            n: Job(str(of[0]["ip"]), get=(optics.SYS_OBJECT_ID,), walk=interfaces.NAMES)
            for n, of in devices.items()
        }
        came = await self.reader.read(broker, first.values(), within=ROUND_S)
        values = {n: came[job.id] for n, job in first.items() if not came[job.id].error}
        more = {
            n: Job(str(devices[n][0]["ip"]), walk=roots)
            for n, reading in values.items()
            if (roots := optics.roots(reading.values))
        }
        light = await self.reader.read(broker, more.values(), within=ROUND_S) if more else {}
        now = time.time()
        for ne_id, of in devices.items():
            if ne_id not in values:
                for row in of:
                    row["said"] = came[first[ne_id].id].error[:200]
                continue
            told = dict(values[ne_id].values)
            if ne_id in more:
                told |= light[more[ne_id].id].values
            await asyncio.to_thread(_found, of, told, now)

    def _understand(self, row: dict[str, Any], reading: Reading, now: float, glance: bool) -> None:
        """One port as this turn, or a glance between two, read it."""
        if reading.error:
            row["said"] = reading.error[:200]
            self.before.pop(row["id"], None)
            return
        counts = interfaces.read(reading.values, int(row["if_index"]))
        if not counts.state:
            row["said"], row["found_at"] = "the device does not say how the port is", None
            return
        before = self.before.get(row["id"])
        if counts.state != row["state"]:
            row["state"], row["since"] = counts.state, now
        if not glance:
            row["read_before"] = before.at if before else None
            row["downs"] = min(row["downs"] + 1, 1000) if counts.state == "down" else 0
            row["in_bps"], row["out_bps"], row["errors_s"] = rates(counts, now, before)
            self.before[row["id"]] = _Before(now, counts)
        row["rx_dbm"] = optics.power(reading.values, row["objects"], "rx")
        row["tx_dbm"] = optics.power(reading.values, row["objects"], "tx")
        row["speed_bps"], row["read_at"], row["said"] = counts.speed_bps, now, ""

    # -- the alarms -------------------------------------------------------------------------------

    async def _tell(self, rows: list[dict[str, Any]], now: float) -> None:
        """Say what no trap said: a port down twice in a row without an alarm, and an alarm of a
        port that has been up since; and end our own of the ports nobody watches any more."""
        async with self.store.reading():
            alarms = await self.store.port_alarms(LINK_DOWN, own.MESSAGE)
        rows = [row for row in rows if row["if_index"] is not None]
        watched = {place: row for row in rows for place in _places(row)}
        said = {(int(a["ne_id"]), str(a["instance"]).casefold()) for a in alarms}
        places = set()
        for row in {(row["ne_id"], row["if_index"]): row for row in rows}.values():
            place = (int(row["ne_id"]), str(row["if_index"]))
            places.add(place)
            down = row["state"] == "down" and row["downs"] >= DOWNS and _fresh(row, now)
            if down and said.isdisjoint(_places(row)):
                await self._say(place, event(row, True, now, "read by the broker"))
        for alarm in alarms:
            place = (int(alarm["ne_id"]), str(alarm["instance"]))
            places.add(place)
            port = watched.get((place[0], place[1].casefold()))
            if port is None and alarm["ours"]:
                gone = {**alarm, "if_index": place[1], "name": "", "alias": ""}
                await self._say(place, event(gone, False, now, "no longer watched"))
            elif port is not None and _fresh(port, now) and self._is_over(port, alarm):
                await self._say(place, event(port, False, now, "read by the broker", place[1]))
        self.sent = {p: s for p, s in self.sent.items() if p in places}

    @staticmethod
    def _is_over(row: Mapping[str, Any], alarm: Mapping[str, Any]) -> bool:
        """Up on this turn and on the one before, both after the alarm last spoke; or switched off,
        when the alarm is ours: that is no fault."""
        if row["state"] == "off":
            return bool(alarm["ours"])
        read_before = row.get("read_before") or 0.0
        return row["state"] == "up" and max(row["since"] or 0.0, alarm["last_seen"]) <= read_before

    async def _say(self, place: tuple[int, str], alarm: TrapEvent) -> None:
        down = alarm.trap_oid == LINK_DOWN
        was, times, at = self.sent.get(place, (not down, 0, 0.0))
        if was == down and (times >= SENDS or alarm.ts - at < RESEND_S):
            return
        self.sent[place] = (down, times + 1 if was == down else 1, alarm.ts)
        self.store.not_heard(place[0], alarm.broker, alarm.device, alarm.ts)
        await self.say(alarm)

    async def loop(self) -> None:
        """The supervised loop (`runner.py`)."""
        while True:
            started = time.monotonic()
            await self.turn(time.time())
            until = max(started + EVERY_S, time.monotonic() + 5.0)
            while (left := until - time.monotonic()) > 0:
                await asyncio.sleep(min(GLANCE_S, left))
                if spoke := self.spoke():
                    await self.glance(spoke)


def _fresh(row: Mapping[str, Any], now: float) -> bool:
    """Read on this turn."""
    return bool(row["read_at"]) and now - row["read_at"] < EVERY_S


def _places(row: Mapping[str, Any]) -> set[tuple[int, str]]:
    """What an alarm of this port may be kept under: its number, or its name as a line writes it."""
    called = (str(row["if_index"]), str(row["name"]), str(row["port"]).removeprefix(BY_INDEX))
    return {(int(row["ne_id"]), name.casefold()) for name in called if name}


def _found(rows: list[dict[str, Any]], values: Mapping[str, Any], now: float) -> None:
    """Which interface each of a device's ports is, and where its power is read."""
    every = interfaces.named(values)
    for row in rows:
        row["found_at"] = now
        port = interfaces.find(str(row["port"]), every)
        if port is None:
            row |= {"if_index": None, "name": "", "alias": "", "objects": {}, "said": NOT_THERE}
            continue
        row |= {
            "if_index": port.index,
            "name": port.name or port.descr,
            "alias": port.alias,
            "objects": optics.objects(values, port),
        }
