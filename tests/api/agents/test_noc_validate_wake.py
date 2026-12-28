"""A case whose situation clears while an agent holds it wakes that agent to confirm (ADR #521).

In the CaboHOC lab the span came back, its alarms cleared, the case moved to "Validate
resolution" — and nobody was told: the agent that held it slept, and the carrier's email that
followed woke nobody either.
"""

from __future__ import annotations

import time

from netcorenoc.api.agents import agent_tools
from netcorenoc.engine.noc import case_loop, case_ops, evidence
from netcorenoc.engine.noc.readings import Reading
from netcorenoc.store import Store

import authutil
import util


async def test_the_agent_holding_the_case_is_woken_to_confirm_it(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post(
            "/api/noc/agents",
            json={
                "name": "Kai",
                "role": "engineer",
                "adapter": "webhook",
                "adapter_config": {"url": "https://agents.example/wake"},
            },
        )
        assert made.status_code == 200, made.text
        agent_id = int(made.json()["agent"]["id"])
        now = time.time()
        async with store.lock:
            sid = await store.create_situation(now, None)
            alarm = await store.ingest(util.event(device="10.0.0.1", ts=now))
            await store.add_alarm_to_situation(sid, alarm.alarm_id)
            await store.promote_situation(sid, now, "promote")
            await store.noc_case_open(sid, now)
            await store.commit()
        await case_loop.tick(store)
        assert (
            await admin.post(f"/api/noc/cases/{sid}/assign", json={"agent_id": agent_id})
        ).status_code == 200
        async with store.lock:
            await store.conn.execute(
                "UPDATE noc_agent_run SET status = 'succeeded' WHERE agent_id = ?", (agent_id,)
            )
            await case_ops.validate(store, sid, time.time(), "every alarm cleared")
            await store.commit()
            runs = await store.noc_agent_runs(agent_id)
            posts = await store.noc_posts(sid)
            case = await store.noc_case(sid)
    finally:
        await admin.aclose()
    assert runs[0]["status"] == "queued" and runs[0]["situation_id"] == sid
    assert any("Kai is woken to confirm it" in p["body"] for p in posts)
    assert case is not None and case["status"] == "validate"
    told = agent_tools.first_message(dict(runs[0]), case)
    assert "Confirm on the devices" in told
    # A person who writes while it waits for validation is heard too.
    async with store.lock:
        await store.conn.execute(
            "UPDATE noc_agent_run SET status = 'succeeded' WHERE agent_id = ?", (agent_id,)
        )
        await store.commit()
    viewer = await authutil.client_as(app, "viewer")
    try:
        said = await viewer.post(
            f"/api/noc/cases/{sid}/feed", json={"body": "Is it really back?", "visibility": "all"}
        )
        assert said.status_code == 200, said.text
    finally:
        await viewer.aclose()
    async with store.reading():
        again = await store.noc_agent_runs(agent_id)
    assert again[0]["status"] == "queued", "the customer's question wakes the agent"


async def test_the_agent_hears_of_the_other_cases_on_its_devices(store: Store) -> None:
    """ADR #521: the lab's customer reported alarms on a node a second case was about; the agent,
    told only of its own case, called them a transient."""
    _e, _q, _app = await authutil.make_env(store)
    now = time.time()
    async with store.lock:
        sids = []
        for n, device in enumerate(("10.0.0.1", "10.0.0.1", "10.9.9.9")):
            sid = await store.create_situation(now, None)
            alarm = await store.ingest(util.event(device=device, instance=f"i{n}", ts=now))
            await store.add_alarm_to_situation(sid, alarm.alarm_id)
            await store.promote_situation(sid, now, "promote")
            await store.noc_case_open(sid, now)
            sids.append(sid)
        await store.commit()
    run = {"id": 1, "situation_id": sids[0], "trigger": "mention"}
    case = await agent_tools.briefing(store, run)
    assert case is not None
    assert [n["situation_id"] for n in case["neighbours"]] == [sids[1]], "same device only"
    told = agent_tools.first_message(run, case)
    assert f"LIVE NOW on these same devices: case #{sids[1]}" in told
    assert "every port" in told


async def test_the_agent_is_told_what_the_routines_already_measured(store: Store) -> None:
    """Seen in the lab: the routine had just brought the OTDR trace, and the agent, told only that
    the automated checks had ended, asked for a second scan."""
    _e, _q, _app = await authutil.make_env(store)
    now, host = time.time(), "10.0.0.1"
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device=host, ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.commit()
        for osnr in (18.0, 21.5):
            read = [
                Reading("osnr", "OSNR", osnr, "dB", low=24, host=host),
                Reading("end", "Fibre ends at", 51.4, "km", host=host),
            ]
            await evidence.put(store, sid, "Automated check.", now, case_ops.SYSTEM, readings=read)
        await store.commit()
    run = {"id": 1, "situation_id": sid, "trigger": "assignment"}
    case = await agent_tools.briefing(store, run)
    said = agent_tools.first_message(run, case)
    assert "10.0.0.1: OSNR 21.5 dB, below 24 · Fibre ends at 51.4 km." in said, "the last of each"


async def test_the_noc_is_asked_once_whether_a_fault_is_over(store: Store) -> None:
    """ADR #601: the lab's agent took the case to confirm it, and was woken without end."""
    _e, _q, app = await authutil.make_env(store)
    now = time.time()
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device="10.0.0.1", ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.commit()
    await case_loop.tick(store)
    admin = await authutil.client_as(app, "admin")
    try:
        assert (await admin.post(f"/api/noc/cases/{sid}/take", json={})).status_code == 200
        async with store.lock:
            await store.conn.execute(
                "UPDATE situation SET status = 'resolved', resolution = 'self_cleared', "
                "closed_at = ? WHERE id = ?",
                (time.time(), sid),
            )
            await store.commit()
        assert (await case_loop.tick(store))["validate"] == 1
        # Taken to be confirmed, it stays where its owner put it; and so it does in the queue.
        taken = await admin.post(f"/api/noc/cases/{sid}/take", json={})
        assert taken.json()["status"] == "working"
        assert (await case_loop.tick(store))["validate"] == 0
        assert (await admin.post(f"/api/noc/cases/{sid}/release", json={})).status_code == 200
        assert (await case_loop.tick(store))["resolved"] == 0
        async with store.reading():
            case = await store.noc_case(sid)
            asked = [p for p in await store.noc_posts(sid) if "The situation resolved" in p["body"]]
        assert case is not None and case["status"] == "queue" and len(asked) == 1
        # Whoever is given it next is told that its fault is over.
        case = await agent_tools.briefing(store, {"situation_id": sid, "trigger": "assignment"})
        told = agent_tools.first_message({"id": 9, "trigger": "assignment"}, case)
        assert "Confirm on the devices" in told
    finally:
        await admin.aclose()


async def test_a_case_set_to_wait_that_nobody_took_resolves_by_itself(store: Store) -> None:
    """ADR #601. A routine set it to wait; its alarms cleared, and nobody was there to ask."""
    _e, _q, _app = await authutil.make_env(store)
    now = time.time()
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device="10.0.0.1", ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.noc_case_move(sid, "pending_connectivity", now, "system")
        await store.conn.execute(
            "UPDATE situation SET status = 'resolved', resolution = 'self_cleared', closed_at = ? "
            "WHERE id = ?",
            (now, sid),
        )
        await store.commit()
    counts = await case_loop.tick(store)
    assert (counts["resolved"], counts["validate"]) == (1, 0)
