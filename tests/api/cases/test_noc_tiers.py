"""The tiers are filters (ADR #523): the lowest tier takes a case first, a critical one starts at
Tier 2, and a case climbs one tier at a time, never past its priority's ceiling.

* a minor or major case is routed to Tier 1, even when an entry agent waits at Tier 2;
* a critical case is routed to Tier 2 and up, and to the entry agent when nobody above Tier 1
  works (ADR #533: before, it stayed in the queue with an agent idle at Tier 1);
* a minor case climbs Tier 1 → Tier 2 → the people; a major one Tier 1 → 2 → 3 → the people; a
  critical one Tier 2 → 3 → 4;
* a climb prefers the holder's manager at the next tier, and skips a tier nobody works;
* a case that turns critical while Tier 1 holds it climbs at the next pass of the loop — and
  stays with Tier 1 when nobody works above it (ADR #533: before, it went to the people at once).
"""

from __future__ import annotations

import time
from typing import Any, cast

import httpx
import pytest

from netcorenoc.engine.noc import agent_loop, case_loop, routing
from netcorenoc.store import Store

import authutil
import util


def _agent(aid: int, tier: int, **fields: Any) -> dict[str, Any]:
    return {
        "id": aid,
        "name": f"T{tier}-{aid}",
        "tier": tier,
        "status": "idle",
        "entry": False,
        "advises": False,
        "customers": None,
        "reports_to": None,
        "adapter": "external",
        **fields,
    }


def _org() -> dict[int, dict[str, Any]]:
    """Tier 1 (two entry agents) → Tier 2 → Tier 3 → Tier 4, one reporting line."""
    people = [
        _agent(4, 4),
        _agent(3, 3, reports_to=4),
        _agent(2, 2, reports_to=3, entry=True),
        _agent(1, 1, reports_to=2, entry=True),
        _agent(5, 1, reports_to=2, entry=True),
    ]
    return {int(a["id"]): a for a in people}


@pytest.mark.parametrize("priority", ["minor", "major", "warning", None])
def test_the_lowest_tier_takes_a_non_critical_case_first(priority: str | None) -> None:
    picked = routing.pick_entry(_org(), {1: 3, 5: 1}, priority=priority)
    assert picked is not None and picked["tier"] == 1 and picked["id"] == 5, "least loaded Tier 1"


def test_a_critical_case_starts_at_tier_two() -> None:
    picked = routing.pick_entry(_org(), {}, priority="critical")
    assert picked is not None and picked["tier"] == 2


def test_a_critical_case_goes_to_the_entry_agent_when_only_tier_one_works() -> None:
    """ADR #533: the operator's rule — Tier 2 leads a critical case when there is a Tier 2, and
    Tier 1 works it when there is none; it never waits in the queue for nobody."""
    only_tier_one = {1: _agent(1, 1, entry=True), 2: _agent(2, 1)}
    picked = routing.pick_entry(only_tier_one, {}, priority="critical")
    assert picked is not None and picked["id"] == 1, "the entry agent, not any Tier 1"
    assert routing.anyone_ready(only_tier_one, {})
    paused = {1: _agent(1, 1, entry=True), 7: _agent(7, 2, status="paused")}
    picked = routing.pick_entry(paused, {}, priority="critical")
    assert picked is not None and picked["id"] == 1, "a paused Tier 2 is nobody"
    serves_other = {1: _agent(1, 1, entry=True), 7: _agent(7, 2, customers=[9])}
    picked = routing.pick_entry(serves_other, {}, 1, 3, priority="critical")
    assert picked is not None and picked["id"] == 1, "a Tier 2 for another customer is nobody"
    assert routing.pick_entry({2: _agent(2, 1)}, {}, priority="critical") is None, "no entry"


def test_the_critical_desk_need_not_be_marked_entry() -> None:
    org = {1: _agent(1, 1, entry=True), 7: _agent(7, 2)}
    picked = routing.pick_entry(org, {}, priority="critical")
    assert picked is not None and picked["id"] == 7


def _climb(org: dict[int, dict[str, Any]], priority: str, holder: int, tier: int) -> list[str]:
    """Every hop a case takes from ``holder`` until the people have it."""
    hops: list[str] = []
    case: dict[str, Any] = {"agent_id": holder, "tier": tier, "priority": priority}
    while True:
        target, _advisors = routing.next_up(org, case)
        if target is None:
            return [*hops, "people"]
        hops.append(f"T{target['tier']}")
        case = {**case, "agent_id": target["id"], "tier": target["tier"]}


def test_each_priority_climbs_to_its_ceiling_and_no_further() -> None:
    org = _org()
    assert _climb(org, "minor", 1, 1) == ["T2", "people"]
    assert _climb(org, "major", 1, 1) == ["T2", "T3", "people"]
    assert _climb(org, "critical", 2, 2) == ["T3", "T4", "people"]


def test_a_climb_skips_a_tier_nobody_works_and_prefers_the_chain() -> None:
    org = _org()
    org[2] = {**org[2], "status": "paused"}
    assert _climb(org, "major", 1, 1) == ["T3", "people"], "no Tier 2 at work: Tier 3"
    org = _org()
    org[8] = _agent(8, 2)  # a second Tier 2, idle, outside Tier 1's reporting line
    target, _ = routing.next_up(org, {"agent_id": 1, "tier": 1, "priority": "major"}, {2: 5})
    assert target is not None and target["id"] == 2, "its own manager, though busier"


def test_an_advisor_in_the_chain_is_asked_and_passed() -> None:
    org = _org()
    org[2] = {**org[2], "advises": True}
    target, advisors = routing.next_up(org, {"agent_id": 1, "tier": 1, "priority": "major"})
    assert target is not None and target["tier"] == 3
    assert [a["id"] for a in advisors] == [2]


