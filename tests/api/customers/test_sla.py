"""A customer's service level (ADR #587), over the API: off until it is turned on, an outage put on
a case and following it, the month it makes, and nobody else's to read."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest

import fakechat
import plugenv
from netcorenoc.engine.noc import case_loop
from netcorenoc.store import Store

import authutil

chat = plugenv.chat
ON: dict[str, Any] = {"enabled": True, "goals": [{"measure": "availability", "limit": 99.9}]}


class Kept(plugenv.Estate):
    """Acme's and Vivo's estate, a circuit of each and a case of Acme's."""

    sid = circuit = theirs = 0

    @property
    def base(self) -> str:
        return f"/api/noc/customers/{self.customers['Acme']}"

    async def circuit_of(self, customer: str, name: str) -> int:
        body = {"designation": name, "a_end": "SP", "z_end": "RJ", "bandwidth": "10G"}
        path = f"/api/noc/customers/{self.customers[customer]}/circuits"
        return int((await self.admin.post(path, json=body)).json()["id"])

    async def post(self, path: str, status: int = 200, **body: Any) -> dict[str, Any]:
        answer = await self.admin.post(f"{self.base}{path}", json=body)
        assert answer.status_code == status, answer.text
        return dict(answer.json())

    async def month(self, **query: Any) -> dict[str, Any]:
        answer = await self.admin.get(f"{self.base}/sla", params=query)
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    async def on_the_case(self, sid: int) -> list[dict[str, Any]]:
        sla = (await self.admin.get(f"/api/noc/cases/{sid}")).json()["sla"]
        return list(sla["outages"])

    async def moves(self, sid: int, status: str, at: float) -> dict[str, Any]:
        """The case goes to ``status`` at that time; its one outage then."""
        async with self.store.lock:
            await self.store.noc_case_move(sid, status, at, "noc")
            await self.store.commit()
        [one] = await self.on_the_case(sid)
        return one


@pytest.fixture
async def k(store: Store, chat: fakechat.FakeChat) -> AsyncIterator[Kept]:
    made = await Kept.make(store, chat)
    assert isinstance(made, Kept)
    made.sid = await made.case(title="Fibre cut")
    made.circuit = await made.circuit_of("Acme", "ACME-SP-RJ-10G")
    made.theirs = await made.circuit_of("Vivo", "VIVO-SP-RJ-10G")
    yield made
    await made.close()


async def test_it_is_off_until_somebody_turns_it_on(k: Kept) -> None:
    off = await k.month()
    assert (off["enabled"], off["report"], off["goals"], off["outages"]) == (False, None, [], [])
    assert (await k.admin.get(f"/api/noc/cases/{k.sid}")).json()["sla"] is None
    refused = await k.post("/outages", 409, circuit_id=k.circuit, began="2027-01-01T00:00")
    assert "off" in refused["detail"]

    on = await k.post("/sla", **ON, zone="America/Sao_Paulo", version=0)
    assert on["enabled"] and on["report"]["circuits"] == 1 and on["report"]["so_far"]
    assert on["report"]["goals"][0]["value"] == 100.0
    assert "changed" in (await k.post("/sla", 409, **ON, version=0))["detail"]
    assert "zone" in (await k.post("/sla", 400, **ON, zone="Mars/Olympus"))["detail"]
    case = (await k.admin.get(f"/api/noc/cases/{k.sid}")).json()
    assert [c["name"] for c in case["sla"]["customers"]] == ["Acme"]
    vivos = await k.case("Vivo", device="10.0.0.2")
    assert (await k.admin.get(f"/api/noc/cases/{vivos}")).json()["sla"] is None

    off = await k.post("/sla", enabled=False)
    assert not off["enabled"] and off["goals"] == [] and off["report"] is None


async def test_an_outage_on_a_case_follows_it(k: Kept) -> None:
    since = (await k.post("/sla", **ON))["since"]
    made = await k.post("/outages", circuit_id=k.circuit, situation_id=k.sid)
    async with k.store.reading():
        clock = await k.store.noc_case_clock(k.sid, k.customers["Acme"])
    assert clock is not None
    assert (made["began_at"], made["ended_at"], made["follows"]) == (clock["alarm"], None, True)
    again = await k.post("/outages", 409, circuit_id=k.circuit, situation_id=k.sid)
    assert "already" in again["detail"]

    restored = clock["alarm"] + 3600.0
    assert (await k.moves(k.sid, "validate", restored))["ended_at"] == restored
    back = await k.moves(k.sid, "queue", restored + 60)
    assert back["ended_at"] is None, "it is back: still down"
    one = await k.moves(k.sid, "resolved", restored + 90)
    assert one["ended_at"] == restored + 90

    # A person's own end stays, whatever becomes of the case.
    change: dict[str, Any] = {
        "began": "2026-02-01T10:00",
        "ended": "2026-02-01T11:00",
        "note": " Splice   redone ",
    }
    fixed = await k.post(f"/outages/{one['id']}", **change, version=one["version"])
    assert not fixed["follows"] and fixed["note"] == "Splice redone"
    assert (await k.moves(k.sid, "queue", restored + 120))["ended_at"] == fixed["ended_at"]
    stale = await k.post(f"/outages/{one['id']}", 409, **change, version=one["version"])
    assert "changed" in stale["detail"]
    assert (await k.month())["since"] == since


