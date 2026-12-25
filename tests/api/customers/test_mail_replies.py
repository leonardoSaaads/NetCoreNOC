"""Replies by email reach their case, read or not, through either mailbox (ADR #549).

The owner's report: the customer update left through the appliance's Gmail (Settings → Email), the
owner answered it from Outlook, and the answer never appeared on the case. Two causes, each pinned
here:

* the appliance's own server only **sent** — nothing read its inbox — so now Settings → Email may
  name the same account's IMAP server, and a reply there is put on its case, while everything else
  in that (often personal) mailbox is passed over, not even fetched whole;
* a mailbox was read by ``UNSEEN``, so a reply someone opened before the next pass was lost — now
  the read goes by UID after a cursor, opens INBOX read-only and never sets a flag.
"""

from __future__ import annotations

import json
import time
from email.message import EmailMessage
from typing import Any

import pytest

from netcorenoc.crosscutting.mailing import inbox, mail, mailread
from netcorenoc.engine.noc import custmail, mail_loop
from netcorenoc.store import Store

import authutil
import util
from fakeimap import FakeImap

BOX = inbox.Mailbox("imap.example.com", 993, "tls", "noc@example.com", "app-password")


def _message(
    uid: int, *, sender: str, subject: str, refs: str = "", body: str = "ok", auto: bool = False
) -> bytes:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "noc@example.com"
    message["Subject"] = subject
    message["Message-ID"] = f"<m{uid}.{abs(hash((sender, subject)))}@mail.example>"
    if refs:
        message["In-Reply-To"] = refs
        message["References"] = refs
    if auto:
        message["Auto-Submitted"] = "auto-replied"
    message.set_content(body)
    return bytes(message)


def _serve(monkeypatch: pytest.MonkeyPatch, server: FakeImap) -> None:
    monkeypatch.setattr(inbox, "_open", lambda box: server)


def test_a_reply_already_opened_is_still_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """The UID cursor: read or unread makes no difference, nothing in the mailbox changes, and
    each message is taken once."""
    server = FakeImap({3: _message(3, sender="a@x.example", subject="one")}, validity=9)
    _serve(monkeypatch, server)
    first = inbox.fetch_new(BOX, inbox.Cursor())
    assert len(first.messages) == 1 and server.readonly is True
    assert server.calls[2][:2] == ("SEARCH", "SINCE"), "never read: the last days are looked at"
    assert first.cursor == inbox.Cursor(BOX.identity, 9, 3)
    assert "noc@example.com" not in first.cursor.box, "a digest, not the address"

    again = inbox.fetch_new(BOX, first.cursor)
    assert again.messages == [] and again.cursor == first.cursor, "UID 4:* answering 3 is not new"
    server.messages[7] = _message(7, sender="a@x.example", subject="two")
    newer = inbox.fetch_new(BOX, again.cursor)
    assert [b"two" in m for m in newer.messages] == [True] and newer.cursor.uid == 7
    assert ("SEARCH", "UID 4:*") in server.calls

    server.validity = 10  # the server renumbered INBOX: start again from the last days
    renumbered = inbox.fetch_new(BOX, newer.cursor)
    assert len(renumbered.messages) == 2 and renumbered.cursor.validity == 10
    other = inbox.fetch_new(inbox.Mailbox("imap.other.example", 993, "tls", "x", "y"), newer.cursor)
    assert len(other.messages) == 2, "a cursor of another mailbox is not applied"
    assert not [c for c in server.calls if c[0] == "STORE"]


def test_a_backlog_and_a_refusal_leave_the_rest_for_the_next_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeImap({u: _message(u, sender="a@x.example", subject=str(u)) for u in range(1, 6)})
    _serve(monkeypatch, server)
    part = inbox.fetch_new(BOX, inbox.Cursor(BOX.identity, 9, 0), limit=2)
    assert len(part.messages) == 2 and part.cursor.uid == 2
    server.refuse.add(4)
    stopped = inbox.fetch_new(BOX, part.cursor)
    assert len(stopped.messages) == 1 and stopped.cursor.uid == 3, "UID 4 is tried again"
    server.refuse.clear()
    rest = inbox.fetch_new(BOX, stopped.cursor)
    assert len(rest.messages) == 2 and rest.cursor.uid == 5


