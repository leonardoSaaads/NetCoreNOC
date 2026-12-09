"""ADR #539: a routine's draft, kept on the server while its author checks it.

`noc_check_playbook` keeps the tree it checked and answers its `draft_id`; a fix is a JSON merge
patch on it, and a write names the draft instead of sending the tree again. A change to a routine
starts from the routine itself. A draft is its author's alone, kept a day, at most 20 an author;
an update from a draft refuses a routine that changed under it.
"""

from __future__ import annotations

import copy
import json
import time
from typing import Any

import test_noc_routines as routines

from netcorenoc.engine.noc import routine_draft
from netcorenoc.store import Store

import authutil

device_port = routines.device_port
CHECK = "/api/noc/playbooks/check"
FIXED = "show alarm list active-alarms type ALL"


async def _drafts(store: Store) -> list[dict[str, Any]]:
    async with store.reading():
        cur = await store.conn.execute(
            "SELECT id, owner_ref, playbook_id, base_version, document FROM noc_playbook_draft "
            "ORDER BY id"
        )
        return [dict(r) for r in await cur.fetchall()]


async def _audit(store: Store, action: str) -> list[dict[str, Any]]:
    async with store.reading():
        cur = await store.conn.execute(
            "SELECT details FROM audit_log WHERE action = ? ORDER BY id", (action,)
        )
        return [json.loads(r[0]) for r in await cur.fetchall()]


def _unsafe(name: str) -> dict[str, Any]:
    doc = copy.deepcopy(routines._routine(name))
    doc["steps"]["alarms"]["do"]["ssh"]["command"] = "configure terminal"
    return doc


async def test_a_routine_is_sent_once_fixed_by_patches_and_stored_by_its_draft(
    store: Store, device_port: int
) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    estate = await routines._estate(store, app, device_port)
    agent = routines._as(app, estate["keys"][1])
    try:
        first = await agent.post(CHECK, json={"document": _unsafe("Alarm gone")})
        assert first.status_code == 200, first.text
        refused = first.json()
        assert not refused["valid"] and refused["error"].startswith("steps.alarms.do.ssh.command")
        draft_id = refused["draft_id"]
        assert "playbook_id" not in refused, "a new routine's draft changes none"

        patch = {"steps": {"alarms": {"do": {"ssh": {"command": FIXED}}}}}
        fixed = await agent.post(CHECK, json={"draft_id": draft_id, "patch": patch})
        assert fixed.status_code == 200, fixed.text
        assert fixed.json()["valid"] and fixed.json()["draft_id"] == draft_id, "the same draft"
        kept = await _drafts(store)
        assert len(kept) == 1 and json.loads(kept[0]["document"]) == routines._routine("Alarm gone")
        assert kept[0]["owner_ref"].startswith("token:") and kept[0]["playbook_id"] is None

        renamed = await agent.post(
            CHECK, json={"draft_id": draft_id, "patch": {"name": "Alarm already gone"}}
        )
        assert renamed.json()["valid"], renamed.text

        made = await agent.post("/api/noc/playbooks", json={"draft_id": draft_id})
        assert made.status_code == 200, made.text
        assert made.json()["name"] == "Alarm already gone"
        assert made.json()["document"]["steps"]["alarms"]["do"]["ssh"]["command"] == FIXED
        assert await _drafts(store) == [], "a stored draft is dropped with the write"
        assert (await _audit(store, "noc.playbook.create"))[-1]["draft"] == draft_id

        again = await agent.post("/api/noc/playbooks", json={"draft_id": draft_id})
        assert again.status_code == 404 and "no such draft" in again.json()["detail"]
    finally:
        await agent.aclose()


async def test_a_change_starts_from_the_routine_and_never_undoes_one_made_under_it(
    store: Store, device_port: int
) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    estate = await routines._estate(store, app, device_port)
    lead = await authutil.client_as(app, "admin")
    agent = routines._as(app, estate["keys"][1])
    try:
        made = await lead.post(
            "/api/noc/playbooks",
            json={"document": routines._routine("Link down"), "customer_id": estate["acme"]},
        )
        assert made.status_code == 200, made.text
        pid = made.json()["id"]
        other = (
            await lead.post("/api/noc/playbooks", json={"document": routines._routine("Other")})
        ).json()["id"]

        patch = {"description": "Reach before anything else."}
        checked = await agent.post(CHECK, json={"playbook_id": pid, "patch": patch})
        assert checked.status_code == 200, checked.text
        assert checked.json()["valid"] and checked.json()["playbook_id"] == pid
        draft_id = checked.json()["draft_id"]
        assert (await _drafts(store))[0]["base_version"] == 1

        wrong = await agent.post(f"/api/noc/playbooks/{other}", json={"draft_id": draft_id})
        assert wrong.status_code == 400 and f"routine {pid}" in wrong.json()["detail"]

        # A lead changes the routine while the agent's draft waits.
        moved = await lead.post(
            f"/api/noc/playbooks/{pid}",
            json={"document": routines._routine("Link down, v2"), "note": "renamed"},
        )
        assert moved.status_code == 200 and moved.json()["version"] == 2
        stale = await agent.post(f"/api/noc/playbooks/{pid}", json={"draft_id": draft_id})
        assert stale.status_code == 409, stale.text
        assert "version 1, now 2" in stale.json()["detail"]
        assert (await agent.get(f"/api/noc/playbooks/{pid}")).json()["name"] == "Link down, v2"

        fresh = await agent.post(CHECK, json={"playbook_id": pid, "patch": patch})
        note = "Reach first: case 41 was a dead path"
        improved = await agent.post(
            f"/api/noc/playbooks/{pid}", json={"draft_id": fresh.json()["draft_id"], "note": note}
        )
        assert improved.status_code == 200, improved.text
        body = improved.json()
        assert body["version"] == 3 and body["name"] == "Link down, v2", "the lead's change kept"
        assert body["document"]["description"] == "Reach before anything else."
        assert body["customer_id"] == estate["acme"], "the routine's customer, kept"
        assert (await _audit(store, "noc.playbook.update"))[-1] == {
            "version": 3,
            "note": note,
            "draft": fresh.json()["draft_id"],
        }
        mine = [d for d in await _drafts(store) if d["id"] == fresh.json()["draft_id"]]
        assert mine == [], "the stored draft is gone; the stale one waits out its day"

        itself = await agent.post(
            CHECK,
            json={
                "playbook_id": pid,
                "patch": {"steps": {"alarms": {"do": {"routine": {"id": pid}, "ssh": None}}}},
            },
        )
        assert itself.json() == {
            "valid": False,
            "error": "a routine may not call itself",
            "draft_id": itself.json()["draft_id"],
            "playbook_id": pid,
        }
    finally:
        await lead.aclose()
        await agent.aclose()


