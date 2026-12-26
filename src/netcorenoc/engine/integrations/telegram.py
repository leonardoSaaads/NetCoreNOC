"""Telegram: a bot that writes to a group or a person (ADR #580).

One message for each case, edited in silence so that it always says how the case is, and a reply to
it for each notice that should make a sound. The Bot API's own limits are one message a second in a
chat and twenty a minute in a group.

The token is part of the address, so an error here is only ever Telegram's own description or the
host's name (`crosscutting/net/outbound.py` never quotes an address).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import replace
from html import escape
from typing import Any

from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.integrations.model import (
    TEST,
    Connection,
    Field,
    IntegrationError,
    Kind,
    Notice,
    Place,
    Places,
    SendError,
    Sent,
)

__all__ = ["API", "KIND"]

API = "https://api.telegram.org"
_TOKEN = re.compile(r"[0-9]{5,20}:[A-Za-z0-9_-]{30,80}")
_CHAT = re.compile(r"-?[0-9]{1,20}|@[A-Za-z0-9_]{4,64}")
_MARK = {"critical": "🔴", "major": "🟠", "minor": "🟡"}
#: An edit Telegram has nothing to do for, and one it can no longer do.
_SAME = "message is not modified"
_GONE = ("message to edit not found", "message can't be edited", "message_id_invalid")


class _RefusedError(Exception):
    def __init__(self, status: int, text: str, parameters: dict[str, Any]) -> None:
        super().__init__(text)
        self.status, self.text, self.parameters = status, text, parameters


def _call(token: str, method: str, params: dict[str, Any]) -> Any:
    try:
        answer = outbound.request(
            "POST",
            f"{API}/bot{token}/{method}",
            body=json.dumps(params).encode(),
            headers={"Content-Type": "application/json"},
        )
    except outbound.OutboundError as exc:
        raise SendError(str(exc)) from exc
    said = answer.json() or {}
    if answer.ok and said.get("ok"):
        return said.get("result")
    parameters = said.get("parameters")
    raise _RefusedError(
        answer.status,
        str(said.get("description") or f"HTTP {answer.status}")[:200],
        parameters if isinstance(parameters, dict) else {},
    )


def _error(refused: _RefusedError) -> SendError:
    """Telegram's refusal as what to do about it."""
    text = refused.text.lower()
    if refused.status == 429:
        after = refused.parameters.get("retry_after")
        return SendError(
            "Telegram asked to wait", after=float(after) if isinstance(after, int) else None
        )
    if refused.status in (401, 404):
        return SendError("Telegram does not know this bot token: copy it again from BotFather")
    if refused.status == 403 or "chat not found" in text:
        return SendError("the bot is not in that chat: add it to the group, or write to it first")
    if refused.status == 409:
        return SendError("this bot already answers another program: create one for NetCoreNOC")
    if refused.status == 400:
        return SendError(f"Telegram refused: {refused.text}", again=False)
    return SendError(f"Telegram answered {refused.text}")


def _text(notice: Notice) -> str:
    """The case's own message: what it is, how it is, where to open it."""
    mark = "✅" if notice.over else _MARK.get(notice.priority, "")
    lines = [f"{mark} <b>{escape(notice.subject, quote=False)}</b>"]
    about = [notice.priority.capitalize(), notice.customer]
    lines.append(escape(" · ".join(a for a in about if a), quote=False))
    state = f"{notice.status} — {notice.owner}" if notice.owner else notice.status
    lines.append(escape(state, quote=False))
    return "\n".join(lines) + _link(notice)


def _link(notice: Notice) -> str:
    return f'\n<a href="{escape(notice.url)}">Open the case</a>' if notice.url else ""


def _say(connection: Connection, method: str, params: dict[str, Any]) -> Any:
    return _call(
        connection.secrets["token"],
        method,
        {
            "chat_id": connection.config["chat"],
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
            **params,
        },
    )


def _name(chat: Mapping[str, Any]) -> str:
    """A chat as its people call it: the group's title, the person's name."""
    person = " ".join(filter(None, (chat.get("first_name"), chat.get("last_name"))))
    return str(chat.get("title") or person or chat.get("id") or "")[:120]


