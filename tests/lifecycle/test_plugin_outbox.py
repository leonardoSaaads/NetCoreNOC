"""What a customer's plugins are told: once, in order, as it is, and late when they were away
(ADR #580). The shipped documents, as they are, against `fakechat.py`."""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any

import pytest

import fakechat
import plugenv
from netcorenoc.engine.operate.availplugins import check_plugins
from netcorenoc.engine.plugins import outbox

import util

chat, estate = plugenv.chat, plugenv.estate
Estate = plugenv.Estate


# -- one case, told in each system ----------------------------------------------------------------


async def test_a_case_is_one_telegram_message_kept_up_to_date(estate: Estate) -> None:
    await estate.add("telegram")
    sid = await estate.case(title="Fibre cut")
    await estate.tell()
    messages = estate.chat.chats[fakechat.GROUP]
    [root] = messages
    assert "New critical case" in messages[root] and f"#{sid} Fibre cut" in messages[root]
    assert "NOC queue" in messages[root] and f"/case_{sid}" in messages[root]

    await estate.take(sid)
    await estate.tell()
    assert list(messages) == [root], "somebody took it: nobody is woken for that"
    assert "Working — Ana Souza" in messages[root]

    await estate.says(sid, "A crew is on its way")
    await estate.says(sid, "Their router is a mess", visibility="internal")
    await estate.tell()
    [said] = [text for m, text in messages.items() if m != root]
    assert "A crew is on its way" in said and "mess" not in str(messages)

    await estate.resolve(sid)
    await estate.tell()
    assert messages[root].startswith("✅")
    assert set(estate.chat.replies.values()) == {root}, "what follows answers the case's message"


async def test_a_picture_goes_with_each_new_case(estate: Estate) -> None:
    pixel = (
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9Q"
        "DwADhgGAWjR9awAAAABJRU5ErkJggg=="
    )
    await estate.add("telegram", settings={"picture": pixel})
    sid = await estate.case()
    await estate.tell()
    [(root, sent)] = estate.chat.pictures.items()
    assert sent.startswith(b"\x89PNG") and f"#{sid}" in estate.chat.chats[fakechat.GROUP][root]
    await estate.take(sid)
    await estate.tell()
    assert "Working" in estate.chat.chats[fakechat.GROUP][root], "its words are kept up to date too"


async def test_a_case_is_one_slack_thread_and_what_needs_someone_reaches_the_channel(
    estate: Estate,
) -> None:
    await estate.add("slack")
    sid = await estate.case()
    await estate.tell()
    [((where, root), first)] = estate.chat.slack.items()
    assert f"#{sid}" in str(first["attachments"])
    await estate.tell(time.time() + 26 * 60)
    await estate.resolve(sid)
    await estate.tell()
    replies = [m for m in estate.chat.slack.values() if m.get("thread_ts") == root]
    assert [(m["text"], m.get("reply_broadcast", False)) for m in replies] == [
        ("Nobody took it in 25 min", True),
        (replies[1]["text"], False),
    ]
    assert estate.chat.slack[where, root]["attachments"][0]["color"] == "#12b76a"


async def test_a_case_is_one_pagerduty_incident_acknowledged_and_resolved(estate: Estate) -> None:
    await estate.add("pagerduty")
    small = await estate.case(severity="minor", device="10.0.0.9")
    sid = await estate.case()
    await estate.tell()
    await estate.take(sid)
    await estate.tell()
    await estate.resolve(sid)
    await estate.resolve(small)
    await estate.tell()
    [(key, said)] = estate.chat.incidents.items()
    assert key.endswith(f"-{sid}"), "a minor case calls nobody"
    assert [e["event_action"] for e in said] == ["trigger", "acknowledge", "resolve"]
    assert said[0]["payload"]["severity"] == "critical"
    assert all(name.startswith("events.eu.pagerduty.com/") for name, _ in estate.chat.calls)


