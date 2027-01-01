"""ADR #609 — which circuits, and whose, a case's faults reach.

Through the route a person and an agent read, over a ring of three devices:

* a circuit is affected when its path names the port in alarm, the device that does not answer, or
  when the alarm calls it by its name; and when the cables leave no way between its ends;
* one that a longer way holds is at risk, not affected;
* **nobody is told of another customer's circuit**, not even that there is one;
* what is not known is not said: a minor alarm, a path that names nothing here, a retired circuit.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

import plugenv
from netcorenoc.engine.noc import impact, samples
from netcorenoc.ingest.vocabulary import own
from netcorenoc.ingest.wire.events import Varbind

import util

chat, estate = plugenv.chat, plugenv.estate
Estate = plugenv.Estate
A, B, C, D = "10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4"
NAMES = {A: "core-a", B: "agg-b", C: "edge-c", D: "edge-d"}
IF_DESCR = "1.3.6.1.2.1.2.2.1.2.7"


async def ring(estate: Estate, customer: str = "Acme") -> dict[str, int]:
    """A, B and C joined two by two, and D hanging from C."""
    ids = await estate.heard(customer, A, B, C, D)
    async with estate.store.lock:
        for address, ne_id in ids.items():
            await estate.store.set_label("ne", ne_id, NAMES[address], 1.0)
        cables = [
            (ids[A], "xe-0/0/1", ids[B], "Gi0/2"),
            (ids[B], "Gi0/3", ids[C], "ge-0/0/0"),
            (ids[A], "xe-0/0/2", ids[C], "ge-0/0/1"),
            (ids[C], "ge-0/0/5", ids[D], "uplink"),
        ]
        rows = [(a, p, None, z, q, None) for a, p, z, q in cables]
        await estate.store.cables_said("lldp", rows, time.time())
        await estate.store.commit()
    return ids


async def circuit(
    estate: Estate, name: str, *hops: dict[str, str], customer: str = "Acme", **more: Any
) -> int:
    path = [{"site": "", "segment": "", "fields": fields} for fields in hops]
    base = f"/api/noc/customers/{estate.customers[customer]}/circuits"
    made = await estate.admin.post(base, json={"designation": name, "path": path, **more})
    assert made.status_code == 200, made.text
    return int(made.json()["id"])


async def reaches(estate: Estate, sid: int, by: Any = None) -> dict[str, tuple[str, str]]:
    """Each circuit the case reaches: how, and why."""
    got = await (by or estate.admin).get(f"/api/noc/cases/{sid}/impact")
    assert got.status_code == 200, got.text
    said = got.json()
    assert said["affected"] + said["at_risk"] == len(said["circuits"])
    return {c["designation"]: (c["state"], c["why"]) for c in said["circuits"]}


async def alarmed(estate: Estate, sid: int, device: str, **over: Any) -> None:
    """One more alarm of Acme's in the case."""
    async with estate.store.lock:
        event = util.event(device=device, ts=time.time(), **over)
        alarm = await estate.store.ingest(event, broker_id=estate.brokers["Acme"])
        await estate.store.add_alarm_to_situation(sid, alarm.alarm_id)
        await estate.store.commit()


