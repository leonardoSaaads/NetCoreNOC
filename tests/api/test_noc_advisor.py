"""An agent that advises (ADR #519): a Tier 2 supervisor that helps Tier 1 and never does its work.

* it is never an entry agent, and a case is never routed to it;
* its own token is refused every act that works a case — take, update, pending, resolve, email,
  delegate, escalate — and a credential or a command, whatever the route; it reads and posts;
* it is not offered the tools it would be refused;
* an escalation climbs past it — waking it to advise — to the next manager or the NOC team;
* an agent holding cases cannot be made an advisor until they are handed over.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from netcorenoc.engine.noc import case_loop
from netcorenoc.store import Store

import authutil
import util

WEBHOOK = {"adapter": "webhook", "adapter_config": {"url": "https://agents.example/wake"}}


async def _hire(admin: httpx.AsyncClient, name: str, **fields: Any) -> dict[str, Any]:
    body = {"name": name, "role": "engineer", **WEBHOOK, **fields}
    made = await admin.post("/api/noc/agents", json=body)
    assert made.status_code == 200, made.text
    return dict(made.json())


def _as(app: Any, token: str) -> httpx.AsyncClient:
    client = authutil.new_client(app)
    client.headers["Authorization"] = f"Bearer {token}"
    return client


async def _case(store: Store) -> int:
    now = time.time()
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device="10.0.0.1", ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.commit()
    await case_loop.tick(store)
    return sid


async def _org(admin: httpx.AsyncClient) -> tuple[dict[str, Any], dict[str, Any]]:
    """Orion advises at Tier 2; Vega, Tier 1, is the entry point and reports to it."""
    orion = await _hire(admin, "Orion", role="supervisor", tier=2, advises=True)
    vega = await _hire(admin, "Vega", entry=True, reports_to=orion["agent"]["id"])
    return orion, vega


async def test_an_advisor_is_no_entry_point_and_takes_no_case(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        both = await admin.post(
            "/api/noc/agents",
            json={"name": "X", "role": "supervisor", "entry": True, "advises": True, **WEBHOOK},
        )
        assert both.status_code == 400 and "not an entry agent" in both.json()["detail"]
        orion, _vega = await _org(admin)
        assert orion["agent"]["advises"] is True
        sid = await _case(store)
        routed = await admin.post(
            f"/api/noc/cases/{sid}/assign", json={"agent_id": orion["agent"]["id"]}
        )
        assert routed.status_code == 409 and "advises" in routed.json()["detail"]
        advisor = _as(app, orion["token"])
        try:
            for path, body in (
                (f"/api/noc/cases/{sid}/take", {}),
                (f"/api/noc/cases/{sid}/resolve", {"cause": "x", "solution": "y"}),
                (f"/api/noc/cases/{sid}/escalate", {"reason": "x"}),
                ("/api/noc/exec", {"secret_id": 1, "host": "10.0.0.1", "command": "show alarms"}),
            ):
                refused = await advisor.post(path, json=body)
                assert refused.status_code == 403, (path, refused.text)
                assert "advises" in refused.json()["detail"], path
            said = await advisor.post(
                f"/api/noc/cases/{sid}/feed",
                json={
                    "body": "Check the Rx power before you believe the provider.",
                    "visibility": "internal",
                },
            )
            assert said.status_code == 200, said.text
            listed = await advisor.post(
                "/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            )
            names = {t["name"] for t in listed.json()["result"]["tools"]}
            assert {"noc_post_to_case", "noc_case_feed", "noc_get_case"} <= names
            assert not names & {
                "noc_take_case",
                "noc_resolve_case",
                "noc_update_case",
                "noc_send_case_email",
                "noc_exec",
            }
        finally:
            await advisor.aclose()
    finally:
        await admin.aclose()


async def test_an_escalation_climbs_past_the_advisor_and_wakes_it(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        orion, vega = await _org(admin)
        sid = await _case(store)
        assigned = await admin.post(
            f"/api/noc/cases/{sid}/assign", json={"agent_id": vega["agent"]["id"]}
        )
        assert assigned.status_code == 200, assigned.text
        tier1 = _as(app, vega["token"])
        try:
            assert (await tier1.post(f"/api/noc/cases/{sid}/take")).status_code == 200
            up = await tier1.post(f"/api/noc/cases/{sid}/escalate", json={"reason": "LOS persists"})
            assert up.status_code == 200, up.text
        finally:
            await tier1.aclose()
        assert up.json()["with_people"] is True and up.json()["agent"] is None
        async with store.reading():
            runs = await store.noc_agent_runs(int(orion["agent"]["id"]))
            posts = await store.noc_posts(sid)
        assert [(r["trigger"], r["situation_id"]) for r in runs] == [("escalation", sid)]
        assert any("Orion was asked to advise: LOS persists" in p["body"] for p in posts)
    finally:
        await admin.aclose()


async def test_an_agent_holding_cases_is_not_made_an_advisor(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        vega = await _hire(admin, "Vega", entry=True)
        sid = await _case(store)
        assert (
            await admin.post(f"/api/noc/cases/{sid}/assign", json={"agent_id": vega["agent"]["id"]})
        ).status_code == 200
        changed = await admin.post(
            f"/api/noc/agents/{vega['agent']['id']}",
            json={"version": vega["agent"]["version"], "advises": True, "entry": False},
        )
        assert changed.status_code == 409, changed.text
        assert "hand them over" in changed.json()["detail"]
    finally:
        await admin.aclose()