async def _case(store: Store, severity: str = "minor") -> int:
    now = time.time()
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device="10.0.0.1", ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.noc_case_set_fields(sid, {"priority": severity}, now, "test")
        await store.commit()
    await case_loop.tick(store)
    return sid


async def _hire(store: Store, name: str, tier: int, **fields: Any) -> int:
    async with store.lock:
        aid = await store.noc_create_agent(
            {
                "name": name,
                "role": "engineer",
                "title": "",
                "tier": tier,
                "adapter": "external",
                "entry": bool(fields.pop("entry", False)),
                **fields,
            },
            time.time(),
            "test",
        )
        await store.commit()
    return int(aid)


async def test_the_loop_routes_by_priority_and_climbs_a_case_that_turned_critical(
    store: Store,
) -> None:
    tier2 = await _hire(store, "Orion", 2)
    tier1 = await _hire(store, "Vega", 1, entry=True, reports_to=tier2)
    minor = await _case(store, "minor")
    critical = await _case(store, "critical")
    await agent_loop.tick(store)
    async with store.reading():
        a = await store.noc_case(minor)
        b = await store.noc_case(critical)
    assert a is not None and a["agent_id"] == tier1 and a["tier"] == 1
    assert b is not None and b["agent_id"] == tier2 and b["tier"] == 2
    async with store.lock:
        await store.noc_case_set_fields(minor, {"priority": "critical"}, time.time(), "test")
        await store.commit()
    await agent_loop.tick(store)
    async with store.reading():
        a = await store.noc_case(minor)
    assert a is not None and a["agent_id"] == tier2 and a["tier"] == 2, "it climbed to Tier 2"


async def test_a_case_that_turns_critical_stays_with_tier_one_when_nobody_works_above(
    store: Store,
) -> None:
    """ADR #533: with no Tier 2, the climb for criticality sent the case to the people at once —
    and the people's cases are never routed to an agent again."""
    tier1 = await _hire(store, "Vega", 1, entry=True)
    critical = await _case(store, "critical")
    minor = await _case(store, "minor")
    await agent_loop.tick(store)
    async with store.lock:
        await store.noc_case_set_fields(minor, {"priority": "critical"}, time.time(), "test")
        await store.commit()
    await agent_loop.tick(store)
    async with store.reading():
        a = await store.noc_case(critical)
        b = await store.noc_case(minor)
    for case in (a, b):
        assert case is not None and case["agent_id"] == tier1 and not case["with_people"]


async def test_the_climb_for_criticality_honours_the_customer(store: Store) -> None:
    """The loop's own reading of a routed case carries its customer, so a Tier 2 hired for
    another customer is not counted as someone who would take it."""
    async with store.reading():
        routed = await store.noc_cases_routed()
    assert routed == [] or "customer_id" in routed[0]
    tier1 = await _hire(store, "Vega", 1, entry=True)
    sid = await _case(store, "minor")
    await agent_loop.tick(store)
    async with store.reading():
        routed = await store.noc_cases_routed()
    assert [(r["situation_id"], r["agent_id"]) for r in routed] == [(sid, tier1)]
    assert "customer_id" in routed[0]


async def test_the_owner_is_the_agent_the_case_is_with(store: Store) -> None:
    """ADR #568, seen while filming: a case reassigned from one agent to another went on naming
    the first as its owner — who could still resolve it, and the second could not."""
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    clients: dict[str, httpx.AsyncClient] = {}
    ids: dict[str, int] = {}
    try:
        for name in ("Vega", "Orion"):
            made = await admin.post(
                "/api/noc/agents", json={"name": name, "role": "engineer", "adapter": "external"}
            )
            assert made.status_code == 200, made.text
            ids[name] = int(made.json()["agent"]["id"])
            clients[name] = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=cast(Any, app)),
                base_url="http://testserver",
                headers={"Authorization": f"Bearer {made.json()['token']}"},
            )
        sid = await _case(store)
        url = f"/api/noc/cases/{sid}"

        async def owner() -> str | None:
            now_with = (await admin.get(url)).json()["owner"]
            return None if now_with is None else str(now_with["name"])

        assert (
            await admin.post(f"{url}/assign", json={"agent_id": ids["Vega"]})
        ).status_code == 200
        assert await owner() is None, "routed, not taken"
        assert (await clients["Vega"].post(f"{url}/take", json={})).status_code == 200
        assert await owner() == "Vega"

        moved = await admin.post(f"{url}/assign", json={"agent_id": ids["Orion"]})
        assert moved.json()["owner"]["name"] == "Orion" and moved.json()["status"] == "working"
        done = {"cause": "carrier_fiber_cut", "solution": "Spliced."}
        assert (await clients["Vega"].post(f"{url}/resolve", json=done)).status_code == 403
        assert (await clients["Orion"].get(url)).json()["owner"]["you"] is True

        # A person who took it stays its owner while an agent helps.
        assert (await admin.post(f"{url}/take", json={})).status_code == 200
        mine = await owner()
        assert (
            await admin.post(f"{url}/assign", json={"agent_id": ids["Vega"]})
        ).status_code == 200
        assert await owner() == mine != "Vega"

        # Waiting on someone and handed to the people: no agent owns it any more.
        async with store.lock:
            await store.noc_case_move(
                sid, "pending_customer", time.time(), "test", owner=("token:1", "Vega", "agent")
            )
            await store.noc_case_assign(sid, None, time.time(), with_people=True)
            await store.commit()
        assert await owner() is None
    finally:
        for client in (admin, *clients.values()):
            await client.aclose()