async def test_a_service_is_back_when_its_last_alarm_cleared_and_not_when_the_case_heard(
    k: Kept,
) -> None:
    """ADR #618, found in the lab: a quiet situation waits five minutes for a bounce before it is
    over, and each outage, and the case's own time to restore, was five minutes longer for it."""
    await k.post("/sla", **ON)
    await k.post("/outages", circuit_id=k.circuit, situation_id=k.sid)
    async with k.store.lock:
        clock = await k.store.noc_case_clock(k.sid, k.customers["Acme"])
        assert clock is not None
        back = float(clock["alarm"]) + 60.0
        for alarm in await k.store.noc_case_members_active(k.sid):
            await k.store.manual_clear_alarm(alarm, back)
        owner = ("user:1", "Ana", "person")
        await k.store.noc_case_move(k.sid, "working", back, "noc", owner=owner)
        await k.store.close_situation(k.sid, back + 300.0)
        await k.store.commit()
    assert (await k.on_the_case(k.sid))[0]["ended_at"] is None, "it may still bounce"
    assert (await case_loop.tick(k.store))["validate"] == 1
    assert (await k.on_the_case(k.sid))[0]["ended_at"] == back
    case = (await k.admin.get(f"/api/noc/cases/{k.sid}")).json()
    assert case["clocks"]["restore"]["elapsed_s"] <= 60.0
    # Taken back to be worked, then restored again: the same moment, since nothing came back.
    assert (await k.moves(k.sid, "working", back + 400.0))["ended_at"] is None
    assert (await k.moves(k.sid, "validate", back + 500.0))["ended_at"] == back


async def test_a_merged_case_takes_its_outages_along(k: Kept) -> None:
    await k.post("/sla", **ON)
    into = await k.case(device="10.0.0.3")
    other = await k.circuit_of("Acme", "ACME-SP-MG-1G")
    for circuit, sid in ((k.circuit, k.sid), (other, k.sid), (other, into)):
        await k.post("/outages", circuit_id=circuit, situation_id=sid)
    async with k.store.lock:
        await k.store.merge_situations(into, k.sid, time.time())
        await k.store.commit()
    await case_loop.tick(k.store)
    moved = {o["designation"]: o for o in await k.on_the_case(into)}
    assert set(moved) == {"ACME-SP-RJ-10G", "ACME-SP-MG-1G"}
    assert all(o["ended_at"] is None for o in moved.values()), "the fault goes on, over there"
    await k.resolve(into)
    assert all(o["ended_at"] for o in await k.on_the_case(into))


async def test_the_month_is_worked_out_from_the_outages_and_says_what_it_cannot_know(
    k: Kept,
) -> None:
    six = {"measure": "down", "limit": 8, "months": 6, "circuits": "10g sp"}
    await k.post("/sla", enabled=True, goals=[ON["goals"][0], six])
    last = "2026-02"  # 28 days: 672 hours
    for day, hours in ((3, 4), (9, 2)):
        await k.post(
            "/outages",
            circuit_id=k.circuit,
            began=f"2026-02-0{day}T10:00",
            ended=f"2026-02-0{day}T{10 + hours}:00",
        )
    window: dict[str, Any] = {"began": "2026-02-20T00:00", "ended": "2026-02-20T05:00"}
    await k.post(
        "/outages", circuit_id=k.circuit, **window, counts=False, reason="maintenance", note="MW-7"
    )
    async with k.store.lock:
        at = datetime(2026, 2, 3, 9, tzinfo=UTC).timestamp()
        await k.store.record_ingest_gap(at, at + 60, 1200, "queue_full")
        await k.store.record_ingest_gap(at + 90 * 86400, at + 90 * 86400 + 60, 5, "queue_full")
        await k.store.commit()

    found = await k.month(month=last)
    [row] = found["report"]["rows"]
    assert (row["down_s"], row["outages"], row["availability"]) == (21600, 2, 99.107)
    assert row["goals"] == [{"value": 99.107, "ok": False}, {"value": 6.0, "ok": True}]
    # When traps were dropped, and not how many: those were every customer's.
    assert found["gaps"] == [{"began": "2026-02-03T09:00", "ended": "2026-02-03T09:01"}]
    assert [o["note"] for o in found["outages"]] == ["MW-7", "", ""]
    assert found["outages"][0]["reason_label"] == "Planned maintenance"
    later = await k.month(month="2026-07")
    assert later["report"]["rows"] == [] and later["outages"] == []
    assert later["report"]["goals"][1]["value"] == 6.0, "February is still in the six months"
    for month, why in (("2026-13", "month"), ("2099-01", "not begun")):
        answer = await k.admin.get(f"{k.base}/sla", params={"month": month})
        assert answer.status_code == 400 and why in answer.json()["detail"]

    # What a report counted is not lost with the circuit.
    kept = await k.post(f"/circuits/{k.circuit}/delete", 409)
    assert "ceased" in kept["detail"]
    for one in found["outages"]:
        await k.post(f"/outages/{one['id']}/delete")
    assert (await k.post(f"/circuits/{k.circuit}/delete"))["deleted"]