async def test_a_port_in_alarm_reaches_what_its_path_names(estate: Estate) -> None:
    await ring(estate)
    await circuit(
        estate,
        "NAMED-PORT",
        {"Device": "core-a", "Port": "xe-0/0/1"},
        {"Device": "edge-c", "Port": "ge-0/0/9"},
        owner="Hospital Y",
    )
    await circuit(estate, "BY-PLACE", {"Node": A, "Shelf": "0", "Slot": "0", "Port": "1"})
    await circuit(estate, "OTHER-PORT", {"Device": "core-a", "Port": "xe-0/0/4"})
    await circuit(estate, "RETIRED", {"Device": "core-a", "Port": "xe-0/0/1"}, status="Ceased")
    sid = await estate.case(device=A, port="xe-0/0/1")
    assert await reaches(estate, sid) == {
        "NAMED-PORT": ("affected", "xe-0/0/1 on core-a is in alarm"),
        "BY-PLACE": ("affected", "0/0/1 on core-a is in alarm"),
    }
    said = (await estate.admin.get(f"/api/noc/cases/{sid}/impact")).json()
    assert {w["name"]: w["circuits"] for w in said["customers"]} == {"Hospital Y": 1, "Acme": 1}
    # A circuit that has ceased is not one of them.
    assert (said["known"], said["unplaced"], said["over"]) == (3, 0, False)
    await circuit(estate, "ELSEWHERE", {"Device": "somebody-elses", "Port": "xe-0/0/1"})
    said = (await estate.admin.get(f"/api/noc/cases/{sid}/impact")).json()
    assert (said["known"], said["unplaced"]) == (4, 1)


async def test_the_cables_say_who_has_no_way_left_and_who_has_a_longer_one(estate: Estate) -> None:
    await ring(estate)
    await circuit(estate, "A-TO-B", {"Device": "core-a"}, {"Device": "agg-b"})
    await circuit(estate, "A-TO-C", {"Device": "core-a"}, {"Device": "edge-c"})
    await circuit(estate, "B-TO-D", {"Device": "agg-b"}, {"Device": "edge-d"})
    sid = await estate.case(device=A, port="xe-0/0/1")  # one side of the ring
    assert await reaches(estate, sid) == {
        "A-TO-B": ("at_risk", "core-a and agg-b are joined by a longer way")
    }
    # The other side too: core-a is alone.
    await alarmed(
        estate, sid, C, instance="8", varbinds=[Varbind(oid=IF_DESCR, kind="s", value="ge-0/0/1")]
    )
    assert await reaches(estate, sid) == {
        "A-TO-B": ("affected", "no way left between core-a and agg-b"),
        "A-TO-C": ("affected", "no way left between core-a and edge-c"),
    }


async def test_a_cable_an_inventory_tells_too_is_no_other_way(estate: Estate) -> None:
    """NetBox tells of the same cable by its own port names: cut, it leaves none standing."""
    ids = await ring(estate)
    async with estate.store.lock:
        rows = [(ids[C], "east", None, ids[D], "west", None)]
        await estate.store.cables_said("plugin:1", rows, time.time())
        await estate.store.commit()
    await circuit(estate, "C-TO-D", {"Device": "edge-c"}, {"Device": "edge-d"})
    sid = await estate.case(device=C, port="ge-0/0/5")
    assert await reaches(estate, sid) == {
        "C-TO-D": ("affected", "no way left between edge-c and edge-d")
    }


async def test_a_device_switched_off_takes_what_passes_by_it(estate: Estate) -> None:
    await ring(estate)
    await circuit(estate, "ENDS-THERE", {"Device": "agg-b"}, {"Device": "edge-c"})
    await circuit(estate, "BEHIND-IT", {"Device": "core-a"}, {"Device": "edge-d"})
    sid = await estate.case(device=D, port="no-such-port")
    await alarmed(estate, sid, C, trap_oid=own.SILENT, instance="")
    assert await reaches(estate, sid) == {
        "ENDS-THERE": ("affected", "edge-c does not answer"),
        "BEHIND-IT": ("affected", "no way left between core-a and edge-d"),
    }


async def test_an_alarm_that_names_the_circuit_reaches_it(estate: Estate) -> None:
    await ring(estate)
    await circuit(estate, "SPO-RJO-001")
    await circuit(estate, "SPO-RJO-00")
    sid = await estate.case(device=A, port="to RJO, SPO-RJO-001 (10G)")
    assert await reaches(estate, sid) == {
        "SPO-RJO-001": ("affected", "an alarm on core-a names it")
    }


