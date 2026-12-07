"""A closed case is frozen (ADR #524): kept as it was, in the database, and nothing more is done.

* every act on it — a post, an email, the customer update (saved or sent), routing, a climb, a
  take — is a 409 naming why, and the console is told: ``frozen``, no actions, nothing to post;
* the database refuses a change to the row and a new post, summary or queue cycle under it, so a
  path added later cannot grow a record a customer may already have read;
* the next update is a met milestone once the case is concluded (ADR #524's companion change).
"""

from __future__ import annotations

import time

import asyncpg
import pytest

from netcorenoc.engine.noc import case_loop, cases
from netcorenoc.store import Store

import authutil
import util

COMPLETE = {
    "title": "Fiber cut core-1 → core-2",
    "description": "LOS on 1/1/3 at 10.0.0.1 since 09:12.",
    "executive_summary": "Link down between two core sites",
    "current_analysis": "Carrier confirmed a cut.",
    "noc_next_step": "Wait for the splice.",
    "customer_next_step": "Nothing.",
}


async def _closed_case(store: Store) -> tuple[int, object]:
    now = time.time()
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device="10.0.0.1", ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.commit()
    await case_loop.tick(store)
    _engine, _queue, app = await authutil.make_env(store)
    editor = await authutil.client_as(app, "editor")
    try:
        assert (await editor.post(f"/api/noc/cases/{sid}/take")).status_code == 200
        future = {**COMPLETE, "next_update_at": time.time() + 600}
        saved = await editor.post(f"/api/noc/cases/{sid}", json=future)
        assert saved.status_code == 200, saved.text
        done = await editor.post(
            f"/api/noc/cases/{sid}/resolve",
            json={"cause": "carrier_fiber_cut", "solution": "Spliced."},
        )
        assert done.status_code == 200, done.text
        resolved = (await editor.get(f"/api/noc/cases/{sid}")).json()
        assert resolved["cadence"]["concluded"] and not resolved["cadence"]["overdue"]
    finally:
        await editor.aclose()
    await case_loop.tick(store, now=lambda: time.time() + 2 * 86400)
    return sid, app


async def test_every_act_on_a_closed_case_is_refused_and_the_console_is_told(
    store: Store,
) -> None:
    sid, app = await _closed_case(store)
    admin = await authutil.client_as(app, "admin")
    try:
        case = (await admin.get(f"/api/noc/cases/{sid}")).json()
        assert case["status"] == "closed" and case["frozen"] is True
        assert case["actions"] == [], "nothing is offered"
        assert case["cadence"]["concluded"], "the next update is met"
        feed = (await admin.get(f"/api/noc/cases/{sid}/feed")).json()
        assert feed["frozen"] is True and feed["can_post"] == []
        before = len(feed["posts"])
        for path, body in (
            (f"/api/noc/cases/{sid}/feed", {"body": "one more thing", "visibility": "internal"}),
            (f"/api/noc/cases/{sid}/feed", {"body": "hello", "visibility": "all"}),
            (f"/api/noc/cases/{sid}/customer-update", {"version": case["version"]}),
            (f"/api/noc/cases/{sid}", {"title": "rewritten", "version": case["version"]}),
            (f"/api/noc/cases/{sid}/take", {}),
            (f"/api/noc/cases/{sid}/escalate", {"reason": "x"}),
            (f"/api/noc/cases/{sid}/assign", {"agent_id": None}),
            (
                f"/api/noc/cases/{sid}/email",
                {"to": ["noc@example.com"], "subject": "x", "text": "x"},
            ),
        ):
            refused = await admin.post(path, json=body)
            assert refused.status_code == 409, (path, refused.status_code, refused.text)
        after = (await admin.get(f"/api/noc/cases/{sid}/feed")).json()
        assert len(after["posts"]) == before, "the feed is as it was"
        again = (await admin.get(f"/api/noc/cases/{sid}")).json()
        assert again["title"] == case["title"] and again["version"] == case["version"]
    finally:
        await admin.aclose()


async def test_the_database_keeps_a_closed_case_as_it_was(store: Store) -> None:
    sid, _app = await _closed_case(store)
    async with store.lock:
        with pytest.raises(asyncpg.exceptions.RestrictViolationError):
            await store.noc_post(
                sid,
                {"ref": "system", "name": "x", "kind": "system", "role": None},
                visibility="internal",
                kind="event",
                body="after the fact",
                now=time.time(),
            )
        await store.rollback()
    async with store.lock:
        with pytest.raises(asyncpg.exceptions.RestrictViolationError):
            await store.noc_case_set_fields(sid, {"title": "rewritten"}, time.time(), "x")
        await store.rollback()
    async with store.reading():
        case = await store.noc_case(sid)
    assert case is not None and case["status"] in cases.FROZEN
