"""What the NOC tells other systems: the outbox and its destinations (ADRs #579-#582).

Driven as it runs: real cases through the real routes and loop, the real adapters over HTTP to a
local stand-in for each system (`fakechat.py`), and the real outbox between them.

* a case is told once however it was opened, and its message is kept up to date instead of repeated;
* a destination hears what it asked for: events, priorities, customers, names;
* one that does not answer waits and is told in order when it returns; it holds back nobody else;
* what stopped being true while it waited is not told;
* nothing that cannot be reached is stored, and no secret comes out.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest

import fakechat
import netcorenoc.engine.integrations.outbox as box
from netcorenoc.engine.integrations import catalogue
from netcorenoc.engine.noc import case_loop, case_ops
from netcorenoc.engine.operate.availnotify import check_integrations
from netcorenoc.store import Store

import authutil
import util

BASE = "/api/noc/integrations"
KINDS: dict[str, dict[str, Any]] = {
    "telegram": {
        "config": {"chat": str(fakechat.GROUP)},
        "secrets": {"token": fakechat.BOT_TOKEN},
    },
    "slack": {"config": {"channel": "#noc"}, "secrets": {"token": fakechat.SLACK_TOKEN}},
    "pagerduty": {"config": {"region": "eu"}, "secrets": {"key": fakechat.PAGER_KEY}},
    "webhook": {"config": {}, "secrets": {"secret": fakechat.HOOK_SECRET}},
}


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> Iterator[fakechat.FakeChat]:
    server = fakechat.FakeChat()
    server.patch(monkeypatch)
    yield server
    server.close()


@dataclass
class Noc:
    store: Store
    app: Any
    admin: httpx.AsyncClient
    chat: fakechat.FakeChat

    def form(self, kind: str, **more: Any) -> dict[str, Any]:
        form: dict[str, Any] = {
            "kind": kind,
            "name": kind.capitalize(),
            "events": ["opened", "late", "people", "resolved"],
            "min_priority": "minor",
            "customers": None,
            "names": True,
            **{k: dict(v) for k, v in KINDS[kind].items()},
        }
        if kind == "webhook":
            form["secrets"] = {**form["secrets"], "url": f"{self.chat.url}/s3cret-path"}
        return form | more

    async def add(self, kind: str, **more: Any) -> dict[str, Any]:
        response = await self.admin.post(BASE, json=self.form(kind, **more))
        assert response.status_code == 200, response.text
        self.chat.calls.clear()
        return dict(response.json())

    async def case(self, severity: str = "critical", device: str = "10.0.0.1") -> int:
        now = time.time()
        async with self.store.lock:
            sid = await self.store.create_situation(now, None)
            alarm = await self.store.ingest(util.event(device=device, ts=now))
            await self.store.add_alarm_to_situation(sid, alarm.alarm_id)
            await self.store.conn.execute(
                "UPDATE situation SET severity = ? WHERE id = ?", (severity, sid)
            )
            await self.store.promote_situation(sid, now, "promote")
            await self.store.noc_case_open(sid, now)
            await self.store.commit()
        await case_loop.tick(self.store)
        return sid

    async def tell(self, now: float | None = None) -> int:
        """One pass of the outbox, everything due sent, without its pauses; how many were tried."""
        at = time.time() if now is None else now
        await box.take_in(self.store, at)
        courier, tried = box.Courier(self.store), 0
        async with self.store.reading():
            due = await self.store.outbox_due(at)
        for integration_id in due:
            while await courier.send_next(integration_id, at) is not None:
                tried += 1
        return tried

    async def take(self, sid: int, who: str = "Ana Souza") -> None:
        actor = case_ops.Actor("user:1", who, "person", None)
        async with self.store.lock:
            case = await self.store.noc_case(sid)
            assert case is not None
            await case_ops.take(self.store, case, actor, time.time())
            await self.store.commit()

    async def resolve(self, sid: int) -> None:
        async with self.store.lock:
            await case_ops.auto_resolve(self.store, sid, time.time(), "cleared", "it cleared")
            await self.store.commit()

    async def history(self, integration_id: int) -> list[tuple[str, str]]:
        """Each notice and how it ended, oldest first."""
        got = (await self.admin.get(f"{BASE}/{integration_id}/deliveries")).json()["deliveries"]
        return [(d["event"], d["status"]) for d in reversed(got)]

    async def shown(self, integration_id: int) -> dict[str, Any]:
        rows = (await self.admin.get(BASE)).json()["integrations"]
        return next(dict(r) for r in rows if r["id"] == integration_id)


@pytest.fixture
async def noc(store: Store, chat: fakechat.FakeChat) -> AsyncIterator[Noc]:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    yield Noc(store, app, admin, chat)
    await admin.aclose()


# -- one case, told in each system ----------------------------------------------------------------


async def test_a_case_is_one_telegram_message_kept_up_to_date(noc: Noc) -> None:
    await noc.add("telegram")
    sid = await noc.case()
    await noc.tell()
    messages = noc.chat.chats[fakechat.GROUP]
    [root] = [m for m, text in messages.items() if f"#{sid}" in text]
    assert "New critical case" in messages[root]
    assert "NOC queue" in messages[root]

    await noc.take(sid)
    before = len(messages)
    await noc.tell()
    assert len(messages) == before, "somebody took it: nobody is woken for that"
    assert "Working — Ana Souza" in messages[root]

    await noc.resolve(sid)
    await noc.tell()
    assert messages[root].startswith("✅")
    [end] = [m for m, replied in noc.chat.replies.items() if replied == root]
    assert "cleared" in messages[end]


async def test_a_case_is_one_slack_thread_and_only_what_needs_someone_reaches_the_channel(
    noc: Noc,
) -> None:
    await noc.add("slack")
    sid = await noc.case()
    await noc.tell()
    [(where, root)] = [key for key, m in noc.chat.slack.items() if f"#{sid}" in m["text"]]
    await noc.tell(time.time() + 26 * 60)
    await noc.resolve(sid)
    await noc.tell()
    replies = [m for m in noc.chat.slack.values() if m.get("thread_ts") == root]
    assert [(m["text"], m["reply_broadcast"]) for m in replies] == [
        ("Nobody took it in 25 min", True),
        (replies[1]["text"], False),
    ]
    assert noc.chat.slack[where, root]["attachments"][0]["color"] == "#12b76a"


async def test_a_case_is_one_pagerduty_incident_acknowledged_and_resolved(noc: Noc) -> None:
    await noc.add("pagerduty", events=["opened", "late", "people"], min_priority="critical")
    noc.chat.incidents.clear()
    small = await noc.case("minor", device="10.0.0.9")
    sid = await noc.case()
    await noc.tell()
    await noc.take(sid)
    await noc.tell()
    await noc.resolve(sid)
    await noc.resolve(small)
    await noc.tell()
    [(key, said)] = noc.chat.incidents.items()
    assert key.endswith(f"-{sid}"), "a minor case calls nobody"
    assert [e["event_action"] for e in said] == ["trigger", "acknowledge", "resolve"]
    assert said[0]["payload"]["severity"] == "critical"
    assert all("/pager-eu/" in name for name, _ in noc.chat.calls)


async def test_a_webhook_is_signed_as_standard_webhooks_and_keeps_its_id(noc: Noc) -> None:
    made = await noc.add("webhook")
    noc.chat.hooks.clear()
    sid = await noc.case()
    noc.chat.next(503)
    await noc.tell()
    failed = noc.chat.told("/s3cret-path")
    await noc.store.conn.execute("UPDATE integration SET next_at = NULL")
    await noc.store.commit()
    await noc.tell()
    [(headers, body)] = noc.chat.hooks
    assert fakechat.verified(headers, body, fakechat.HOOK_SECRET)
    assert body["type"] == "case.opened"
    assert body["data"]["case"]["id"] == sid
    assert failed[0] == body, "the second attempt is the same message"
    assert made["place"] == noc.chat.url.removeprefix("http://")
    # A silent update is for a message that can be edited; a receiver gets only what it asked for.
    await noc.take(sid)
    await noc.tell()
    assert len(noc.chat.hooks) == 1


# -- who hears what -------------------------------------------------------------------------------


async def test_a_destination_hears_its_events_priorities_and_customers(noc: Noc) -> None:
    async with noc.store.lock:
        cur = await noc.store.conn.execute(
            "INSERT INTO organization (name, slug, is_default, created_at) "
            "VALUES ('Other', 'other', false, now()) RETURNING id"
        )
        row = await cur.fetchone()
        assert row is not None
        await noc.store.commit()
    end = await noc.add("telegram", name="Ends", events=["resolved"])
    major = await noc.add("telegram", name="Major", min_priority="major")
    theirs = await noc.add("telegram", name="Theirs", customers=[int(row[0])])
    sid = await noc.case("minor")
    await noc.tell()
    await noc.resolve(sid)
    await noc.tell()
    assert await noc.history(end["id"]) == [("resolved", "sent")]
    assert await noc.history(major["id"]) == []
    assert await noc.history(theirs["id"]) == []


async def test_a_case_that_becomes_serious_enough_is_new_to_whoever_waits_for_those(
    noc: Noc,
) -> None:
    pager = await noc.add("pagerduty", min_priority="critical", events=["opened"])
    sid = await noc.case("minor")
    await noc.tell()
    assert await noc.history(pager["id"]) == []
    async with noc.store.lock:
        await noc.store.noc_case_raise_priority(sid, "critical", time.time())
        await noc.store.commit()
    await noc.tell()
    assert await noc.history(pager["id"]) == [("opened", "sent")]
    [event] = noc.chat.told("/v2/enqueue")
    assert "Priority raised from minor to critical" in event["payload"]["summary"]


async def test_a_case_handed_to_people_is_told_and_one_nobody_takes_is_told_once(noc: Noc) -> None:
    here = await noc.add("telegram", events=["late", "people"])
    sid = await noc.case("major")
    async with noc.store.lock:
        await noc.store.noc_case_assign(sid, None, time.time(), with_people=True)
        await noc.store.commit()
    await noc.tell()
    await noc.tell(time.time() + 59 * 60)
    assert await noc.history(here["id"]) == [("people", "sent")]
    for _ in range(3):
        await noc.tell(time.time() + 61 * 60)
    assert await noc.history(here["id"]) == [("people", "sent"), ("late", "sent")]


async def test_names_stay_home_when_the_destination_hides_them(noc: Noc) -> None:
    await noc.add("telegram", names=False)
    await noc.add("webhook", names=False)
    sid = await noc.case()
    async with noc.store.lock:
        await noc.store.noc_case_set_fields(
            sid, {"title": "Fibre cut at Acme HQ"}, time.time(), "ana"
        )
        await noc.store.commit()
    await noc.take(sid)
    await noc.tell()
    said = str(noc.chat.calls)
    assert f"#{sid}" in said
    for name in ("Acme", "Ana", "10.0.0.1", "Default"):
        assert name not in said, name


async def test_a_link_opens_the_case_when_the_console_has_an_address(noc: Noc) -> None:
    await noc.add("telegram")
    form = {"enabled": False, "public_url": "https://noc.example.net/"}
    assert (await noc.admin.post("/api/email", json=form)).status_code == 200
    sid = await noc.case()
    await noc.tell()
    assert f'<a href="https://noc.example.net/#/cases/{sid}">' in str(noc.chat.chats)


async def test_what_a_device_sends_cannot_write_markup_or_call_everyone(noc: Noc) -> None:
    await noc.add("telegram")
    await noc.add("slack")
    sid = await noc.case()
    async with noc.store.lock:
        title = '<!channel> <b>x</b> & <a href="https://evil.example">log in</a>'
        await noc.store.noc_case_set_fields(sid, {"title": title}, time.time(), "ana")
        await noc.store.commit()
    await noc.tell()
    [in_chat] = [m for m in noc.chat.chats[fakechat.GROUP].values() if f"#{sid}" in m]
    assert "&lt;!channel&gt; &lt;b&gt;x" in in_chat
    [in_slack] = [m for m in noc.chat.slack.values() if f"#{sid}" in m["text"]]
    assert "<!channel>" not in str(in_slack)
    assert "&lt;!channel&gt;" in in_slack["text"]


# -- a destination that does not answer -----------------------------------------------------------


async def test_a_limit_is_respected_and_nothing_is_lost_or_told_twice(noc: Noc) -> None:
    here = await noc.add("telegram", events=["opened", "raised"])
    other = await noc.add("slack", events=["opened"])
    sid = await noc.case("minor")
    wait = {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 40}}
    noc.chat.next(429, wait)
    now = time.time()
    await noc.tell()
    state = await noc.shown(here["id"])
    assert state["error"] == "Telegram asked to wait"
    assert 38 < state["next_at"] - now < 45
    assert state["waiting"] == 1
    assert await noc.history(other["id"]) == [("opened", "sent")], "the others do not wait for it"
    async with noc.store.lock:
        await noc.store.noc_case_raise_priority(sid, "critical", time.time())
        await noc.store.commit()
    noc.chat.calls.clear()
    await noc.tell()
    assert noc.chat.told("/sendMessage") == [], "not before it asked"
    await noc.tell(now + 60)
    assert await noc.history(here["id"]) == [("opened", "sent"), ("raised", "sent")]
    after = await noc.shown(here["id"])
    assert (after["error"], after["waiting"]) == (None, 0)
    await noc.tell(now + 90)
    texts = [m for m in noc.chat.chats[fakechat.GROUP].values() if "Priority raised" in m]
    assert len(texts) == 1


async def test_what_is_over_while_it_waited_is_not_told(noc: Noc) -> None:
    here = await noc.add("pagerduty", events=["opened", "resolved"])
    noc.chat.incidents.clear()
    noc.chat.next(500)
    sid = await noc.case()
    await noc.tell()
    await noc.resolve(sid)
    await noc.tell(time.time() + 600)
    assert await noc.history(here["id"]) == [("opened", "skipped"), ("resolved", "skipped")]
    assert noc.chat.incidents == {}


async def test_nobody_is_called_about_a_case_somebody_took_meanwhile(noc: Noc) -> None:
    here = await noc.add("pagerduty", events=["late"])
    sid = await noc.case()
    noc.chat.next(503)
    late = time.time() + 26 * 60
    noc.chat.incidents.clear()
    await noc.tell(late)
    assert await noc.history(here["id"]) == [("late", "waiting")]
    await noc.take(sid)
    await noc.tell(late + 600)
    assert await noc.history(here["id"]) == [("late", "skipped")]
    assert noc.chat.incidents == {}


async def test_a_test_that_arrives_ends_the_wait(noc: Noc) -> None:
    here = await noc.add("slack", events=["opened"])
    noc.chat.next(503)
    await noc.case()
    await noc.tell()
    waits = await noc.shown(here["id"])
    assert (waits["waiting"], waits["sent_at"]) == (1, None) and waits["next_at"] > time.time()
    again = await noc.admin.post(f"{BASE}/{here['id']}/test", json={})
    assert again.status_code == 200, again.text
    ready = await noc.shown(here["id"])
    assert (ready["error"], ready["next_at"], ready["sent_at"]) == (None, None, None)
    await noc.tell()
    assert await noc.history(here["id"]) == [("opened", "sent")]


async def test_a_notice_that_is_never_accepted_does_not_stop_the_next(noc: Noc) -> None:
    here = await noc.add("slack", events=["opened"])
    await noc.case()
    second = await noc.case(device="10.0.0.2")
    noc.chat.next(200, {"ok": False, "error": "msg_too_long"})
    await noc.tell()
    assert await noc.history(here["id"]) == [("opened", "failed"), ("opened", "sent")]
    assert any(f"#{second}" in m["text"] for m in noc.chat.slack.values())
    listed = (await noc.admin.get(f"{BASE}/{here['id']}/deliveries")).json()["deliveries"]
    assert listed[1]["detail"] == "Slack refused: msg_too_long"
    again = await noc.admin.post(f"{BASE}/{here['id']}/deliveries/{listed[1]['id']}/again")
    assert again.status_code == 200
    await noc.tell()
    assert await noc.history(here["id"]) == [("opened", "sent"), ("opened", "sent")]
    twice = await noc.admin.post(f"{BASE}/{here['id']}/deliveries/{listed[1]['id']}/again")
    assert twice.status_code == 409


async def test_a_message_deleted_there_is_written_again_and_a_group_that_moved_is_followed(
    noc: Noc,
) -> None:
    here = await noc.add("telegram")
    sid = await noc.case()
    await noc.tell()
    noc.chat.chats[fakechat.GROUP].clear()
    await noc.tell(time.time() + 26 * 60)
    [text] = noc.chat.chats[fakechat.GROUP].values()
    assert "Nobody took it in 25 min" in text
    assert f"#{sid}" in text

    moved = -1009876543210
    noc.chat.chats[moved], noc.chat.titles[moved] = {}, "NOC"
    body = {"ok": False, "description": "upgraded", "parameters": {"migrate_to_chat_id": moved}}
    noc.chat.next(400, body)
    await noc.resolve(sid)
    await noc.tell()
    assert len(noc.chat.chats[moved]) == 1
    assert (await noc.shown(here["id"]))["config"] == {"chat": str(moved)}


async def test_one_switched_off_says_nothing_and_starts_again_from_now(noc: Noc) -> None:
    here = await noc.add("telegram", events=["opened"])
    off = await noc.admin.post(f"{BASE}/{here['id']}/enabled", json={"enabled": False})
    assert off.json()["enabled"] is False
    await noc.case()
    async with noc.store.reading():
        assert await noc.store.case_changes(10) == [], "nothing is written while nobody listens"
    await noc.admin.post(f"{BASE}/{here['id']}/enabled", json={"enabled": True})
    await noc.tell()
    assert await noc.history(here["id"]) == []
    await noc.case(device="10.0.0.2")
    await noc.tell()
    assert await noc.history(here["id"]) == [("opened", "sent")]


async def test_a_day_later_a_notice_is_given_up_on_and_a_month_later_forgotten(noc: Noc) -> None:
    here = await noc.add("telegram", events=["opened"])
    await noc.case()
    noc.chat.next(502)
    await noc.tell()
    await noc.tell(time.time() + box.KEEP_S + 60)
    assert await noc.history(here["id"]) == [("opened", "failed")]
    async with noc.store.lock:
        assert await noc.store.outbox_prune(time.time() - 60, 100) == 0
        assert await noc.store.outbox_prune(time.time() + box.KEEP_S * 2, 100) == 1
        await noc.store.commit()


async def test_the_loop_sends_by_itself(noc: Noc, monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    monkeypatch.setattr(box, "LOOK_EVERY_S", 0.05)
    here = await noc.add("slack", events=["opened"])
    loop = asyncio.create_task(box.outbox_loop(noc.store))
    try:
        await noc.case()
        async with asyncio.timeout(10):
            while await noc.history(here["id"]) != [("opened", "sent")]:
                await asyncio.sleep(0.05)
    finally:
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)


def test_the_wait_doubles_to_a_few_minutes() -> None:
    assert 4 <= box.backoff(0) <= 6
    assert 32 <= box.backoff(3) <= 48
    assert box.backoff(50) <= box.RETRY_MAX_S * 1.2


def test_a_destination_that_takes_nothing_is_a_warning_after_a_while() -> None:
    row = {"name": "On call", "error": "PagerDuty answered HTTP 500", "error_at": 1000.0}
    well = {"name": "Chat", "error": None, "error_at": None}
    assert check_integrations([], 0) == []
    assert check_integrations([row, well], 1060)[0]["state"] == "ok"
    [said] = check_integrations([row, well], 1000 + 600)
    assert said["state"] == "warn"
    assert "“On call” has taken no notice for 10 min: PagerDuty answered HTTP 500" in said["detail"]


# -- setting one up -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "change", "why"),
    [
        ("telegram", {"secrets": {"token": "123456789:" + "B" * 35}}, "copy it again"),
        ("telegram", {"config": {"chat": "-42"}}, "not in that chat"),
        ("slack", {"secrets": {"token": "xoxb-" + "2" * 24}}, "copy the app's bot token"),
        ("slack", {"config": {"channel": "#nowhere"}}, "invite the app"),
        ("pagerduty", {"secrets": {"key": "f" * 32}}, "does not know this key"),
    ],
)
async def test_what_cannot_be_reached_is_not_stored(
    noc: Noc, kind: str, change: dict[str, Any], why: str
) -> None:
    response = await noc.admin.post(BASE, json=noc.form(kind, **change))
    assert response.status_code == 502
    assert why in response.json()["detail"]
    assert (await noc.admin.get(BASE)).json()["integrations"] == []


@pytest.mark.parametrize(
    ("kind", "change", "why"),
    [
        ("telegram", {"secrets": {"token": "nonsense"}}, "BotFather"),
        ("telegram", {"secrets": {"token": f"{fakechat.BOT_TOKEN}/../x"}}, "BotFather"),
        ("telegram", {"secrets": {}}, "Bot token is missing"),
        ("telegram", {"config": {"chat": "1", "x": "1"}}, "no field x"),
        ("slack", {"config": {"channel": "a<b>"}}, "channel is a name"),
        ("pagerduty", {"config": {"region": "mars"}}, "not one of its choices"),
        ("webhook", {"secrets": {"url": "ftp://x", "secret": fakechat.HOOK_SECRET}}, "https://"),
        ("webhook", {"secrets": {"url": "https://x.example", "secret": "short"}}, "whsec_"),
        ("carrier-pigeon", {}, "does not exist"),
        ("telegram", {"customers": [999]}, "no such customer"),
    ],
)
async def test_what_cannot_work_is_refused_before_it_is_tried(
    noc: Noc, kind: str, change: dict[str, Any], why: str
) -> None:
    form = noc.form("telegram" if kind not in KINDS else kind, **change) | {"kind": kind}
    response = await noc.admin.post(BASE, json=form)
    assert response.status_code == 400
    assert why in response.json()["detail"]
    assert noc.chat.calls == []


async def test_a_secret_goes_in_and_never_comes_out(noc: Noc) -> None:
    for kind in KINDS:
        await noc.add(kind)
    listed = (await noc.admin.get(BASE)).text
    async with noc.store.reading():
        cur = await noc.store.conn.execute(
            "SELECT string_agg(details, ' ') FROM audit_log WHERE action LIKE 'noc.integration.%'"
        )
        audited = str((await cur.fetchone() or [""])[0])
        cur = await noc.store.conn.execute("SELECT string_agg(sealed, ' ') FROM integration")
        stored = str((await cur.fetchone() or [""])[0])
    secrets = [fakechat.BOT_TOKEN, fakechat.SLACK_TOKEN, fakechat.PAGER_KEY, fakechat.HOOK_SECRET]
    for secret in [*secrets, "s3cret-path"]:
        assert secret not in listed
        assert secret not in audited
        assert secret not in stored
    assert "NOC night shift" in listed, "but where it lands is said, in words"


async def test_a_change_of_what_it_hears_is_not_a_test_and_a_new_address_is(noc: Noc) -> None:
    here = await noc.add("telegram")
    form = noc.form("telegram", events=["late"], name="Night")
    del form["kind"], form["secrets"]
    changed = await noc.admin.post(f"{BASE}/{here['id']}", json=form | {"version": here["version"]})
    assert (changed.status_code, noc.chat.calls) == (200, [])
    assert (changed.json()["name"], changed.json()["events"]) == ("Night", ["late"])
    stale = await noc.admin.post(f"{BASE}/{here['id']}", json=form | {"version": here["version"]})
    assert stale.status_code == 409

    form |= {"version": changed.json()["version"], "config": {"chat": "-42"}}
    refused = await noc.admin.post(f"{BASE}/{here['id']}", json=form)
    assert refused.status_code == 502
    assert (await noc.shown(here["id"]))["config"] == {"chat": str(fakechat.GROUP)}
    noc.chat.chats[-42], noc.chat.titles[-42] = {}, "Supervisors"
    moved = await noc.admin.post(f"{BASE}/{here['id']}", json=form)
    assert moved.json()["place"] == "Supervisors"


async def test_a_webhooks_address_changes_without_typing_its_secret_again(noc: Noc) -> None:
    here = await noc.add("webhook")
    noc.chat.hooks.clear()
    form = noc.form("webhook") | {"version": 1, "secrets": {"url": f"{noc.chat.url}/new"}}
    del form["kind"]
    assert (await noc.admin.post(f"{BASE}/{here['id']}", json=form)).status_code == 200
    [(headers, body)] = noc.chat.hooks
    assert fakechat.verified(headers, body, fakechat.HOOK_SECRET)
    assert noc.chat.calls[-1][0] == "/new"


async def test_the_chats_a_bot_is_in_are_listed_newest_first(noc: Noc) -> None:
    noc.chat.updates = [
        {"update_id": 1, "message": {"chat": {"id": 7, "first_name": "Ana", "last_name": "S"}}},
        {"update_id": 2, "my_chat_member": {"chat": {"id": -5, "title": "NOC"}}},
        {"update_id": 3, "message": {"chat": {"id": -5, "title": "NOC"}}},
    ]
    typed = {"kind": "telegram", "secrets": {"token": fakechat.BOT_TOKEN}}
    got = (await noc.admin.post(f"{BASE}/find", json=typed)).json()
    assert got["found"] == [{"value": "-5", "label": "NOC"}, {"value": "7", "label": "Ana S"}]
    assert got["link"]["url"] == "https://t.me/acme_noc_bot?startgroup=netcorenoc"
    here = await noc.add("telegram")
    stored = {"kind": "telegram", "integration_id": here["id"]}
    assert (await noc.admin.post(f"{BASE}/find", json=stored)).json() == got
    other = await noc.admin.post(f"{BASE}/find", json={"kind": "slack", "secrets": {}})
    assert other.status_code == 400


async def test_names_are_unique_and_a_removed_one_takes_its_history(noc: Noc) -> None:
    here = await noc.add("slack")
    twin = await noc.admin.post(BASE, json=noc.form("slack", name="SLACK"))
    assert twin.status_code == 409
    await noc.case()
    await noc.tell()
    assert (await noc.admin.post(f"{BASE}/{here['id']}/test")).json() == {"status": "sent"}
    assert (await noc.admin.post(f"{BASE}/{here['id']}/delete")).status_code == 200
    assert (await noc.admin.get(f"{BASE}/{here['id']}/deliveries")).status_code == 404
    async with noc.store.reading():
        cur = await noc.store.conn.execute("SELECT count(*) FROM integration_delivery")
        assert (await cur.fetchone() or [None])[0] == 0


@pytest.mark.parametrize("role", ["viewer", "editor"])
async def test_only_an_admin_sees_or_changes_them(noc: Noc, role: str) -> None:
    client = await authutil.client_as(noc.app, role)
    try:
        assert (await client.get(BASE)).status_code == 403
        assert (await client.post(BASE, json=noc.form("slack"))).status_code == 403
    finally:
        await client.aclose()


def test_every_kind_describes_a_form_that_can_be_filled() -> None:
    described = catalogue.describe()
    assert [k["id"] for k in described["kinds"]] == list(KINDS)
    known = {e["id"] for e in described["events"]}
    for kind in described["kinds"]:
        assert set(kind["events"]) <= known
        assert any(f["secret"] for f in kind["fields"]), "every destination proves who writes"