def test_only_a_message_that_names_a_case_is_fetched_whole(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ours, case = custmail.message_id("noc@example.com"), 12
    server = FakeImap(
        {
            1: _message(1, sender="bank@bank.example", subject="Your statement"),
            2: _message(2, sender="ops@acme.example", subject="Re: visit", refs=ours),
            3: _message(
                3, sender="ops@acme.example", subject=f"RE: [NetCoreNOC #{case}] Link down"
            ),
        }
    )
    _serve(monkeypatch, server)
    batch = inbox.fetch_new(BOX, inbox.Cursor(), wanted=custmail.names_a_case)
    assert len(batch.messages) == 2 and batch.skipped == 1 and batch.cursor.uid == 3
    assert server.fetched_whole() == [2, 3], "the statement's body is never read"


def test_outlook_and_gmail_quotes_are_cut() -> None:
    """The owner's reply, from Outlook for Android: the answer, then a rule and the From block."""
    case = 1
    outlook = _message(
        1,
        sender="Owner <owner@mail.example>",
        subject=f"RE: [NetCoreNOC #{case}] 172.19.0.1 · Multiple alarms active",
        body=(
            "Esse host foi excluído da nossa rede. Por favor, não pegue mais casos dele.\n\n"
            "________________________________\nFrom: NetCoreNOC <noc@example.com>\n"
            "Sent: Friday, 18 December 2026 13:07:18\n"
            f"Subject: Re: [NetCoreNOC #{case}] …\n\nOld text"
        ),
    )
    reply = custmail.parse(outlook)
    assert (
        reply.text == "Esse host foi excluído da nossa rede. Por favor, não pegue mais casos dele."
    )
    assert custmail.match(reply, None) == case, "the subject's tag, through RFC 2047 encoding"
    folded = "Agreed.\n\nOn Fri, 18 Dec 2026 at 13:07, NetCoreNOC <\nnoc@example.com> wrote:\n> x"
    assert custmail.strip_quoted(folded) == "Agreed."
    assert ".netcorenoc@example.com>" in custmail.message_id("noc@example.com")


async def _customer_and_case(store: Store) -> tuple[int, int]:
    now = time.time()
    async with store.lock:
        ne = await store.ne_id("10.0.0.1", 1.0)
        org = await store.create_organization("Acme", "acme", 1.0)
        await store.set_ne_organization(ne, org)
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device="10.0.0.1", instance="3", ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.commit()
    return org, sid


def _settings(**extra: Any) -> dict[str, Any]:
    return {
        "enabled": True,
        "provider": "gmail",
        "host": "smtp.gmail.com",
        "port": 587,
        "security": "starttls",
        "username": "noc@example.com",
        "password": "app-password",
        "sender": "noc@example.com",
        "public_url": "https://noc.example.com",
        **extra,
    }


async def test_a_reply_to_the_appliances_mailbox_reaches_its_case(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The owner's scenario end to end: Settings → Email is the only mailbox; the update leaves
    through it; the reply — and nothing else of that inbox — lands on the case."""
    _engine, _queue, app = await authutil.make_env(store)
    org, sid = await _customer_and_case(store)  # the only customer: its log is every record
    sent: list[EmailMessage] = []
    monkeypatch.setattr(mail, "send", lambda config, message, **_kw: sent.append(message))
    checked: list[inbox.Mailbox] = []
    monkeypatch.setattr(inbox, "check", lambda box: checked.append(box))
    admin = await authutil.client_as(app, "admin")
    try:
        bad = await admin.post("/api/email", json=_settings(imap_host="imap gmail"))
        assert bad.status_code == 400 and "IMAP server" in bad.text
        saved = await admin.post("/api/email", json=_settings(imap_host="imap.gmail.com"))
        assert saved.status_code == 200, saved.text
        assert saved.json()["imap_host"] == "imap.gmail.com" and saved.json()["inbox"]["reading"]
        tried = await admin.post(
            "/api/email/test",
            json={"to": "me@example.com", "draft": _settings(imap_host="imap.gmail.com")},
        )
        assert tried.status_code == 200 and tried.json()["read"] is True, tried.text
        assert checked[-1].host == "imap.gmail.com" and checked[-1].username == "noc@example.com"
        kept = await admin.post("/api/email", json=_settings(password=None))  # imap_host left out
        assert kept.json()["imap_host"] == "imap.gmail.com", "left out, the inbox is kept"

        assert (await admin.post(f"/api/noc/cases/{sid}/take")).status_code == 200
        out = await admin.post(
            f"/api/noc/cases/{sid}/email",
            json={
                "to": ["owner@mail.example", "noc@example.com"],
                "subject": "Alarms",
                "text": "x",
            },
        )
        assert out.status_code == 200 and out.json()["outcome"] == "sent", out.text
        update = sent[-1]
        ours = str(update["Message-ID"])
        server = FakeImap(
            {
                10: _message(10, sender="friend@mail.example", subject="Dinner on Friday?"),
                11: bytes(update),  # the NOC copied itself: its own update is not a reply
                12: _message(
                    12,
                    sender="Owner <owner@mail.example>",
                    subject=f"RE: [NetCoreNOC #{sid}] Alarms",
                    refs=ours,
                    body="Esse host foi excluído.\n\nFrom: NetCoreNOC <noc@example.com>\nold",
                ),
                13: _message(13, sender="stranger@evil.example", subject=f"[NetCoreNOC #{sid}] x"),
                14: _message(14, sender="owner@mail.example", subject="Out", refs=ours, auto=True),
            }
        )
        _serve(monkeypatch, server)
        counts = await mail_loop.tick(store)
        assert counts["posted"] == 1 and counts["known"] == 1, counts
        assert counts["ignored"] == 2 and counts["errors"] == 0, counts
        assert 10 not in server.fetched_whole(), "a message naming no case is never read whole"

        feed = (await admin.get(f"/api/noc/cases/{sid}/feed")).json()["posts"]
        answer = next(p for p in feed if p.get("mail") and p["mail"]["direction"] == "in")
        assert answer["author"]["kind"] == "customer"
        assert answer["mail"]["text"] == "Esse host foi excluído."
        async with store.reading():
            log = await store.noc_mail_log(organization_id=org)
            state = mailread.state_from(await store.get_meta(mailread.STATE_KEY))
        senders = {r["sender"] for r in log if r["direction"] == "in"}
        assert senders == {"owner@mail.example"}, "the stranger and the friend are kept nowhere"
        assert state.cursor.uid == 14 and state.posted == 1 and state.error == ""
        view = (await admin.get("/api/email")).json()
        assert view["inbox"]["posted"] == 1 and view["inbox"]["polled_at"]
        assert "app-password" not in json.dumps(view)

        whole = len(server.fetched_whole())
        again = await mail_loop.tick(store)
        assert again["posted"] == 0 and len(server.fetched_whole()) == whole, again
    finally:
        await admin.aclose()


async def test_a_failed_read_is_said_on_settings_and_moves_nothing(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")

    def refused(*_args: Any, **_kw: Any) -> inbox.Batch:
        raise inbox.InboxError("the server refused the username or password")

    try:
        assert (await admin.post("/api/email", json=_settings())).json()["inbox"][
            "reading"
        ] is False
        await admin.post("/api/email", json=_settings(imap_host="imap.gmail.com"))
        monkeypatch.setattr(inbox, "fetch_new", refused)
        counts = await mail_loop.tick(store)
        assert counts["errors"] == 1
        view = (await admin.get("/api/email")).json()
        assert "refused the username" in view["inbox"]["error"]
        off = await admin.post("/api/email", json=_settings(imap_host=""))
        assert off.json()["imap_host"] == "" and not off.json()["inbox"]["reading"]
    finally:
        await admin.aclose()