async def test_a_minor_alarm_reaches_nothing_and_a_past_one_says_so(estate: Estate) -> None:
    ids = await ring(estate)
    await circuit(estate, "NAMED", {"Device": "core-a", "Port": "xe-0/0/1"})
    sid = await estate.case(device=A, port="xe-0/0/1")
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE alarm SET status = 'cleared', cleared_at = last_seen WHERE ne_id = ?",
            (ids[A],),
        )
        await estate.store.commit()
    said = (await estate.admin.get(f"/api/noc/cases/{sid}/impact")).json()
    assert (said["over"], said["affected"]) == (True, 1)
    assert said["circuits"][0]["why"] == "xe-0/0/1 on core-a was in alarm"
    other = await estate.case(device=D)
    vendor = "1.3.6.1.4.1.99999.1.2"
    bound = [Varbind(oid=IF_DESCR, kind="s", value="xe-0/0/1")]
    await alarmed(estate, other, A, trap_oid=vendor, varbinds=bound)
    assert set(await reaches(estate, other)) == {"NAMED"}, "nobody graded it: it may be serious"
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE alarm SET severity_rank = 2 WHERE class_id = "
            "(SELECT id FROM alarm_class WHERE oid = ?)",
            (vendor,),
        )
        await estate.store.commit()
    assert await reaches(estate, other) == {}


async def test_nobody_is_told_of_another_customers_circuit(estate: Estate) -> None:
    """Vivo's circuit is sold over Acme's backbone: who may see both is told, Acme's people are
    not, nor how many there are."""
    await ring(estate)
    await circuit(estate, "OURS", {"Device": "core-a", "Port": "xe-0/0/1"})
    far = {"Device": "core-a", "Port": "xe-0/0/1"}
    await circuit(estate, "THEIRS", far, customer="Vivo")
    # The same private address in Vivo's own network is not Acme's device.
    await circuit(estate, "SAME-ADDRESS", {"Address": A, "Port": "xe-0/0/1"}, customer="Vivo")
    sid = await estate.case(device=A, port="xe-0/0/1")
    assert set(await reaches(estate, sid)) == {"OURS", "THEIRS"}
    rita = await estate.person("rita", "viewer", "Acme")
    assert set(await reaches(estate, sid, by=rita)) == {"OURS"}
    said = (await rita.get(f"/api/noc/cases/{sid}/impact")).json()
    assert said["known"] == 1 and "Vivo" not in str(said) and "THEIRS" not in str(said)
    vera = await estate.person("vera", "viewer", "Vivo")
    assert (await vera.get(f"/api/noc/cases/{sid}/impact")).status_code == 404


async def test_a_name_of_two_devices_is_no_devices(estate: Estate) -> None:
    await ring(estate)
    await ring(estate, "Vivo")
    await circuit(estate, "VIVOS-OWN", {"Device": "core-a", "Port": "xe-0/0/1"}, customer="Vivo")
    sid = await estate.case(device=A, port="xe-0/0/1")
    assert await reaches(estate, sid) == {}, "Vivo has a core-a of its own"


@pytest.mark.parametrize(
    ("oid", "value", "index"),
    [
        ("1.3.6.1.2.1.2.2.1.1.12", "12", 12),
        ("1.3.6.1.2.1.2.2.1.7.12", "2", 12),
        ("1.3.6.1.2.1.31.1.1.1.1.4", "xe-0/0/1", 4),
        ("1.3.6.1.4.1.9.9.1.12", "x", None),
    ],
)
def test_the_ports_number_is_read_from_the_mib_that_defines_it(
    oid: str, value: str, index: int | None
) -> None:
    alarm = {"ne_id": 1, "class_oid": "1.2", "instance": "3", "varbinds": []}
    alarm["varbinds"] = [{"oid": oid, "kind": "s", "value": value}]
    assert impact.faults([alarm], own.SILENT)[1].indexes == ({index} if index else set())


