"""ADR #614 — how a customer's circuit is now, from its own ports, read through the broker.

Real SNMP agents, the reading loop, the engine and the routes a person and an agent read:

* nothing is read until the broker's admin and the customer's custodian both said so;
* a port that goes down without a trap is an alarm like the trap's, once, and the circuit says so;
* a trap that arrives too joins it, and the port coming back ends it, whoever said it was down;
* a port somebody switched off is no alarm, and the circuit is still down;
* traffic, errors and light are what the counters say, and none is made up;
* **a circuit's ports are its customer's**: neither read nor shown for anybody else.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest

from netcorenoc.engine.noc import circuitlive
from netcorenoc.engine.watch import ports as watching
from netcorenoc.engine.watch.interfaces import Counts
from netcorenoc.engine.watch.ports import LINK_DOWN, LINK_UP, Ports
from netcorenoc.engine.watch.reader import Reader
from netcorenoc.ingest.wire import sysline
from netcorenoc.ingest.wire.events import Varbind
from netcorenoc.store import Store

import authutil
import snmpagent
import util

A, B = "127.7.3.1", "127.7.3.2"
STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}
ROW, MORE = "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1"
DOM = "1.3.6.1.4.1.2636.3.60.1.1.1.1"


def device(
    *,
    oper: int = 1,
    admin: int = 1,
    octets: tuple[int, int] = (0, 0),
    errors: int = 0,
    light: tuple[int, int] = (-1050, -210),
) -> dict[str, Any]:
    """A Juniper with a 10G port, index 7, and one that nobody asks about."""
    return {
        "1.3.6.1.2.1.1.2.0": (1, 3, 6, 1, 4, 1, 2636, 1, 1, 1, 2, 29),
        "1.3.6.1.2.1.1.5.0": "core-a",
        f"{ROW}.2.7": "xe-0/0/1",
        f"{ROW}.2.8": "xe-0/0/2",
        f"{MORE}.1.7": "xe-0/0/1",
        f"{MORE}.1.8": "xe-0/0/2",
        f"{MORE}.18.7": "CID-1 to QATAR",
        f"{ROW}.7.7": admin,
        f"{ROW}.8.7": oper,
        f"{ROW}.14.7": errors,
        f"{ROW}.20.7": 0,
        f"{MORE}.6.7": octets[0],
        f"{MORE}.10.7": octets[1],
        f"{MORE}.15.7": 10_000,
        f"{DOM}.5.7": light[0],
        f"{DOM}.7.7": light[1],
    }


class Lab:
    """One customer with a broker, a device, and circuits over it."""

    def __init__(self, store: Store) -> None:
        self.store, self.said = store, list[Any]()

    async def start(self) -> None:
        self.reader = Reader(self.store)
        self.ports = Ports(
            self.store, self.reader, self._say, lambda: circuitlive.wanted(self.store)
        )
        self.engine, self.queue, self.app = await authutil.make_env(
            self.store, reader=self.reader, ports=self.ports
        )
        self.admin = await authutil.client_as(self.app, "admin")
        self.agent, self.port = await snmpagent.serve(A, device())
        async with self.store.lock:
            self.ne = int(await self.store.ne_id(A, 1000.0, 1))
            await self.store.set_label("ne", self.ne, "core-a", 1.0)
            await self.store.commit()

    async def _say(self, alarm: Any) -> None:
        self.said.append(alarm)
        await util.drive(self.engine, self.queue, [alarm])

    async def agree(self) -> None:
        access = {
            "name": "all",
            "kind": "snmp_community",
            "host": "127.7.3.0/24",
            "port": self.port,
            "fields": {"community": "public"},
            "stepup": STEP,
        }
        assert (await self.admin.post("/api/brokers/1/access", json=access)).status_code == 200
        for path in ("/api/brokers/1/share", "/api/noc/customers/1/brokers/1"):
            out = await self.admin.post(path, json={"on": True, "stepup": STEP})
            assert out.status_code == 200, out.text

    async def circuit(self, name: str, *hops: dict[str, str], customer: int = 1) -> int:
        path = [{"site": "SILA", "segment": "Client Port", "fields": fields} for fields in hops]
        made = await self.admin.post(
            f"/api/noc/customers/{customer}/circuits", json={"designation": name, "path": path}
        )
        assert made.status_code == 200, made.text
        return int(made.json()["id"])

    async def turn(self, **now: Any) -> None:
        """The device is so, and the loop goes by."""
        if now:
            snmpagent.says(self.agent, device(**now))
        await self.ports.turn(time.time())

    async def live(self, circuit: int, by: Any = None) -> dict[str, Any]:
        out = await (by or self.admin).get(f"/api/noc/customers/1/circuits/{circuit}/live")
        assert out.status_code == 200, out.text
        body: dict[str, Any] = out.json()
        return body

    async def alarms(self) -> list[tuple[str, str]]:
        cur = await self.store.conn.execute(
            "SELECT c.oid, a.status FROM alarm a JOIN alarm_class c ON c.id = a.class_id "
            "ORDER BY a.id"
        )
        return [(str(r[0]), str(r[1])) for r in await cur.fetchall()]


@pytest.fixture
async def lab(store: Store) -> Lab:
    lab = Lab(store)
    await lab.start()
    return lab


HOP = {"Device": "core-a", "Port": "0/0/1"}


async def test_nothing_is_read_until_both_sides_agree(lab: Lab) -> None:
    cid = await lab.circuit("CID-1", HOP)
    await lab.turn()
    assert lab.agent.asked == 0 and (await lab.live(cid))["state"] == "quiet"
    await lab.agree()
    await lab.turn()
    seen = await lab.live(cid)
    assert (seen["state"], seen["hops"][0]["element"]) == ("up", "core-a")
    (port,) = seen["hops"][0]["ports"]
    assert (port["name"], port["alias"], port["state"]) == ("xe-0/0/1", "CID-1 to QATAR", "up")
    assert (port["rx_dbm"], port["tx_dbm"], port["speed_bps"]) == (-10.5, -2.1, 1e10)
    assert port["in_bps"] is None, "one reading makes no rate"
    # Either side stops it: the next turn asks nothing, and nothing is claimed of the port.
    await lab.admin.post("/api/brokers/1/share", json={"on": False})
    asked = lab.agent.asked
    await lab.turn()
    after = await lab.live(cid)
    assert lab.agent.asked == asked and after["state"] == "quiet"
    assert after["hops"][0]["ports"] == []


async def test_a_port_down_without_a_trap_is_an_alarm_and_ends_when_it_is_back(lab: Lab) -> None:
    cid = await lab.circuit("CID-1", HOP)
    await lab.agree()
    await lab.turn()
    await lab.turn(oper=2)
    seen = await lab.live(cid)
    assert (seen["state"], seen["why"]) == ("affected", "xe-0/0/1 on core-a is down")
    assert lab.said == [], "one reading alone is no alarm"
    await lab.turn()
    await lab.turn()
    assert [(a.trap_oid, a.instance) for a in lab.said] == [(LINK_DOWN, "7")], "said once"
    # The trap arrives late: the same alarm, not another.
    await util.drive(
        lab.engine, lab.queue, [util.event(A, trap_oid=LINK_DOWN, instance="7", ts=time.time())]
    )
    assert await lab.alarms() == [(LINK_DOWN, "active")]
    listed = (await lab.admin.get("/api/noc/customers/1/circuits?state=affected")).json()
    assert [c["designation"] for c in listed["circuits"]] == ["CID-1"]
    assert listed["states"]["affected"] == 1
    counted = (await lab.admin.get("/api/noc/circuits/state")).json()["customers"]
    assert counted["1"]["affected"] == 1
    for _ in range(3):
        await lab.turn(oper=1)
    assert lab.said[-1].trap_oid == LINK_UP
    assert ("1.3.6.1.6.3.1.1.5.3", "active") not in await lab.alarms()
    assert (await lab.live(cid))["state"] == "up"


async def test_a_recovery_nobody_told_is_found_out_by_the_broker_alone(lab: Lab) -> None:
    """The trap says a port no circuit names went down, and the one of its return is lost. The
    broker asks the device, with its own access and nobody's leave: the NOC took no part in it."""
    await lab.agree()
    await lab.admin.post("/api/brokers/1/share", json={"on": False})
    trap = util.event(A, trap_oid=LINK_DOWN, instance="7", ts=time.time() - 60)
    await util.drive(lab.engine, lab.queue, [trap])
    await lab.turn(oper=2)
    assert lab.agent.asked > 0 and lab.said == [], "it is down, as the trap said"
    async with lab.store.reading():
        assert [p["port"] for p in await lab.store.ports_watched()] == ["ifIndex.7"]
        assert await lab.store.ports_of([lab.ne]) == [], "the broker's own: not the NOC's"
    for _ in range(3):
        await lab.turn(oper=1)
    assert [(a.trap_oid, a.instance) for a in lab.said] == [(LINK_UP, "7")]
    assert (LINK_DOWN, "active") not in await lab.alarms()
    lab.ports.stale()
    await lab.turn()
    async with lab.store.reading():
        assert await lab.store.ports_watched() == [], "over, so it is read no more"