async def test_a_draft_is_its_authors_alone(store: Store, device_port: int) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    estate = await routines._estate(store, app, device_port)
    lead = await authutil.client_as(app, "admin")
    tier1, tier2 = routines._as(app, estate["keys"][1]), routines._as(app, estate["keys"][2])
    try:
        high = await lead.post(
            "/api/noc/playbooks", json={"document": routines._routine("Core"), "tier": 2}
        )
        hid = high.json()["id"]
        assert (await tier1.post(CHECK, json={"playbook_id": hid})).status_code == 404, (
            "a routine above the caller's tier is not one to start a draft from"
        )
        theirs = await tier2.post(CHECK, json={"playbook_id": hid})
        assert theirs.json()["valid"], theirs.text
        draft_id = theirs.json()["draft_id"]
        for stranger in (tier1, lead):
            looked = await stranger.post(CHECK, json={"draft_id": draft_id})
            assert looked.status_code == 404 and "no such draft" in looked.json()["detail"]
            stored = await stranger.post("/api/noc/playbooks", json={"draft_id": draft_id})
            assert stored.status_code == 404, stored.text
            replaced = await stranger.post(
                CHECK, json={"draft_id": draft_id, "document": routines._routine("Mine")}
            )
            assert replaced.status_code == 404
        kept = await _drafts(store)
        assert [json.loads(d["document"])["name"] for d in kept] == ["Core"], "nothing overwritten"
    finally:
        for client in (lead, tier1, tier2):
            await client.aclose()


async def test_what_a_check_and_a_write_refuse(store: Store, device_port: int) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    await routines._estate(store, app, device_port)
    lead = await authutil.client_as(app, "admin")
    doc = routines._routine("Alarm gone")
    try:
        for body in (
            {},
            {"document": doc, "patch": {"name": "x"}},
            {"playbook_id": 1, "draft_id": 1},
            {"playbook_id": 1, "document": doc},
            {"document": doc, "tier": 5},
        ):
            assert (await lead.post(CHECK, json=body)).status_code == 422, body
        for body in ({}, {"document": doc, "draft_id": 1}):
            assert (await lead.post("/api/noc/playbooks", json=body)).status_code == 422, body

        first = (await lead.post(CHECK, json={"document": doc})).json()
        big = {"description": "x" * 70_000}  # within the request's limit, over a routine's
        over = await lead.post(CHECK, json={"draft_id": first["draft_id"], "patch": big})
        assert over.status_code == 400 and "over 64 KiB" in over.json()["detail"], over.text
        assert json.loads((await _drafts(store))[0]["document"]) == doc, (
            "a refused patch: none kept"
        )
    finally:
        await lead.aclose()


async def test_an_author_keeps_twenty_drafts_for_a_day(store: Store) -> None:
    owner, other = "token:7", "user:1"
    day = routine_draft.TTL_S
    now = time.time()

    async def save(who: str, at: float, draft_id: int | None = None) -> int | None:
        async with store.lock:
            saved = await store.noc_draft_save(
                draft_id,
                who,
                '{"name":"x"}',
                at,
                keep=routine_draft.MAX_DRAFTS,
                fresh_after=at - day,
            )
            await store.commit()
        return saved

    stale = await save(other, now - 2 * day)
    ids = [await save(owner, now - 100 + i) for i in range(routine_draft.MAX_DRAFTS + 1)]
    kept = {d["id"] for d in await _drafts(store)}
    assert ids[0] not in kept and set(ids[1:]) <= kept, "the oldest beyond twenty goes"
    assert stale not in kept, "a draft untouched for a day goes"
    newest = ids[-1]
    assert newest is not None
    async with store.reading():
        assert await store.noc_draft(newest, owner, now - day) is not None
        assert await store.noc_draft(newest, other, now - day) is None, "the owner's alone"
        assert await store.noc_draft(newest, owner, now + 1) is None, "past its day"
    assert await save(other, now, draft_id=newest) is None, "another's draft is not replaced"