@pytest.mark.parametrize(
    ("oid", "value", "port"),
    [
        ("1.3.6.1.4.1.9.9.1.12", "-10.5", "10/5"),
        ("1.3.6.1.4.1.9.9.1.12", "fibre cut at 18.4", "18/4"),
        ("1.3.6.1.4.1.9.9.1.12", "10:05", "10/5"),
        ("1.3.6.1.4.1.9.9.1.12", "10.0.1.2/3", "2/3"),
    ],
)
def test_a_number_an_alarm_tells_is_no_port(oid: str, value: str, port: str) -> None:
    assert _reached_by(oid, value, port) == [], "a power, a distance, an hour, a prefix"


@pytest.mark.parametrize(
    ("oid", "value"),
    [
        ("1.3.6.1.4.1.9.9.1.12", "Optics 0/3/1"),
        ("1.3.6.1.4.1.9.9.1.12", "OTU2 1-0-3-1"),
        ("1.3.6.1.2.1.31.1.1.1.1.4", "0.3.1"),
        ("1.3.6.1.2.1.31.1.1.1.1", "ge.0.3.1"),
    ],
)
def test_a_port_an_alarm_names_is_one_however_it_writes_it(oid: str, value: str) -> None:
    port = "1/0/3/1" if value.startswith("OTU2") else "0/3/1"
    assert _reached_by(oid, value, port) == ["X"]


def _reached_by(oid: str, value: str, port: str) -> list[str]:
    """The circuits that an alarm of one device reaches, when it says ``value`` under ``oid``."""
    alarm = {"ne_id": 1, "class_oid": "1.2", "instance": "", "varbinds": []}
    alarm["varbinds"] = [{"oid": oid, "kind": "OctetString", "value": value}]
    elements = [{"id": 1, "organization_id": 1, "ip": A, "label": "core-a", "sys_name": ""}]
    hop = {"site": "", "segment": "", "fields": {"Device": "core-a", "Port": port}}
    one = {"customer_id": 1, "designation": "X", "status": "", "path": [hop]}
    failed = impact.faults([alarm], own.SILENT)
    found = impact.reached(failed, elements, [], [one], lambda _ne: True)
    return [str(r.circuit["designation"]) for r in found.circuits]


async def test_the_example_a_new_appliance_comes_with_is_no_circuit(estate: Estate) -> None:
    await ring(estate)
    sid = await estate.case(device=A, port="xe-0/0/1")
    await circuit(estate, "REAL", {"Device": "core-a", "Port": "xe-0/0/1"})
    left = await circuit(estate, samples.CIRCUIT["designation"], {"Port": "ge-0/0/1"})
    for author, known in ((samples.ACTOR, 1), ("ana", 2)):
        async with estate.store.lock:
            await estate.store.conn.execute(
                "UPDATE noc_circuit SET updated_by = ? WHERE id = ?", (author, left)
            )
            await estate.store.commit()
        said = (await estate.admin.get(f"/api/noc/cases/{sid}/impact")).json()
        assert (said["known"], said["unplaced"]) == (known, known - 1), "until somebody edits it"


def test_a_trap_that_says_its_devices_name_does_not_reach_every_port_of_it() -> None:
    elements = [{"id": 1, "organization_id": 1, "ip": A, "label": "node-1/2", "sys_name": ""}]
    alarm = {
        "ne_id": 1,
        "class_oid": "1.2",
        "instance": "",
        "varbinds": [{"oid": "1.3.6.1.2.1.1.5.0", "kind": "s", "value": "node-1/2"}],
    }
    hop = {"site": "", "segment": "", "fields": {"Device": "node-1/2", "Port": "3/1"}}
    one = {"customer_id": 1, "designation": "X", "status": "", "path": [hop]}
    failed = impact.faults([alarm], own.SILENT)
    assert impact.reached(failed, elements, [], [one], lambda _ne: True).circuits == []
