"""A syslog line in the engine (ADR #606): the alarm it is, the line it stays, or nothing at all."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from netcorenoc.engine.operate import syslog_gate
from netcorenoc.engine.operate.engine import Engine
from netcorenoc.ingest.vocabulary import own
from netcorenoc.ingest.wire import sysline
from netcorenoc.ingest.wire.events import TrapEvent, Varbind
from netcorenoc.store import Store
from netcorenoc.store.upkeep.retention import PruneCursor

LINK_DOWN = "1.3.6.1.6.3.1.1.5.3"
T0 = 1_800_000_000.0
DOWN = b"<187>1: Dec 28 10:00:00: %LINK-3-UPDOWN: Interface Gi0/1, changed state to down"


class Env:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.engine = Engine(store, asyncio.Queue())

    async def allow(self, broker_id: int = 1, **settings: Any) -> None:
        text = json.dumps({"on": True, "level": 5, "per_s": 100, **settings})
        async with self.store.lock:
            await self.store.set_meta(syslog_gate.meta_key(broker_id), text)
            await self.store.commit()
            await self.engine.lanes.syslog.load(self.store, self.engine.lanes.routing)

    async def hear(self, *datagrams: bytes, device: str = "10.0.0.1", ts: float = T0) -> None:
        assert await self.engine._commit_batch([sysline.read(device, d, ts) for d in datagrams])

    async def take(self, *traps: TrapEvent) -> None:
        assert await self.engine._commit_batch(list(traps))

    async def said(self) -> str:
        """What the last alarm carries."""
        cur = await self.store.conn.execute(
            "SELECT varbinds::text FROM alarm ORDER BY last_seen DESC LIMIT 1"
        )
        row = await cur.fetchone()
        assert row is not None
        return str(row[0])

    async def alarms(self) -> list[dict[str, Any]]:
        cur = await self.store.conn.execute(
            "SELECT n.ip, c.oid, a.instance, a.status, a.count FROM alarm a "
            "JOIN alarm_class c ON c.id = a.class_id JOIN ne n ON n.id = a.ne_id ORDER BY a.id"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def lines(self) -> list[dict[str, Any]]:
        async with self.store.lock:
            return await self.store.syslog_recent(1)


@pytest.fixture
async def env(store: Store) -> Env:
    env = Env(store)
    await env.engine.start()
    return env


async def test_a_line_is_the_alarm_the_trap_would_have_been(env: Env) -> None:
    await env.allow()
    await env.hear(DOWN)
    (alarm,) = await env.alarms()
    assert alarm == {
        "ip": "10.0.0.1",
        "oid": LINK_DOWN,
        "instance": "Gi0/1",
        "status": "active",
        "count": 1,
    }
    assert await env.lines() == [], "an alarm is not kept twice"
    await env.hear(DOWN.replace(b"to down", b"to up"), ts=T0 + 60)
    assert [a["status"] for a in await env.alarms()] == ["cleared"]


async def test_a_broker_that_takes_none_keeps_nothing(env: Env) -> None:
    await env.hear(DOWN, b"<189>1: %SYS-5-CONFIG_I: Configured from console by vty0")
    assert await env.alarms() == [] and await env.lines() == []
    cur = await env.store.conn.execute("SELECT count(*) FROM ne")
    row = await cur.fetchone()
    assert row is not None and row[0] == 0, "and learns no element from it"


async def test_a_line_nobody_has_a_message_for_is_kept_once_and_counted(env: Env) -> None:
    await env.allow()
    said = b"<188>9: Dec 28 10:00:00: %PLATFORM-4-ELEMENT_WARNING: 1/RP/0: Used Memory value 91%"
    await env.hear(said, said, said)
    (line,) = await env.lines()
    assert line["n"] == 3 and line["severity"] == 4
    assert line["text"].startswith("%PLATFORM-4-ELEMENT_WARNING")
    assert await env.alarms() == []


async def test_a_password_typed_at_a_device_is_never_kept(env: Env) -> None:
    await env.allow()
    await env.hear(
        b"<189>8: %PARSER-5-CFGLOG_LOGGEDCMD: User:noc logged command:"
        b"username backup password 0 Tr0ub4dor"
    )
    (line,) = await env.lines()
    assert "Tr0ub4dor" not in line["text"] and "username backup" in line["text"]


async def test_an_admins_own_message_raises_and_clears_its_own_alarm(env: Env) -> None:
    await env.allow(
        messages=[
            {
                "id": 7,
                "name": "Fan failed",
                "severity": "minor",
                "raise": ["Fan tray {slot} has failed"],
                "clear": ["Fan tray {slot} is ok"],
            }
        ]
    )
    await env.hear(b"<187>chassisd[12]: Fan tray 2 has failed (rpm 0)")
    (alarm,) = await env.alarms()
    assert (alarm["oid"], alarm["instance"]) == (f"{own.SYSLOG}.2.7", "2")
    await env.hear(b"<189>chassisd[12]: Fan tray 2 is ok", ts=T0 + 5)
    assert [a["status"] for a in await env.alarms()] == ["cleared"], "from its first clear"


async def test_the_socket_is_told_each_brokers_policy(env: Env) -> None:
    async with env.store.lock:
        await env.store.conn.execute(
            "INSERT INTO broker (id, name, slug, organization_id, intake, udp_port, networks, "
            "created_at, created_by, updated_at, updated_by) VALUES "
            "(2, 'North', 'north', 1, 'port', 1163, '', now(), 'a', now(), 'a'), "
            "(3, 'East', 'east', 1, 'cidr', NULL, '10.9.0.0/16', now(), 'a', now(), 'a')"
        )
        await env.store.commit()
        await env.engine.lanes.refresh(env.store)
    await env.allow(2, level=3)
    edge = env.engine.lanes.syslog.edge
    assert edge["default"] == [1, False, 5, 100.0]
    assert edge["ports"] == {"1163": [2, True, 3, 100.0]}
    assert edge["nets"] == [["10.9.0.0/16", [3, False, 5, 100.0]]]
    assert json.loads(json.dumps(edge)) == edge, "it crosses a pipe"


async def test_the_oldest_lines_go_first(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    await env.allow()
    for n in range(5):
        await env.hear(b"<188>app: event number %d" % n, ts=T0 + n)
    monkeypatch.setattr("netcorenoc.store.network.syslog.MAX_ROWS", 2)
    async with env.store.lock:
        cursor, gone = PruneCursor(), 0
        while not cursor.done:
            gone += (await env.store.prune_batch(-1.0, cursor)).get("syslog_most", 0)
        assert gone == 3
        await env.store.commit()
    assert [line["text"] for line in await env.lines()] == ["event number 4", "event number 3"]


# -- one port, one alarm, whoever tells it (ADR #615) --------------------------------------------

LINK_UP = "1.3.6.1.6.3.1.1.5.4"
IF_ROW, IF_NAME = "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1.1"
GONE = DOWN.replace(b"to down", b"to up")


def trap(
    word: str, name: str = "", index: str = "501", ts: float = T0, alias: str = ""
) -> TrapEvent:
    bound = [Varbind(oid=f"{IF_ROW}.1.{index}", kind="Integer32", value=index)]
    if name:
        bound.append(Varbind(oid=f"{IF_NAME}.{index}", kind="OctetString", value=name))
    if alias:
        oid = f"1.3.6.1.2.1.31.1.1.1.18.{index}"
        bound.append(Varbind(oid=oid, kind="OctetString", value=alias))
    oid = {"down": LINK_DOWN, "up": LINK_UP}[word]
    return TrapEvent(device="10.0.0.1", trap_oid=oid, instance=index, ts=ts, varbinds=bound)


@pytest.mark.parametrize("last", ["the line", "the trap"])
async def test_a_trap_joins_the_alarm_its_line_raised_and_either_recovery_ends_it(
    env: Env, last: str
) -> None:
    await env.allow()
    await env.hear(DOWN)
    await env.take(trap("down", "Gi0/1", ts=T0 + 1, alias="CID-1 to QATAR"))
    (alarm,) = await env.alarms()
    assert (alarm["instance"], alarm["status"], alarm["count"]) == ("Gi0/1", "active", 2)
    said = await env.said()
    assert "CID-1 to QATAR" in said and "%LINK-3-UPDOWN" in said, "what each of them told"
    if last == "the line":
        await env.hear(GONE, ts=T0 + 9)
    else:
        await env.take(trap("up", ts=T0 + 9))  # which says no name: the alarm knows its number
    assert [a["status"] for a in await env.alarms()] == ["cleared"]
    # The number is known from now on: the next fault is kept under it, whoever tells it first.
    await env.hear(DOWN, ts=T0 + 100)
    assert [(a["instance"], a["status"]) for a in await env.alarms()] == [
        ("Gi0/1", "cleared"),
        ("501", "active"),
    ]


async def test_a_line_of_a_port_whose_number_is_known_is_its_traps_alarm(env: Env) -> None:
    """The first fault taught the number: from then on the line comes first and changes nothing."""
    await env.allow()
    await env.take(trap("down", "Gi0/1"), trap("up", ts=T0 + 5))
    await env.hear(DOWN, ts=T0 + 60)
    (alarm,) = await env.alarms()
    assert (alarm["instance"], alarm["status"]) == ("501", "active")
    assert f"{IF_NAME}.501" in await env.said(), "it is still called by its name"
    await env.hear(GONE, ts=T0 + 70)
    assert [a["status"] for a in await env.alarms()] == ["cleared"]


async def test_the_long_name_in_the_log_is_the_short_one_of_the_table(env: Env) -> None:
    await env.allow()
    await env.take(trap("down", "Gi0/1"), trap("down", "Te0/1", index="502"))
    long = DOWN.replace(b"Gi0/1", b"GigabitEthernet0/1")
    await env.hear(long, ts=T0 + 1)
    assert [(a["instance"], a["count"]) for a in await env.alarms()] == [("501", 2), ("502", 1)]
    await env.hear(DOWN.replace(b"Gi0/1", b"FastEthernet0/1"), ts=T0 + 2)
    assert [a["instance"] for a in await env.alarms()][2:] == ["FastEthernet0/1"], "another port"


async def test_two_ports_of_two_devices_never_share_an_alarm(env: Env) -> None:
    await env.allow()
    await env.take(trap("down", "Gi0/1"))
    await env.hear(DOWN, device="10.0.0.2")
    assert [(a["ip"], a["instance"]) for a in await env.alarms()] == [
        ("10.0.0.1", "501"),
        ("10.0.0.2", "Gi0/1"),
    ]


async def test_a_neighbour_that_is_back_ends_its_alarm_the_first_time(env: Env) -> None:
    """OSPF has one notification for both: its state says which (RFC 4750)."""

    def neighbour(state: str, ts: float) -> TrapEvent:
        row = "1.3.6.1.2.1.14.10.1"
        return TrapEvent(
            device="10.0.0.1",
            trap_oid="1.3.6.1.2.1.14.16.2.2",
            instance="10.255.1.2.0",
            ts=ts,
            varbinds=[Varbind(oid=f"{row}.6.10.255.1.2.0", kind="Integer32", value=state)],
        )

    await env.take(neighbour("1", T0))
    await env.take(neighbour("5", T0 + 30))
    assert [a["status"] for a in await env.alarms()] == ["active"], "on its way is not back"
    await env.take(neighbour("8", T0 + 40))
    assert [a["status"] for a in await env.alarms()] == ["cleared"]