def _edit(connection: Connection, notice: Notice) -> bool:
    """Bring the case's message up to date; False when Telegram no longer has it."""
    try:
        params = {"message_id": int(notice.thread or 0), "text": _text(notice)}
        _say(connection, "editMessageText", params)
    except _RefusedError as refused:
        text = refused.text.lower()
        if any(gone in text for gone in _GONE):
            return False
        if _SAME not in text:
            raise
    return True


def _send(connection: Connection, notice: Notice) -> Sent:
    if notice.event == TEST:
        made = _say(connection, "sendMessage", {"text": escape(notice.line, quote=False)})
        return Sent(place=_name(made["chat"]))
    if notice.thread and _edit(connection, notice):
        if notice.loud:
            reply = {"message_id": int(notice.thread), "allow_sending_without_reply": True}
            line = escape(notice.line, quote=False) + _link(notice)
            _say(connection, "sendMessage", {"text": line, "reply_parameters": reply})
        return Sent(notice.thread)
    if not notice.loud:
        return Sent()
    head = escape(notice.line, quote=False)
    made = _say(connection, "sendMessage", {"text": f"{head}\n{_text(notice)}"})
    return Sent(str(made["message_id"]))


def send(connection: Connection, notice: Notice) -> Sent:
    try:
        return _send(connection, notice)
    except _RefusedError as refused:
        moved = refused.parameters.get("migrate_to_chat_id")
        if not isinstance(moved, int):
            raise _error(refused) from refused
    # The group became a supergroup, which has another id and none of the old messages.
    config = {**connection.config, "chat": str(moved)}
    fresh = replace(notice, thread=None, loud=True)
    try:
        sent = _send(Connection(connection.ref, config, connection.secrets), fresh)
    except _RefusedError as refused:
        raise _error(refused) from refused
    return Sent(sent.thread, config, sent.place)


def find(connection: Connection) -> Places:
    """The chats the bot has seen, newest first, and the link that adds it to a group."""
    token = connection.secrets["token"]
    try:
        bot = _call(token, "getMe", {})
        wanted = ["message", "my_chat_member", "channel_post"]
        updates = _call(token, "getUpdates", {"limit": 100, "allowed_updates": wanted})
    except _RefusedError as refused:
        raise _error(refused) from refused
    places: dict[str, Place] = {}
    for update in reversed(updates or []):
        said: dict[str, Any] = next(
            (update[k] for k in wanted if isinstance(update.get(k), dict)), {}
        )
        chat = said.get("chat") or {}
        if not isinstance(chat.get("id"), int):
            continue
        places.setdefault(str(chat["id"]), Place(str(chat["id"]), _name(chat)))
    username = str(bot.get("username") or "")
    link = None
    if re.fullmatch(r"[A-Za-z0-9_]{3,64}", username):
        link = (f"Add @{username} to a group", f"https://t.me/{username}?startgroup=netcorenoc")
    return Places(tuple(places.values()), link)


def _clean(config: Mapping[str, str], secrets: Mapping[str, str]) -> None:
    if "token" in secrets and not _TOKEN.fullmatch(secrets["token"]):
        raise IntegrationError("that is not a bot token: BotFather gives one like 123456:ABC…")
    if "chat" in config and not _CHAT.fullmatch(config["chat"]):
        raise IntegrationError("the chat is a number, as in -1001234567890, or a public @name")


KIND = Kind(
    id="telegram",
    label="Telegram",
    about="A group or a person, through a bot of yours.",
    fields=(
        Field(
            "token",
            "Bot token",
            secret=True,
            placeholder="123456789:ABC…",
            help="Send /newbot to BotFather and copy the token it answers with.",
            link=("Open BotFather", "https://t.me/BotFather"),
        ),
        Field(
            "chat",
            "Chat",
            placeholder="-1001234567890",
            help="Add the bot to the group, then find it here.",
            found=True,
            max_len=64,
        ),
    ),
    send=send,
    events=("opened", "late", "people", "resolved"),
    min_priority="minor",
    pace_s=3.0,
    follows=True,
    clean=_clean,
    find=find,
)