async def syslog(lab: Lab) -> None:
    out = await lab.admin.post("/api/brokers/1/signals", json={"syslog": {"on": True}})
    assert out.status_code == 200, out.text


async def test_what_a_syslog_line_raised_lasts_as_long_as_the_port_is_down(lab: Lab) -> None:
    """Found in the lab, a fibre cut: the line's own text was taken for our mark, so its alarm was
    ended a minute later as one of ours that nobody watched, with the port still down."""
    await lab.agree()
    await syslog(lab)
    line = b"<187>1: %LINK-3-UPDOWN: Interface xe-0/0/1, changed state to down"
    lab.queue.put_nowait(sysline.read(A, line, time.time() - 60))
    await util.drive(lab.engine, lab.queue, [])
    for _ in range(3):
        await lab.turn(oper=2)
    assert lab.said == [] and await lab.alarms() == [(LINK_DOWN, "active")]
    async with lab.store.reading():
        assert [p["port"] for p in await lab.store.ports_watched()] == ["ifIndex.xe-0/0/1"]
        assert await lab.store.ports_of([lab.ne]) == [], "the broker's own: not the NOC's"
    # The line that says it is back is lost: the broker finds out, as it does for a trap.
    for _ in range(3):
        await lab.turn(oper=1)
    assert [(a.trap_oid, a.instance) for a in lab.said] == [(LINK_UP, "xe-0/0/1")]
    assert (LINK_DOWN, "active") not in await lab.alarms()