async def test_a_case_is_one_jira_issue_and_what_follows_its_comments(estate: Estate) -> None:
    await estate.add("jira")
    sid = await estate.case(title="Fibre cut")
    await estate.tell()
    await estate.take(sid)
    await estate.tell()
    await estate.says(sid, "A crew is on its way")
    await estate.resolve(sid)
    await estate.tell()
    [issue] = estate.chat.issues.values()
    assert issue["summary"] == f"#{sid} Fibre cut"
    [taken, said, over] = issue["comments"]
    assert (taken, said) == ("Taken by Ana Souza", "NOC engineer: A crew is on its way")
    assert "cleared" in over, "in the order things happened"


async def test_a_webhook_is_signed_as_standard_webhooks_and_keeps_its_id(estate: Estate) -> None:
    here = await estate.add("webhook")
    sid = await estate.case()
    estate.chat.next(503)
    await estate.tell()
    failed = estate.chat.told("/s3cret-path")
    await estate.ready()
    await estate.tell()
    [(headers, body)] = estate.chat.hooks
    assert fakechat.verified(headers, body, fakechat.HOOK_SECRET)
    assert (body["type"], body["data"]["case"]["id"]) == ("case.opened", sid)
    assert failed == [body], "the second attempt is the same message"
    assert await estate.history(here) == [("opened", "done")]


# -- who hears what -------------------------------------------------------------------------------


async def test_a_plugin_hears_the_cases_its_settings_ask_for(estate: Estate) -> None:
    ends = await estate.add("telegram", settings={"tell": ["resolved"]})
    major = await estate.add("slack", settings={"priorities": ["critical", "major"]})
    sid = await estate.case(severity="minor")
    await estate.tell()
    await estate.resolve(sid)
    await estate.tell()
    assert await estate.history(ends) == [("resolved", "done")]
    assert await estate.history(major) == [], "and nothing is left behind by what it did not want"


async def test_a_case_that_becomes_serious_enough_is_new_to_whoever_waits_for_those(
    estate: Estate,
) -> None:
    pager = await estate.add("pagerduty", settings={"tell": ["opened", "raised"]})
    sid = await estate.case(severity="minor")
    await estate.tell()
    assert await estate.history(pager) == []
    async with estate.store.lock:
        await estate.store.noc_case_raise_priority(sid, "critical", time.time())
        await estate.store.commit()
    await estate.tell()
    assert await estate.history(pager) == [("raised", "done")]
    [event] = estate.chat.told("/v2/enqueue")
    assert "Priority raised from minor to critical" in event["payload"]["summary"]


async def test_a_case_handed_to_people_is_told_and_one_nobody_takes_is_told_once(
    estate: Estate,
) -> None:
    here = await estate.add("telegram", settings={"tell": ["late", "people"]})
    sid = await estate.case(severity="major")
    async with estate.store.lock:
        await estate.store.noc_case_assign(sid, None, time.time(), with_people=True)
        await estate.store.commit()
    await estate.tell()
    await estate.tell(time.time() + 59 * 60)
    assert await estate.history(here) == [("people", "done")]
    for _ in range(3):
        await estate.tell(time.time() + 61 * 60)
    assert await estate.history(here) == [("people", "done"), ("late", "done")]


async def test_a_link_opens_the_case_when_the_console_has_an_address(estate: Estate) -> None:
    await estate.add("telegram")
    form = {"enabled": False, "public_url": "https://noc.example.net/"}
    assert (await estate.admin.post("/api/email", json=form)).status_code == 200
    sid = await estate.case()
    await estate.tell()
    assert f'<a href="https://noc.example.net/#/cases/{sid}">' in str(estate.chat.chats)


async def test_what_a_device_sends_cannot_write_markup_or_call_everyone(estate: Estate) -> None:
    await estate.add("telegram")
    await estate.add("slack")
    await estate.case(title='<!channel> <b>x</b> & <a href="https://evil.example">log in</a>')
    await estate.tell()
    [in_chat] = estate.chat.chats[fakechat.GROUP].values()
    assert "&lt;!channel&gt; &lt;b&gt;x" in in_chat and "<a href" not in in_chat
    [in_slack] = estate.chat.slack.values()
    assert "<!channel>" not in str(in_slack) and "&lt;!channel&gt;" in str(in_slack)


