"""Telegram, Slack, PagerDuty and a webhook's receiver, on one local port.

Each keeps what a person would see there — the messages of a chat, an incident and its state — and
answers as the real one does, refusals included. :meth:`FakeChat.next` scripts the answers to come:
a limit, an outage, a revoked token. The adapters reach it through the module constants that name
their hosts (:meth:`FakeChat.patch`), so nothing in the product knows it exists.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import itertools
import json
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from netcorenoc.engine.integrations import pagerduty, slack, telegram

BOT_TOKEN = "123456789:" + "A" * 35
SLACK_TOKEN = "xoxb-" + "1" * 24
PAGER_KEY = "0123456789abcdef0123456789abcdef"
HOOK_SECRET = "whsec_" + base64.b64encode(b"k" * 32).decode()
GROUP = -1001234567890


class FakeChat:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        #: Telegram: chat -> message id -> what it says now; and which made a reply to which.
        self.chats: dict[int, dict[int, str]] = {GROUP: {}}
        self.titles = {GROUP: "NOC night shift"}
        self.replies: dict[int, int] = {}
        #: Slack: (channel, ts) -> the message, its thread and whether the channel shows it.
        self.slack: dict[tuple[str, str], dict[str, Any]] = {}
        #: PagerDuty: dedup key -> the actions it received, in order.
        self.incidents: dict[str, list[dict[str, Any]]] = {}
        self.hooks: list[tuple[dict[str, str], dict[str, Any]]] = []
        self.updates: list[dict[str, Any]] = []
        self._answers: deque[tuple[int, dict[str, Any], dict[str, str]]] = deque()
        self._ids = itertools.count(1)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                status, body, headers = outer.answer(self.path, dict(self.headers), raw)
                data = json.dumps(body).encode()
                self.send_response(status)
                for name, value in {"Content-Type": "application/json", **headers}.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_args: Any) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def patch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(telegram, "API", f"{self.url}/telegram")
        monkeypatch.setattr(slack, "API", f"{self.url}/slack")
        hosts = {region: f"{self.url}/pager-{region}" for region in pagerduty.HOSTS}
        monkeypatch.setattr(pagerduty, "HOSTS", hosts)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def next(
        self, status: int, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None
    ) -> None:
        """The next request, whoever it is for, is answered with this."""
        self._answers.append((status, body or {}, headers or {}))

    def told(self, what: str) -> list[dict[str, Any]]:
        """The bodies of the calls whose name ends so, in order."""
        return [body for name, body in self.calls if name.endswith(what)]

    # -- the systems ---------------------------------------------------------------------------

    def answer(
        self, path: str, headers: dict[str, str], raw: bytes
    ) -> tuple[int, dict[str, Any], dict[str, str]]:
        body = json.loads(raw)
        self.calls.append((path, body))
        if self._answers:
            return self._answers.popleft()
        if path.startswith("/telegram/bot"):
            token, _, method = path.removeprefix("/telegram/bot").partition("/")
            return self._telegram(token, method, body)
        if path.startswith("/slack/"):
            return self._slack(headers.get("Authorization", ""), path.rsplit("/", 1)[1], body)
        if path.startswith("/pager-"):
            return self._pagerduty(body)
        self.hooks.append(({k.lower(): v for k, v in headers.items()}, body))
        return 200, {}, {}

    def _telegram(
        self, token: str, method: str, body: dict[str, Any]
    ) -> tuple[int, dict[str, Any], dict[str, str]]:
        def no(status: int, text: str) -> tuple[int, dict[str, Any], dict[str, str]]:
            return status, {"ok": False, "error_code": status, "description": text}, {}

        if token != BOT_TOKEN:
            return no(401, "Unauthorized")
        if method == "getMe":
            return 200, {"ok": True, "result": {"id": 1, "username": "acme_noc_bot"}}, {}
        if method == "getUpdates":
            return 200, {"ok": True, "result": self.updates}, {}
        chat = int(body["chat_id"])
        if chat not in self.chats:
            return no(400, "Bad Request: chat not found")
        messages = self.chats[chat]
        about = {"id": chat, "title": self.titles[chat], "type": "supergroup"}
        if method == "editMessageText":
            known = int(body["message_id"])
            if known not in messages:
                return no(400, "Bad Request: message to edit not found")
            if messages[known] == body["text"]:
                return no(400, "Bad Request: message is not modified")
            messages[known] = body["text"]
            return 200, {"ok": True, "result": {"message_id": known, "chat": about}}, {}
        made = next(self._ids)
        messages[made] = body["text"]
        if reply := body.get("reply_parameters"):
            self.replies[made] = int(reply["message_id"])
        return 200, {"ok": True, "result": {"message_id": made, "chat": about}}, {}

    def _slack(
        self, authorization: str, method: str, body: dict[str, Any]
    ) -> tuple[int, dict[str, Any], dict[str, str]]:
        if authorization != f"Bearer {SLACK_TOKEN}":
            return 200, {"ok": False, "error": "invalid_auth"}, {}
        channel = {"#noc": "C0NOC"}.get(body["channel"], body["channel"])
        if channel != "C0NOC":
            return 200, {"ok": False, "error": "channel_not_found"}, {}
        if method == "chat.update":
            if (channel, body["ts"]) not in self.slack:
                return 200, {"ok": False, "error": "message_not_found"}, {}
            self.slack[channel, body["ts"]] |= body
            return 200, {"ok": True, "channel": channel, "ts": body["ts"]}, {}
        ts = f"1766.{next(self._ids):04d}"
        self.slack[channel, ts] = dict(body)
        return 200, {"ok": True, "channel": channel, "ts": ts}, {}

    def _pagerduty(self, body: dict[str, Any]) -> tuple[int, dict[str, Any], dict[str, str]]:
        if body["routing_key"] != PAGER_KEY:
            return 400, {"status": "invalid event", "errors": ["Invalid routing key"]}, {}
        self.incidents.setdefault(body["dedup_key"], []).append(body)
        return 202, {"status": "success", "dedup_key": body["dedup_key"]}, {}


def verified(headers: dict[str, str], body: dict[str, Any], secret: str) -> bool:
    """What a receiver does with a Standard Webhooks library."""
    raw = json.dumps(body, separators=(",", ":")).encode()
    signed = f"{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode() + raw
    key = base64.b64decode(secret.removeprefix("whsec_"))
    mac = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(headers["webhook-signature"], f"v1,{mac}")
