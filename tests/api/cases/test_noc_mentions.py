"""Mentions in a case's feed (ADR #518), through the real routes.

* `@[Name](agent:ID)` wakes a working agent about the case (a run of trigger `mention`); a paused
  one is not woken, and the answer says why;
* `@[Name](user:ID)` puts the mention under that person's bell until they read it — never the
  author's own, and never one on a post the person may not read;
* a name that names nobody is refused before anything is written;
* a viewer, who is not shown who people are, mentions the NOC's agents only — and is offered them
  as "NOC agent", never by name.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from netcorenoc.api.agents import agent_tools
from netcorenoc.engine.noc import case_loop, feed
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


async def _uid(store: Store, role: str) -> int:
    async with store.reading():
        user = await store.get_user_by_name(authutil.ROLE_USER[role])
    assert user is not None
    return int(user["id"])


async def _hire(admin: httpx.AsyncClient, name: str, adapter: str = "webhook") -> dict[str, Any]:
    config = {"url": "https://agents.example/wake"} if adapter == "webhook" else {}
    made = await admin.post(
        "/api/noc/agents",
        json={"name": name, "role": "engineer", "adapter": adapter, "adapter_config": config},
    )
    assert made.status_code == 200, made.text
    return dict(made.json()["agent"] if "agent" in made.json() else made.json())


def test_an_agents_twice_escaped_line_breaks_are_restored() -> None:
    assert feed.unescape("found:\\n- LOS\\n- OCI") == "found:\n- LOS\n- OCI"
    assert feed.unescape("a real\nbreak, and C:\\new kept") == "a real\nbreak, and C:\\new kept"


def test_the_parser_reads_each_mention_once() -> None:
    text = "@[Iara](agent:2) look — @[Ana Lima](user:7), @[Iara](agent:2) @[x](host:1) @[](user:3)"
    assert feed.mentions(text) == [("agent", 2, "Iara"), ("user", 7, "Ana Lima")]
    many = " ".join(f"@[u{n}](user:{n})" for n in range(1, 15))
    assert len(feed.mentions(many)) == feed.MAX_MENTIONS


async def test_a_mention_wakes_the_agent_and_rings_the_persons_bell(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    try:
        sid = await _case(store)
        agent = await _hire(admin, "Iara")
        admin_id = await _uid(store, "admin")
        editor_id = await _uid(store, "editor")
        offered = (await editor.get(f"/api/noc/cases/{sid}/mentionable")).json()["mentionable"]
        assert {"kind": "agent", "id": agent["id"]} in [
            {"kind": c["kind"], "id": c["id"]} for c in offered
        ]
        assert any(c["kind"] == "user" and c["id"] == admin_id for c in offered)
        body = (
            f"@[Iara](agent:{agent['id']}) please check the span; "
            f"@[adm](user:{admin_id}) FYI; @[me](user:{editor_id})"
        )
        sent = await editor.post(
            f"/api/noc/cases/{sid}/feed", json={"body": body, "visibility": "internal"}
        )
        assert sent.status_code == 200, sent.text
        assert sent.json()["mentioned"] == {
            "notified": [admin_id],
            "woken": [agent["id"]],
            "not_woken": [],
            "unmatched": [],
        }
        async with store.reading():
            runs = await store.noc_agent_runs(int(agent["id"]))
        assert [(r["trigger"], r["situation_id"], r["status"]) for r in runs] == [
            ("mention", sid, "queued")
        ]
        bell = (await admin.get("/api/me/mentions")).json()
        assert bell["unread"] == 1
        (mention,) = bell["mentions"]
        assert mention["situation_id"] == sid and not mention["read"]
        assert "mentioned you on case" in mention["text"]
        # The author's own name is not a mention of anyone.
        assert (await editor.get("/api/me/mentions")).json() == {"mentions": [], "unread": 0}
        read = await admin.post("/api/me/mentions/read", json={"ids": [mention["id"]]})
        assert read.json() == {"read": 1}
        assert (await admin.get("/api/me/mentions")).json()["unread"] == 0
    finally:
        await admin.aclose()
        await editor.aclose()


async def test_the_agent_is_told_what_the_post_that_woke_it_asks(store: Store) -> None:
    """F171, seen live: a mentioned agent told only to read the feed worked the case instead, and
    said it had done what the post asked. Its first message now quotes the post, as its task."""
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        sid = await _case(store)
        agent = await _hire(admin, "Iara")
        other = await _hire(admin, "Caio")
        asks = "check routine 2 with noc_check_playbook\nthen run it on xcvr 32"
        for body in (
            f"@[Iara](agent:{agent['id']}) {asks}",
            f"@[Caio](agent:{other['id']}) not for Iara",
        ):
            sent = await admin.post(
                f"/api/noc/cases/{sid}/feed", json={"body": body, "visibility": "internal"}
            )
            assert sent.status_code == 200, sent.text
        async with store.reading():
            (run,) = await store.noc_agent_runs(int(agent["id"]))
        brief = await agent_tools.briefing(store, dict(run))
        assert brief is not None and brief["asked"]["body"].endswith(asks)
        text = agent_tools.first_message(dict(run), brief)
        assert "what it asks is this run's task" in text
        assert "> then run it on xcvr 32" in text and "not for Iara" not in text
        assigned = agent_tools.first_message({**dict(run), "trigger": "assignment"}, brief)
        assert "this run's task" not in assigned, "only a mention is told what a post asks"
        # ADR #537, seen live: a mention's run cut short by a busy provider was resumed without
        # the post, and did the case's routine work instead. A resumed run is told it too.
        resumed = {**dict(run), "trigger": "resume"}
        again = await agent_tools.briefing(store, resumed)
        assert again is not None and again["asked"]["body"].endswith(asks)
        assert "> then run it on xcvr 32" in agent_tools.first_message(resumed, again)
    finally:
        await admin.aclose()


def test_a_mention_the_agent_answered_since_asks_nothing_more() -> None:
    """ADR #537: the post a run is told to do is one its agent has not answered on the feed."""
    asks = {
        "author_kind": "person",
        "author_ref": "user:1",
        "author_name": "Ana",
        "body": "@[Iara](agent:5) run routine 2",
    }
    answer = {"author_kind": "agent", "author_ref": "token:9", "author_name": "Iara", "body": "ok"}
    asked = agent_tools._asked([asks], 5, "token:9")
    assert asked == {"author": "Ana", "body": "@[Iara](agent:5) run routine 2"}
    assert agent_tools._asked([answer, asks], 5, "token:9") is None, "newest first: answered"
    assert agent_tools._asked([asks, answer], 5, "token:9") is not None, "asked again after"