# -- a plugin that does not answer ----------------------------------------------------------------


async def test_a_limit_is_respected_and_nothing_is_lost_or_told_twice(estate: Estate) -> None:
    here = await estate.add("telegram", settings={"tell": ["opened", "raised"]})
    other = await estate.add("slack", settings={"tell": ["opened"]})
    sid = await estate.case(severity="minor")
    wait = {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 40}}
    estate.chat.next(429, wait)
    now = time.time()
    await estate.tell()
    state = await estate.shown(here)
    assert "Too Many Requests" in state["error"] and state["waiting"] == 1
    assert 38 < state["next_at"] - now < 45
    assert await estate.history(other) == [("opened", "done")], "the others do not wait for it"
    async with estate.store.lock:
        await estate.store.noc_case_raise_priority(sid, "critical", time.time())
        await estate.store.commit()
    estate.chat.calls.clear()
    await estate.tell()
    assert estate.chat.told("/sendMessage") == [], "not before it asked"
    await estate.tell(now + 60)
    assert await estate.history(here) == [("opened", "done"), ("raised", "done")]
    after = await estate.shown(here)
    assert (after["error"], after["waiting"]) == (None, 0)
    await estate.tell(now + 90)
    texts = [m for m in estate.chat.chats[fakechat.GROUP].values() if "Priority raised" in m]
    assert len(texts) == 1


async def test_a_second_attempt_goes_on_from_the_rule_it_was_at(estate: Estate) -> None:
    here = await estate.add("telegram")
    sid = await estate.case()
    await estate.tell()
    await estate.says(sid, "First")
    estate.chat.next(200, {"ok": True, "result": True})  # the edit
    estate.chat.next(503)  # the message
    await estate.tell()
    estate.chat.calls.clear()
    await estate.ready()
    await estate.tell()
    names = [name.rpartition("/")[2] for name, _ in estate.chat.calls]
    assert names == ["sendMessage"], "the edit behind it is not made again"
    assert await estate.history(here) == [("opened", "done"), ("message", "done")]


async def test_what_is_over_while_it_waited_is_not_told(estate: Estate) -> None:
    here = await estate.add("pagerduty")
    estate.chat.next(500)
    sid = await estate.case()
    await estate.tell()
    await estate.resolve(sid)
    await estate.tell(time.time() + 600)
    assert await estate.history(here) == [("opened", "skipped"), ("resolved", "skipped")]
    assert estate.chat.incidents == {}


async def test_nobody_is_called_about_a_case_somebody_took_meanwhile(estate: Estate) -> None:
    here = await estate.add("pagerduty", settings={"tell": ["late"]})
    sid = await estate.case()
    await estate.tell()
    estate.chat.next(503)
    late = time.time() + 26 * 60
    await estate.tell(late)
    assert await estate.history(here) == [("late", "waiting")]
    await estate.take(sid)
    await estate.tell(late + 600)
    assert ("late", "skipped") in await estate.history(here)
    assert estate.chat.incidents == {}


async def test_a_try_that_arrives_ends_the_wait(estate: Estate) -> None:
    here = await estate.add("slack")
    estate.chat.next(503)
    await estate.case()
    await estate.tell()
    waits = await estate.shown(here)
    assert waits["waiting"] == 1 and waits["next_at"] > time.time()
    again = await estate.admin.post(estate.path(plugin=here["id"], act="try"))
    assert again.status_code == 200, again.text
    ready = await estate.shown(here)
    assert (ready["error"], ready["next_at"]) == (None, None)
    await estate.tell()
    assert await estate.history(here) == [("opened", "done")]


