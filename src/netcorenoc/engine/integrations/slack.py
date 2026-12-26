"""Slack: an app that writes to a channel (ADR #580).

One message for each case, updated in place, and its thread for what happens next. A reply that
somebody must see — nobody took it, the agents handed it over, it got worse — is also shown in the
channel; the others stay in the thread. Slack takes about one message a second in a channel.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.integrations.model import (
    TEST,
    Connection,
    Field,
    IntegrationError,
    Kind,
    Notice,
    SendError,
    Sent,
)

__all__ = ["API", "KIND"]

API = "https://slack.com/api"
_TOKEN = re.compile(r"xoxb-[A-Za-z0-9-]{20,200}")
_CHANNEL = re.compile(r"#?[^\s#@<>&,]{1,80}")
_COLOUR = {"critical": "#d92d20", "major": "#f79009", "minor": "#eaaa08"}
_OVER = "#12b76a"
#: What the thread also shows in the channel: somebody has to act.
_ASKS = frozenset({"late", "people", "raised"})
_GONE = frozenset({"message_not_found", "cant_update_message", "edit_window_closed"})
_WORDS = {
    "invalid_auth": "Slack does not accept this token: copy the app's bot token again",
    "not_authed": "Slack does not accept this token: copy the app's bot token again",
    "token_revoked": "the app lost its access: install it again and copy the new token",  # nosec B105
    "account_inactive": "the app was removed from the workspace: install it again",
    "missing_scope": "the app may not write: give it chat:write and chat:write.public",
    "channel_not_found": "there is no such channel, or it is private: invite the app to it",
    "not_in_channel": "the app is not in that channel: invite it",
    "is_archived": "the channel is archived",
}
#: This message is the problem, not the destination.
_NEVER = frozenset({"msg_too_long", "invalid_blocks", "invalid_attachments", "no_text"})
_MANIFEST = {
    "display_information": {
        "name": "NetCoreNOC",
        "description": "The NOC's cases, where the team already is",
    },
    "features": {"bot_user": {"display_name": "NetCoreNOC", "always_online": True}},
    "oauth_config": {"scopes": {"bot": ["chat:write", "chat:write.public"]}},
}
#: Slack's page for a new app, with the app already described.
CREATE_APP = "https://api.slack.com/apps?new_app=1&manifest_json=" + quote(
    json.dumps(_MANIFEST, separators=(",", ":")), safe=""
)


class _RefusedError(Exception):
    pass


def _call(connection: Connection, method: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        answer = outbound.request(
            "POST",
            f"{API}/{method}",
            body=json.dumps({"unfurl_links": False, "unfurl_media": False, **params}).encode(),
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Authorization": f"Bearer {connection.secrets['token']}",
            },
        )
    except outbound.OutboundError as exc:
        raise SendError(str(exc)) from exc
    if answer.status == 429:
        raise SendError("Slack asked to wait", after=answer.retry_after)
    said = answer.json()
    if said is None or not answer.ok:
        raise SendError(f"Slack answered HTTP {answer.status}")
    if not said.get("ok"):
        raise _RefusedError(str(said.get("error") or "unknown_error")[:80])
    return said


def _plain(text: str) -> str:
    """Text as text: Slack reads `<!channel>` and links between these three characters."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _link(notice: Notice) -> str:
    return f"\n<{_plain(notice.url)}|Open the case>" if notice.url else ""


def _message(notice: Notice, line: str = "") -> dict[str, Any]:
    about = [notice.priority.capitalize(), notice.customer, notice.status, notice.owner]
    body = f"*{_plain(notice.subject)}*\n" + _plain(" · ".join(a for a in about if a))
    head = f"{_plain(line)}\n" if line else ""
    section = {"type": "mrkdwn", "text": (head + body)[:2800] + _link(notice)}
    colour = _OVER if notice.over else _COLOUR.get(notice.priority, "#667085")
    return {
        "text": _plain(f"{line} {notice.subject}".strip()),
        "attachments": [{"color": colour, "blocks": [{"type": "section", "text": section}]}],
    }


def _update(connection: Connection, notice: Notice) -> bool:
    """Bring the case's message up to date; False when Slack no longer has it."""
    channel, _, ts = (notice.thread or "").partition(":")
    try:
        _call(connection, "chat.update", {"channel": channel, "ts": ts, **_message(notice)})
    except _RefusedError as refused:
        if str(refused) in _GONE:
            return False
        raise
    return True


def _send(connection: Connection, notice: Notice) -> Sent:
    channel = connection.config["channel"]
    if notice.event == TEST:
        _call(connection, "chat.postMessage", {"channel": channel, "text": _plain(notice.line)})
        return Sent(place=channel)
    if notice.thread and _update(connection, notice):
        if notice.loud:
            where, _, ts = notice.thread.partition(":")
            reply = {"channel": where, "thread_ts": ts, "text": _plain(notice.line)}
            reply_broadcast = notice.event in _ASKS
            _call(connection, "chat.postMessage", {**reply, "reply_broadcast": reply_broadcast})
        return Sent(notice.thread)
    if not notice.loud:
        return Sent()
    said = _call(
        connection, "chat.postMessage", {"channel": channel, **_message(notice, notice.line)}
    )
    return Sent(f"{said['channel']}:{said['ts']}")


def send(connection: Connection, notice: Notice) -> Sent:
    try:
        return _send(connection, notice)
    except _RefusedError as refused:
        code = str(refused)
        words = _WORDS.get(code, f"Slack refused: {code}")
        raise SendError(words, again=code not in _NEVER) from refused


def _clean(config: Mapping[str, str], secrets: Mapping[str, str]) -> None:
    if "token" in secrets and not _TOKEN.fullmatch(secrets["token"]):
        raise IntegrationError("that is not a bot token: it starts with xoxb-")
    if "channel" in config and not _CHANNEL.fullmatch(config["channel"]):
        raise IntegrationError("the channel is a name, as in #noc, or its id")


KIND = Kind(
    id="slack",
    label="Slack",
    about="A channel of your workspace, one thread for each case.",
    fields=(
        Field(
            "token",
            "Bot token",
            secret=True,
            placeholder="xoxb-…",
            help="Create the app, install it, and copy its Bot User OAuth Token.",
            link=("Create the Slack app", CREATE_APP),
            max_len=260,
        ),
        Field(
            "channel",
            "Channel",
            placeholder="#noc",
            help="A private channel must invite the app first.",
            max_len=80,
        ),
    ),
    send=send,
    events=("opened", "late", "people", "resolved"),
    min_priority="minor",
    pace_s=1.1,
    follows=True,
    clean=_clean,
)