async def test_a_paused_agent_is_not_woken_and_the_answer_says_so(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        sid = await _case(store)
        agent = await _hire(admin, "Nova")
        async with store.lock:
            await store.conn.execute(
                "UPDATE noc_agent SET status = 'paused' WHERE id = ?", (agent["id"],)
            )
            await store.commit()
        sent = await admin.post(
            f"/api/noc/cases/{sid}/feed",
            json={"body": f"@[Nova](agent:{agent['id']}) wake up", "visibility": "internal"},
        )
        assert sent.json()["mentioned"]["woken"] == []
        assert sent.json()["mentioned"]["not_woken"] == [
            {"id": agent["id"], "why": "Nova is paused"}
        ]
        async with store.reading():
            assert await store.noc_agent_runs(int(agent["id"])) == []
        mcp_only = await _hire(admin, "Lyra", adapter="external")
        sent = await admin.post(
            f"/api/noc/cases/{sid}/feed",
            json={"body": f"@[Lyra](agent:{mcp_only['id']}) see this", "visibility": "internal"},
        )
        assert sent.json()["mentioned"]["not_woken"] == [
            {"id": mcp_only["id"], "why": "Lyra comes over MCP on its own"}
        ]
    finally:
        await admin.aclose()


async def test_a_name_that_names_nobody_writes_nothing(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    editor = await authutil.client_as(app, "editor")
    try:
        sid = await _case(store)
        before = len((await editor.get(f"/api/noc/cases/{sid}/feed")).json()["posts"])
        refused = await editor.post(
            f"/api/noc/cases/{sid}/feed",
            json={"body": "@[ghost](user:999999) hello", "visibility": "internal"},
        )
        assert refused.status_code == 400
        assert "ghost" in refused.json()["detail"]
        after = len((await editor.get(f"/api/noc/cases/{sid}/feed")).json()["posts"])
        assert after == before
    finally:
        await editor.aclose()


async def test_a_mention_on_a_post_the_person_cannot_read_is_not_shown(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    try:
        sid = await _case(store)
        editor_id = await _uid(store, "editor")
        viewer_id = await _uid(store, "viewer")
        # A post specified for the viewer alone names the editor: the editor may not read it.
        sent = await admin.post(
            f"/api/noc/cases/{sid}/feed",
            json={
                "body": f"@[ed](user:{editor_id}) private note",
                "visibility": "specified",
                "readers": [viewer_id],
            },
        )
        assert sent.status_code == 200, sent.text
        assert (await editor.get("/api/me/mentions")).json() == {"mentions": [], "unread": 0}
    finally:
        await admin.aclose()
        await editor.aclose()


async def test_a_viewer_mentions_agents_only_and_never_sees_their_names(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        sid = await _case(store)
        agent = await _hire(admin, "Iara")
        offered = (await viewer.get(f"/api/noc/cases/{sid}/mentionable")).json()["mentionable"]
        assert offered and all(c["kind"] == "agent" for c in offered)
        assert {c["name"] for c in offered} == {"NOC agent"}
        admin_id = await _uid(store, "admin")
        refused = await viewer.post(
            f"/api/noc/cases/{sid}/feed",
            json={"body": f"@[adm](user:{admin_id}) answer me", "visibility": "all"},
        )
        assert refused.status_code == 403
        sent = await viewer.post(
            f"/api/noc/cases/{sid}/feed",
            json={"body": f"@[NOC agent](agent:{agent['id']}) status?", "visibility": "all"},
        )
        assert sent.status_code == 200, sent.text
        assert sent.json()["mentioned"]["woken"] == [agent["id"]]
    finally:
        await admin.aclose()
        await viewer.aclose()


async def test_a_viewer_is_not_told_who_mentioned_it(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        sid = await _case(store)
        viewer_id = await _uid(store, "viewer")
        sent = await admin.post(
            f"/api/noc/cases/{sid}/feed",
            json={"body": f"@[v](user:{viewer_id}) the span is back", "visibility": "all"},
        )
        assert sent.json()["mentioned"]["notified"] == [viewer_id]
        (mention,) = (await viewer.get("/api/me/mentions")).json()["mentions"]
        assert mention["text"].startswith(f"The NOC mentioned you on case #{sid}")
        assert authutil.ROLE_USER["admin"] not in mention["text"]
    finally:
        await admin.aclose()
        await viewer.aclose()


async def test_an_agent_is_not_woken_by_a_post_it_cannot_read(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        sid = await _case(store)
        agent = await _hire(admin, "Iara")
        editor_id = await _uid(store, "editor")
        sent = await admin.post(
            f"/api/noc/cases/{sid}/feed",
            json={
                "body": f"@[Iara](agent:{agent['id']}) private",
                "visibility": "specified",
                "readers": [editor_id],
            },
        )
        assert sent.json()["mentioned"]["woken"] == []
        assert "Specified" in sent.json()["mentioned"]["not_woken"][0]["why"]
    finally:
        await admin.aclose()


async def test_the_agent_working_the_case_is_offered_first(store: Store) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        sid = await _case(store)
        boss = await _hire(admin, "Atlas")
        worker = await _hire(admin, "Kai")
        assert (
            await admin.post(f"/api/noc/cases/{sid}/assign", json={"agent_id": worker["id"]})
        ).status_code == 200
        offered = (await viewer.get(f"/api/noc/cases/{sid}/mentionable")).json()["mentionable"]
        assert [c["id"] for c in offered][:1] == [worker["id"]], "the agent on the case first"
        assert offered[0]["title"].startswith("working this case")
        assert {c["id"] for c in offered} == {worker["id"], boss["id"]}
    finally:
        await admin.aclose()
        await viewer.aclose()


#: Who this author may mention: two people whose names overlap, an agent of two words, and two
#: agents a viewer is shown under one name.
CANDIDATES = [
    ("user", 7, "ana"),
    ("user", 8, "ana-maria"),
    ("agent", 2, "Iara"),
    ("agent", 3, "Vega L1"),
    ("agent", 4, "NOC agent"),
    ("agent", 5, "NOC agent"),
]


def test_a_name_typed_by_hand_is_the_mention_it_means() -> None:
    """ADR #568, seen while filming: `@Iara` typed without picking from the list told nobody."""
    for typed, read in {
        "@Iara please look": "@[Iara](agent:2) please look",
        "@iara, now": "@[Iara](agent:2), now",
        "ask (@vega l1) or @ana.": "ask (@[Vega L1](agent:3)) or @[ana](user:7).",
        "@ana-maria and @ana": "@[ana-maria](user:8) and @[ana](user:7)",
        "@[Iara](agent:2) as picked": "@[Iara](agent:2) as picked",
        "mail ana@example.com": "mail ana@example.com",
        "5 @ 10G, @2x": "5 @ 10G, @2x",
    }.items():
        assert feed.resolve_typed(typed, CANDIDATES) == (read, []), typed


def test_a_typed_name_that_means_nobody_or_two_is_said_and_left_as_typed() -> None:
    text = "@bob @anabel @ana.lima @NOC agent @bob"
    assert feed.resolve_typed(text, CANDIDATES) == (
        text,
        ["bob", "anabel", "ana.lima", "NOC agent"],
    )
    full = "@Iara " + "x" * (feed.MAX_BODY - 6)
    assert feed.resolve_typed(full, CANDIDATES)[0] == full, "no room for the longer spelling"


async def test_a_typed_mention_reaches_them_and_one_that_reaches_nobody_is_said(
    store: Store,
) -> None:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    viewer = await authutil.client_as(app, "viewer")
    try:
        sid = await _case(store)
        agent = await _hire(admin, "Iara")
        url = f"/api/noc/cases/{sid}/feed"
        boss = authutil.ROLE_USER["admin"]
        sent = await editor.post(
            url, json={"body": f"@iara @{boss} @ghost: the link flaps", "visibility": "internal"}
        )
        assert sent.status_code == 200, sent.text
        told = sent.json()["mentioned"]
        assert told["woken"] == [agent["id"]] and told["unmatched"] == ["ghost"]
        assert told["notified"] == [await _uid(store, "admin")]
        assert (await admin.get("/api/me/mentions")).json()["unread"] == 1
        body = (await editor.get(url)).json()["posts"][0]["body"]
        assert body.startswith(f"@[Iara](agent:{agent['id']}) @[{boss}](user:"), body
        # A viewer is told no more than its own list tells it: a real name matches nobody.
        asked = await viewer.post(url, json={"body": "@Iara @noc agent hi", "visibility": "all"})
        assert asked.status_code == 200, asked.text
        assert asked.json()["mentioned"]["unmatched"] == ["Iara"]
        assert asked.json()["mentioned"]["woken"] == [agent["id"]]
    finally:
        for client in (admin, editor, viewer):
            await client.aclose()