async def test_no_customer_reaches_anothers_circuits_outages_or_contract(k: Kept) -> None:
    """The one rule that never bends: by its number, by its case or by its circuit, what is
    another customer's is not there."""
    await k.post("/sla", **ON)
    made = await k.post("/outages", circuit_id=k.circuit, situation_id=k.sid)
    vivos = f"/api/noc/customers/{k.customers['Vivo']}"
    assert (await k.admin.post(f"{vivos}/sla", json=ON)).status_code == 200

    # Under Vivo's name: Acme's outage, circuit and case are not Vivo's to use.
    by_hand = {"circuit_id": k.circuit, "began": "2026-02-01T00:00"}
    theirs = {"circuit_id": k.theirs, "situation_id": k.sid}
    change = (f"/outages/{made['id']}", {"began": made["began"]})
    remove: tuple[str, dict[str, Any]] = (f"/outages/{made['id']}/delete", {})
    for path, body in (change, remove, ("/outages", by_hand), ("/outages", theirs)):
        answer = await k.admin.post(f"{vivos}{path}", json=body)
        assert answer.status_code == 404, (path, answer.text)

    # Vivo's own editor: nothing of Acme's, whatever they send.
    editor = await k.person("vivo-ed", "editor", "Vivo")
    assert (await editor.get(f"{k.base}/sla")).status_code == 404
    for path, body in (("/sla", ON), ("/outages", by_hand), change, remove):
        answer = await editor.post(f"{k.base}{path}", json=body)
        assert answer.status_code == 404, (path, answer.text)
    assert (await editor.get(f"{vivos}/sla")).status_code == 200
    [still] = await k.on_the_case(k.sid)
    assert still["version"] == made["version"]

    # A case with equipment of both: each one's circuits, to whoever may see that customer.
    await k.shares(k.sid, "Vivo")
    shared = await editor.post(f"{vivos}/outages", json=theirs)
    assert shared.status_code == 200, shared.text
    assert len(await k.on_the_case(k.sid)) == 2
    seen = await editor.get(f"/api/noc/cases/{k.sid}")
    assert seen.status_code == 200 and "acme" not in seen.text.lower()
    assert [o["designation"] for o in seen.json()["sla"]["outages"]] == ["VIVO-SP-RJ-10G"]


async def test_it_is_for_whoever_works_cases_and_never_an_agents(k: Kept) -> None:
    await k.post("/sla", **ON)
    viewer = await k.person("acme-reader", "viewer", "Acme")
    assert (await viewer.get(f"{k.base}/sla")).status_code == 403
    assert (await viewer.get(f"/api/noc/cases/{k.sid}")).json()["sla"] is None
    hired = await k.admin.post(
        "/api/noc/agents", json={"name": "A1", "role": "engineer", "adapter": "external"}
    )
    async with authutil.new_client(k.app) as agent:
        agent.headers["Authorization"] = f"Bearer {hired.json()['token']}"
        assert (await agent.get(f"{k.base}/sla")).status_code == 403
        assert (await agent.post(f"{k.base}/sla", json=ON)).status_code == 403
        assert (await agent.get(f"/api/noc/cases/{k.sid}")).json()["sla"] is None


async def test_what_is_changed_is_on_the_audit_and_goes_with_the_customer(k: Kept) -> None:
    await k.post("/sla", **ON)
    made = await k.post("/outages", circuit_id=k.circuit, situation_id=k.sid)
    note: dict[str, Any] = {
        "began": made["began"],
        "less_minutes": 5,
        "reason": "customer",
        "note": "Gate shut",
    }
    await k.post(f"/outages/{made['id']}", **note)
    async with k.store.reading():
        cur = await k.store.conn.execute(
            "SELECT action, details FROM audit_log WHERE action LIKE 'noc.sla.%' "
            "OR action LIKE 'noc.outage.%' ORDER BY id"
        )
        rows = [(str(r[0]), str(r[1])) for r in await cur.fetchall()]
    assert [action for action, _ in rows] == [
        "noc.sla.update",
        "noc.outage.create",
        "noc.outage.update",
    ]
    assert not any("Gate shut" in details for _, details in rows)
    async with k.store.lock:
        gone = await k.store.end_customer(k.customers["Acme"], time.time(), "adm")
        await k.store.commit()
    assert gone["service_level"] == 1
    cur = await k.store.conn.execute("SELECT count(*) FROM noc_outage")
    assert int((await cur.fetchall())[0][0]) == 0