async def test_a_glance_shows_what_changed_and_raises_nothing(lab: Lab) -> None:
    """The device spoke of a port: the circuit says how it is now, not at the next minute."""
    cid = await lab.circuit("CID-1", HOP)
    await lab.agree()
    await lab.turn(oper=2)
    before = (await lab.live(cid))["hops"][0]["ports"][0]
    up = util.event(A, trap_oid=LINK_UP, instance="7", ts=time.time())
    await util.drive(lab.engine, lab.queue, [up])
    snmpagent.says(lab.agent, device(oper=1))
    moved = lab.engine.lanes.one_port.take_moved()
    assert moved == {lab.ne} and lab.engine.lanes.one_port.take_moved() == set(), "told once"
    await lab.ports.glance(moved)
    seen = await lab.live(cid)
    assert seen["state"] == "up" and seen["since"] >= before["read_at"]
    # A device that still answers what it knew ends no alarm by it, however often it is asked.
    down = util.event(A, trap_oid=LINK_DOWN, instance="7", ts=time.time())
    await util.drive(lab.engine, lab.queue, [down])
    for _ in range(4):
        await lab.ports.glance({lab.ne})
    await lab.turn()
    assert lab.said == [] and (LINK_DOWN, "active") in await lab.alarms()


async def test_since_is_when_the_trap_came_and_not_when_the_port_was_read(lab: Lab) -> None:
    cid = await lab.circuit("CID-1", HOP)
    await lab.agree()
    await lab.turn()
    at = time.time() - 40
    trap = util.event(A, trap_oid=LINK_DOWN, instance="7", ts=at)
    named = Varbind(oid=f"{MORE}.1.7", kind="OctetString", value="xe-0/0/1")
    trap = trap.model_copy(update={"varbinds": [*trap.varbinds, named]})
    await util.drive(lab.engine, lab.queue, [trap])
    await lab.turn(oper=2)
    seen = await lab.live(cid)
    assert seen["why"] == "xe-0/0/1 on core-a is down" and seen["since"] == pytest.approx(at, abs=1)


async def test_a_port_somebody_switched_off_is_no_alarm(lab: Lab) -> None:
    cid = await lab.circuit("CID-1", HOP)
    await lab.agree()
    for _ in range(3):
        await lab.turn(admin=2, oper=2)
    assert lab.said == []
    seen = await lab.live(cid)
    assert (seen["state"], seen["why"]) == ("affected", "xe-0/0/1 on core-a is switched off")


