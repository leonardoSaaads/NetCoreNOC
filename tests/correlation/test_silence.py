"""ADR #605 — an element that is switched off raises an alarm, with no trap to say so.

* only one that has answered can fall silent, after as many lost answers in a row as its broker
  says — twice as many when nobody answers at once;
* the alarm is an ordinary one: a situation, a clear when it answers again, held by a maintenance
  window, sent again until the database shows it, and a restart does not raise it twice;
* its element's last trap does not move: nothing was heard from it;
* elements that stop together are one situation, named after the one that explains the others;
* the elements of a proxy's broker are judged only by what their proxy asked.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from typing import Any

import pytest

from netcorenoc.engine.watch import reach
from netcorenoc.engine.watch.reach import Element, Policy
from netcorenoc.engine.watch.silence import SENDS, Watch
from netcorenoc.ingest.vocabulary import known_oids, own
from netcorenoc.ingest.wire.echo import Sweep
from netcorenoc.main import Engine
from netcorenoc.store import Store

import util

HEARD = {"10.0.0.1": (1.0, "icmp"), "10.0.0.2": (2.0, "icmp")}


def _elements(count: int, via: str = "icmp") -> list[Element]:
    return [Element(n, 1, f"10.0.0.{n}", via=via, answered_at=100.0) for n in range(1, count + 1)]


# -- the decision ---------------------------------------------------------------------------------


def test_silence_takes_as_many_lost_answers_as_the_broker_says() -> None:
    elements = _elements(2)
    policy = Policy(after=3)
    for turn in range(2):
        verdict = reach.judge(elements, Sweep({"10.0.0.2": (1.0, "icmp")}), 160.0 + turn, policy)
        assert verdict == reach.Verdict()
    verdict = reach.judge(elements, Sweep({"10.0.0.2": (1.0, "icmp")}), 170.0, policy)
    assert [e.ne_id for e in verdict.silent] == [1]
    assert elements[0].silent_since == 100.0, "since its last answer, not since it was noticed"
    verdict = reach.judge(elements, Sweep(dict(HEARD)), 180.0, policy)
    assert [e.ne_id for e in verdict.back] == [1] and elements[0].missed == 0


def test_one_that_never_answered_is_never_silent() -> None:
    elements = _elements(1, via="")
    for turn in range(20):
        assert reach.judge(elements, Sweep({}), float(turn), Policy()) == reach.Verdict()


def test_when_nobody_answers_it_takes_twice_as_many() -> None:
    elements = _elements(3)
    said = [
        len(reach.judge(elements, Sweep({}), float(t), Policy(after=3)).silent) for t in range(6)
    ]
    assert said == [0, 0, 0, 0, 0, 3]


def test_one_that_could_not_be_asked_lost_no_answer() -> None:
    elements = _elements(2)
    for turn in range(9):
        reach.judge(elements, Sweep({}, frozenset({"10.0.0.1"})), float(turn), Policy(after=3))
    assert elements[0].silent_since is None and elements[1].silent_since is not None


def test_a_policy_this_version_cannot_read_is_the_default() -> None:
    assert Policy.stored(None) == Policy.stored("{") == Policy.stored('{"on": true}') == Policy()
    assert Policy.stored(Policy(False, 90, 5).document()) == Policy(False, 90, 5)


def test_the_silent_neighbour_of_what_still_answers_explains_the_others() -> None:
    """core(9) — 1 — 2 — 3: 1 is the one that is off, and 2 and 3 are behind it."""
    silent = {e.ne_id: e for e in _elements(3)}
    for n, element in silent.items():
        element.silent_since = 100.0 - n  # the farthest was noticed first
    links = [(1, 9), (1, 2), (2, 3)]
    assert reach.together(silent.values(), silent, links) == {2: "10.0.0.1", 3: "10.0.0.1"}


def test_without_the_wiring_three_in_the_same_turn_are_one_event() -> None:
    silent = {e.ne_id: e for e in _elements(4)}
    assert set(reach.together(silent.values(), silent, []).values()) == {"10.0.0.1"}
    two = {n: silent[n] for n in (1, 2)}
    assert reach.together(two.values(), two, []) == {}, "two may be a coincidence"


# -- through the engine ---------------------------------------------------------------------------


class Net:
    """The network: which addresses answer now, and what was asked."""

    def __init__(self, *up: str) -> None:
        self.up = set(up)
        self.asked: list[Mapping[str, str]] = []

    def sweep(self, wanted: Mapping[str, str]) -> Sweep:
        self.asked.append(dict(wanted))
        return Sweep({ip: (1.0, "icmp") for ip in wanted if ip in self.up})


class Env:
    def __init__(self, store: Store, net: Net) -> None:
        self.store, self.net = store, net
        self.queue: asyncio.Queue[Any] = asyncio.Queue()
        self.engine = Engine(store, self.queue)
        self.watch = Watch(store, self.queue.put, net.sweep)
        self.now = time.time()

    async def seen(self, *ips: str) -> None:
        """Elements become known by their traps, as they do on a network."""
        events = [util.event(ip, ts=self.now - 600) for ip in ips]
        await util.drive(self.engine, self.queue, events)

    async def turns(self, count: int = 1) -> None:
        for _ in range(count):
            self.now += 60
            self.watch.stale()
            await self.watch.turn(self.now)
            waiting = self.queue.qsize()
            if waiting:
                await util.run_engine_until(
                    self.engine, self.queue, self.engine.processed + waiting
                )

    async def alarms(self) -> list[dict[str, Any]]:
        cur = await self.store.conn.execute(
            "SELECT a.*, n.ip, c.oid FROM alarm a JOIN alarm_class c ON c.id = a.class_id "
            "JOIN ne n ON n.id = a.ne_id WHERE c.oid = ? ORDER BY a.id",
            (own.SILENT,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def reach(self, ip: str) -> dict[str, Any]:
        cur = await self.store.conn.execute(
            "SELECT r.*, n.last_seen FROM ne n JOIN ne_reach r ON r.ne_id = n.id WHERE n.ip = ?",
            (ip,),
        )
        row = await cur.fetchone()
        assert row is not None
        return dict(row)


async def test_a_device_switched_off_raises_an_alarm_and_its_return_clears_it(store: Store) -> None:
    env = Env(store, Net("10.0.0.1", "10.0.0.2"))
    await env.seen("10.0.0.1", "10.0.0.2")
    await env.turns(2)
    assert (await env.reach("10.0.0.1"))["via"] == "icmp"
    heard_at = (await env.reach("10.0.0.1"))["last_seen"]

    env.net.up.discard("10.0.0.1")
    await env.turns(2)
    assert await env.alarms() == []
    await env.turns(1)
    (alarm,) = await env.alarms()
    assert (alarm["ip"], alarm["status"]) == ("10.0.0.1", "active")
    assert alarm["severity_rank"] is not None
    cur = await store.conn.execute(
        "SELECT situation_id FROM situation_alarm WHERE alarm_id = ?", (alarm["id"],)
    )
    assert await cur.fetchone() is not None, "it is in a situation, like any alarm"
    row = await env.reach("10.0.0.1")
    assert row["last_seen"] == heard_at, "an alarm about its silence is not a word from it"

    await env.turns(3)
    assert len(await env.alarms()) == 1 and (await env.alarms())[0]["count"] == 1

    env.net.up.add("10.0.0.1")
    await env.turns(1)
    assert [a["status"] for a in await env.alarms()] == ["cleared"]
    assert (await env.reach("10.0.0.1"))["silent_since"] is None


async def test_a_restart_neither_forgets_it_nor_raises_it_again(store: Store) -> None:
    env = Env(store, Net("10.0.0.1", "10.0.0.2"))
    await env.seen("10.0.0.1", "10.0.0.2")
    await env.turns(1)
    env.net.up.discard("10.0.0.1")
    await env.turns(4)
    before = await env.alarms()
    env.watch = Watch(store, env.queue.put, env.net.sweep)  # the process came back
    await env.turns(3)
    after = await env.alarms()
    assert [(a["id"], a["count"], a["status"]) for a in after] == [
        (a["id"], a["count"], a["status"]) for a in before
    ]
    env.net.up.add("10.0.0.1")
    await env.turns(1)
    assert (await env.alarms())[0]["status"] == "cleared"


async def test_an_alarm_lost_on_the_way_is_sent_again(store: Store) -> None:
    env = Env(store, Net("10.0.0.1", "10.0.0.2"))
    await env.seen("10.0.0.1", "10.0.0.2")
    await env.turns(1)
    env.net.up.discard("10.0.0.1")
    lost: list[Any] = []

    async def drop(item: Any) -> None:
        lost.append(item)

    env.watch.say = drop
    await env.turns(6)
    assert len(lost) == SENDS, "and not for ever: a maintenance window may be holding it"
    env.watch = Watch(store, env.queue.put, env.net.sweep)
    await env.turns(1)
    assert len(await env.alarms()) == 1


async def test_a_site_that_goes_dark_is_one_situation(
    store: Store, packaged_league: object
) -> None:
    """With the model this build ships: the address each alarm names is what joins them."""
    ips = [f"10.0.0.{n}" for n in range(1, 9)]
    env = Env(store, Net(*ips, "10.0.0.99"))
    await env.engine.start()
    await env.seen(*ips, "10.0.0.99")
    cur = await store.conn.execute("SELECT max(id) FROM situation")
    row = await cur.fetchone()
    before = int(row[0]) if row else 0
    await env.turns(1)
    env.net.up = {"10.0.0.99"}
    await env.turns(3)
    alarms = await env.alarms()
    assert len(alarms) == 8
    cur = await store.conn.execute(
        "SELECT DISTINCT situation_id FROM situation_alarm sa JOIN alarm a ON a.id = sa.alarm_id "
        "JOIN alarm_class c ON c.id = a.class_id WHERE c.oid = ? AND situation_id > ?",
        (own.SILENT, before),
    )
    assert len(await cur.fetchall()) == 1


async def test_one_no_longer_watched_does_not_keep_its_alarm(store: Store) -> None:
    env = Env(store, Net("10.0.0.1", "10.0.0.2"))
    await env.seen("10.0.0.1", "10.0.0.2")
    await env.turns(1)
    env.net.up.discard("10.0.0.1")
    await env.turns(3)
    (alarm,) = await env.alarms()
    async with store.lock:
        await store.reach_watch(int(alarm["ne_id"]), False)
        await store.commit()
    await env.turns(1)
    assert (await env.alarms())[0]["status"] == "cleared"
    env.net.asked.clear()
    await env.turns(1)
    assert "10.0.0.1" not in env.net.asked[0]


async def test_the_elements_of_a_proxy_are_judged_by_what_it_asked(store: Store) -> None:
    env = Env(store, Net())
    async with store.lock:
        broker_id = await store.create_broker(
            name="Site",
            slug="site",
            organization_id=1,
            description="",
            intake="proxy",
            udp_port=None,
            networks="",
            token_hash="0" * 64,
            token_hint="0000",
            actor="t",
            now=env.now,
        )
        for ip in ("10.0.0.1", "10.0.0.2"):
            await store.ne_id(ip, env.now, broker_id)
        await store.commit()
    await env.turns(1)
    assert env.net.asked == [], "this appliance does not ask for a network it cannot reach"
    revision, asked = env.watch.asked(broker_id)
    assert set(asked["hosts"]) == {"10.0.0.1", "10.0.0.2"} and revision

    await env.watch.told(broker_id, dict(HEARD), [], 1.0)
    for turn in range(2, 9):  # it was given only one of them
        await env.watch.told(broker_id, {}, ["10.0.0.1"], float(turn))
        await env.watch.told(broker_id, {}, ["10.0.0.1"], float(turn))  # told twice: counted once
        assert (env.watch.of(broker_id)[0].silent_since is not None) == (turn >= 4)
    await env.turns(1)
    assert [a["ip"] for a in await env.alarms()] == ["10.0.0.1"]


@pytest.mark.parametrize(
    ("intake", "port", "networks"), [("cidr", None, "10.0.0.0/24"), ("port", 21620, "")]
)
async def test_the_alarm_is_the_elements_own_brokers(
    store: Store, intake: str, port: int | None, networks: str
) -> None:
    """Filed anywhere else it is another customer's alarm, on an element that does not exist; and
    it stays its own when the broker's ranges or port have changed since."""
    env = Env(store, Net("10.0.0.1"))
    broker: dict[str, Any] = {
        "name": "Site",
        "slug": "site",
        "organization_id": 1,
        "description": "",
        "intake": intake,
        "token_hash": None,
        "token_hint": "",
        "actor": "t",
        "now": env.now,
    }
    async with store.lock:
        broker_id = await store.create_broker(**broker, udp_port=port, networks=networks)
        ne_id = await store.ne_id("10.0.0.1", env.now, broker_id)
        await store.commit()
        await env.engine.lanes.refresh(store)
    await env.turns(1)
    env.net.up.clear()
    await env.turns(3)
    assert [(a["ne_id"], a["status"]) for a in await env.alarms()] == [(ne_id, "active")]
    async with store.lock:
        await store.conn.execute(
            "UPDATE broker SET networks = ? WHERE id = ?", (networks and "10.9.0.0/24", broker_id)
        )
        await store.commit()
        await env.engine.lanes.refresh(store)
    env.net.up.add("10.0.0.1")
    await env.turns(1)
    assert [(a["ne_id"], a["status"]) for a in await env.alarms()] == [(ne_id, "cleared")]


def test_its_alarm_has_a_name_a_severity_and_a_recovery() -> None:
    assert known_oids.clear_of(own.SILENT) == f"{own.SILENT}.0"
    assert known_oids.fault_of(f"{own.SILENT}.0") == own.SILENT
    assert known_oids.clear_of(f"{own.SILENT}.0") is None