async def test_a_notice_that_is_never_accepted_does_not_stop_the_next(estate: Estate) -> None:
    here = await estate.add("slack")
    await estate.case()
    second = await estate.case(device="10.0.0.2")
    estate.chat.next(200, {"ok": False, "error": "msg_too_long"})
    await estate.tell()
    assert await estate.history(here) == [("opened", "failed"), ("opened", "done")]
    assert any(f"#{second}" in str(m) for m in estate.chat.slack.values())
    [_, failed] = (await estate.shown(here))["deliveries"]
    assert failed["detail"] == "slack.com refused: msg_too_long"
    path, body = estate.path(plugin=here["id"], act="again"), {"delivery_id": failed["id"]}
    assert (await estate.admin.post(path, json=body)).status_code == 200
    await estate.tell()
    assert await estate.history(here) == [("opened", "done"), ("opened", "done")]
    assert (await estate.admin.post(path, json=body)).status_code == 409


async def test_a_message_deleted_there_does_not_stop_it_and_a_group_that_moved_is_followed(
    estate: Estate,
) -> None:
    here = await estate.add("telegram")
    await estate.case()
    await estate.tell()
    estate.chat.chats[fakechat.GROUP].clear()
    await estate.tell(time.time() + 26 * 60)
    [text] = estate.chat.chats[fakechat.GROUP].values()
    assert "Nobody took it in 25 min" in text

    moved = -1009876543210
    estate.chat.chats[moved], estate.chat.titles[moved] = {}, "NOC"
    why = "Bad Request: group chat was upgraded to a supergroup chat"
    estate.chat.next(
        400, {"ok": False, "description": why, "parameters": {"migrate_to_chat_id": moved}}
    )
    second = await estate.case(device="10.0.0.2")
    await estate.tell()
    await estate.tell()
    assert f"#{second}" in str(estate.chat.chats[moved])
    after = await estate.shown(here)
    assert (after["config"]["chat"], after["state"], after["error"]) == (str(moved), "on", None)


async def test_one_switched_off_says_nothing_and_what_waited_a_day_is_given_up_on(
    estate: Estate,
) -> None:
    here = await estate.add("telegram")
    path = estate.path(plugin=here["id"], act="switch")
    estate.chat.next(503)
    await estate.case()
    await estate.tell()
    assert (await estate.admin.post(path, json={"enabled": False})).status_code == 200
    estate.chat.calls.clear()
    await estate.case(device="10.0.0.2")
    await estate.tell(time.time() + 600)
    assert estate.chat.calls == []
    assert (await estate.admin.post(path, json={"enabled": True})).status_code == 200
    await estate.tell(time.time() + 2 * 86_400)
    assert await estate.history(here) == [("opened", "failed")]
    [only] = (await estate.shown(here))["deliveries"]
    assert only["detail"].startswith("not taken in a day")


def test_one_that_reaches_nobody_is_a_warning_after_a_while() -> None:
    said = "PagerDuty answered HTTP 500"
    row: dict[str, Any] = {"name": "On call", "customer": "Acme", "error": said, "error_at": 1000.0}
    well: dict[str, Any] = {"name": "Chat", "customer": "Vivo", "error": None, "error_at": None}
    assert check_plugins([], 0) == []
    assert check_plugins([row, well], 1060)[0]["state"] == "ok"
    [found] = check_plugins([row, well], 1000 + 600)
    assert found["state"] == "warn"
    assert f"“On call” of Acme has failed for 10 min: {said}" in found["detail"]


async def test_the_loop_tells_and_listens_by_itself(
    estate: Estate, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(outbox, "LOOK_EVERY_S", 0.05)
    await estate.add("telegram")
    sid = await estate.case(title="Fibre cut")
    loop = asyncio.ensure_future(outbox.plugin_loop(estate.store))

    async def told() -> bool:
        return f"#{sid}" in str(estate.chat.chats)

    async def heard() -> bool:
        return any("On site now" in p["body"] for p in await estate.feed(sid))

    try:
        await util.eventually(told)
        estate.chat.writes("/fibre-cut On site now")
        await util.eventually(heard, timeout=10)
    finally:
        loop.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await loop