async def test_what_passed_is_kept_and_a_dark_port_says_so(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(watching, "SAMPLE_S", 0.0)
    cid = await lab.circuit("CID-1", HOP)
    await lab.agree()
    await lab.turn()
    await asyncio.sleep(0.3)
    await lab.turn(octets=(125_000, 250_000), errors=3, light=(-9_999, -210))
    (port,) = (await lab.live(cid))["hops"][0]["ports"]
    assert port["out_bps"] == pytest.approx(2 * port["in_bps"]) and port["in_bps"] > 0
    assert port["errors_s"] > 0 and port["rx_dbm"] == -40.0, "no light, whatever number it gives"
    kept = await lab.admin.get(f"/api/noc/customers/1/circuits/{cid}/ports/{port['id']}?hours=1")
    body = kept.json()
    assert len(body["at"]) == 2 and body["in_bps"][0] is None and body["rx_dbm"] == [-10.5, -40.0]
    other = await lab.circuit("CID-2", {"Device": "core-a", "Port": "0/0/2"})
    out = await lab.admin.get(f"/api/noc/customers/1/circuits/{other}/ports/{port['id']}")
    assert out.status_code == 404, "a port of another circuit"


async def test_a_circuit_and_its_ports_are_one_customers(lab: Lab) -> None:
    """Another customer writes the same device in a circuit of theirs: it is not theirs."""
    mine = await lab.circuit("CID-1", HOP)
    await lab.agree()
    made = await lab.admin.post("/api/organizations", json={"name": "Globex", "slug": "globex"})
    other = int(made.json()["id"])
    theirs = await lab.circuit("GLX-1", {"Device": "core-a", "Port": "0/0/2"}, customer=other)
    await lab.turn()
    async with lab.store.reading():
        assert [p["port"] for p in await lab.store.ports_watched()] == ["0/0/1"]
    seen = await lab.admin.get(f"/api/noc/customers/{other}/circuits/{theirs}/live")
    assert (seen.json()["state"], seen.json()["hops"][0]["ports"]) == ("quiet", [])
    for path in (f"{other}/circuits/{mine}", f"1/circuits/{theirs}"):
        assert (await lab.admin.get(f"/api/noc/customers/{path}/live")).status_code == 404
    # Somebody of theirs: neither the circuit, nor that there is one, nor its port.
    await authutil.set_scope(lab.store, {"roles": {"editor": [f"noc:{other}"]}})
    editor = await authutil.client_as(lab.app, "editor")
    (port,) = (await lab.live(mine))["hops"][0]["ports"]
    for path in ("live", f"ports/{port['id']}"):
        out = await editor.get(f"/api/noc/customers/1/circuits/{mine}/{path}")
        assert out.status_code == 404
    counted = (await editor.get("/api/noc/circuits/state")).json()["customers"]
    assert set(counted) == {str(other)}


async def test_a_device_that_is_not_read_says_why(lab: Lab) -> None:
    cid = await lab.circuit(
        "CID-9", HOP, {"Device": "core-a", "Port": "9/9/9"}, {"Device": "core-a"}
    )
    await lab.agree()
    await lab.turn()
    seen = await lab.live(cid)
    assert (seen["state"], seen["why"]) == ("up", "1 of its 2 ports read")
    assert seen["hops"][1]["ports"][0]["said"] == watching.NOT_THERE
    assert seen["hops"][2]["ports"] == [], (
        "it named no port: that our guess is not there is no news"
    )
    lab.agent.community = "changed"
    await lab.turn()
    (port,) = (await lab.live(cid))["hops"][0]["ports"]
    assert "no answer" in port["said"], "the last reading stands until it is too old"


@pytest.mark.parametrize(
    ("now", "then", "took", "said"),
    [
        ((1000, 2000, 5), (0, 0, 0), 10.0, (800.0, 1600.0, 0.5)),
        ((10, 20, 0), (1000, 2000, 5), 10.0, (None, None, None)),  # it started again
        ((10**12, 0, None), (0, 0, None), 10.0, (None, 0.0, None)),  # more than its port carries
        ((1000, 1000, 0), (0, 0, 0), 0.0, (None, None, None)),
    ],
)
def test_a_rate_is_what_two_readings_say(
    now: tuple[Any, ...], then: tuple[Any, ...], took: float, said: tuple[Any, ...]
) -> None:
    before = watching._Before(100.0, Counts("up", 1e10, *then))
    assert watching.rates(Counts("up", 1e10, *now), 100.0 + took, before) == said
