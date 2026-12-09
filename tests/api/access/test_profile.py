"""A person's profile: the Brief Summary, the read-only page and the feed's faces (ADR #533).

What is asserted, the refusals first:

* a Brief Summary is at most 600 characters, keeps its line breaks and nothing else unprintable,
  is sealed at rest like the name, and is audited as set — never its text;
* sending only a summary (or only an address) keeps the display name; clearing the summary is
  `null` or an empty string;
* `GET /api/people/{uid}` is read-only and follows the photo's rule: your own always, someone
  else's only for a role that sees people — a viewer's refusal is the same 404 as no such person,
  and the profile never carries an address;
* a person's post on a NOC case carries their photo's digest, so the feed draws their face.
"""

from __future__ import annotations

import time
from typing import Any

from test_people import _upload, png

from netcorenoc.engine.noc import case_loop
from netcorenoc.store import Store

import authutil
import util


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


async def _summary_column(store: Store, uid: int) -> Any:
    async with store.lock:
        cur = await store.conn.execute("SELECT summary FROM app_user WHERE id=?", (uid,))
        row = await cur.fetchone()
    assert row is not None
    return row[0]


async def test_a_brief_summary_is_capped_cleaned_sealed_and_keeps_the_name(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    editor = await authutil.client_as(app, "editor")
    try:
        uid = (await editor.get("/api/me")).json()["user_id"]
        named = await editor.post("/api/me/profile", json={"display_name": "Ana Souza"})
        assert named.status_code == 200, named.text
        too_long = await editor.post("/api/me/profile", json={"summary": "x" * 601})
        assert too_long.status_code == 422
        text = "Transport engineer.\x07\n\n\n\nOn call\ton Mondays."
        set_ = await editor.post("/api/me/profile", json={"summary": text})
        assert set_.status_code == 200, set_.text
        me = (await editor.get("/api/me")).json()
        assert me["summary"] == "Transport engineer.\n\nOn call on Mondays."
        assert me["display_name"] == "Ana Souza", "a summary alone must not clear the name"
        stored = await _summary_column(store, uid)
        assert stored is not None and "Transport engineer" not in str(stored), "sealed at rest"
        exactly = await editor.post("/api/me/profile", json={"summary": "y" * 600})
        assert exactly.status_code == 200, exactly.text
        cleared = await editor.post("/api/me/profile", json={"summary": ""})
        assert cleared.status_code == 200, cleared.text
        assert (await editor.get("/api/me")).json()["summary"] is None
        assert await _summary_column(store, uid) is None
        assert (await editor.get("/api/me")).json()["display_name"] == "Ana Souza"
        async with store.lock:
            cur = await store.conn.execute(
                "SELECT details FROM audit_log WHERE action='profile.update' ORDER BY id"
            )
            details = [str(r[0]) for r in await cur.fetchall()]
        assert any("summary_set" in d for d in details), details
        assert not any("Transport engineer" in d for d in details), "the text is not audited"
    finally:
        await editor.aclose()


async def test_a_profile_is_read_only_and_follows_the_photo_rule(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    editor = await authutil.client_as(app, "editor")
    viewer = await authutil.client_as(app, "viewer")
    try:
        editor_id = (await editor.get("/api/me")).json()["user_id"]
        viewer_id = (await viewer.get("/api/me")).json()["user_id"]
        await viewer.post("/api/me/profile", json={"summary": "Night shift."})
        seen = await editor.get(f"/api/people/{viewer_id}")
        assert seen.status_code == 200, seen.text
        body = seen.json()
        assert body["summary"] == "Night shift." and body["you"] is False
        assert body["role"] == "viewer" and "email" not in body
        own = await viewer.get(f"/api/people/{viewer_id}")
        assert own.status_code == 200 and own.json()["you"] is True
        # Refused exactly as an absent person is: not a way to enumerate accounts.
        refused = await viewer.get(f"/api/people/{editor_id}")
        absent = await viewer.get("/api/people/999999")
        assert refused.status_code == absent.status_code == 404
        assert refused.json() == absent.json()
        assert (await editor.get("/api/people/999999")).status_code == 404
        # Read-only: there is no write on this path.
        assert (await editor.post(f"/api/people/{viewer_id}", json={})).status_code == 405
    finally:
        await editor.aclose()
        await viewer.aclose()


async def test_a_persons_post_on_a_case_carries_their_photo(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        assert (await _upload(admin, "/api/me/avatar", png(64, 64))).status_code == 200
        digest = (await admin.get("/api/me")).json()["avatar"]
        assert digest
        sid = await _case(store)
        said = await admin.post(
            f"/api/noc/cases/{sid}/feed", json={"body": "Looking at it.", "visibility": "all"}
        )
        assert said.status_code == 200, said.text
        posts = (await admin.get(f"/api/noc/cases/{sid}/feed")).json()["posts"]
        mine = [p for p in posts if p["author"] and p["author"]["you"]]
        assert mine, posts
        assert mine[0]["author"]["avatar"] == digest
        assert mine[0]["author"]["user_id"] == (await admin.get("/api/me")).json()["user_id"]
    finally:
        await admin.aclose()


def test_the_profile_models_are_re_exported_by_identity() -> None:
    """Split off `models.py` at the 400-line guard (ADR #533): one definition of each bound."""
    from netcorenoc.api import models
    from netcorenoc.api.models import people as models_people

    assert models.ProfileIn is models_people.ProfileIn and models.UserIn is models_people.UserIn
    assert models.MAX_SUMMARY == models_people.MAX_SUMMARY == 600
