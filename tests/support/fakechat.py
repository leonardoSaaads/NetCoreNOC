"""Telegram, Slack, PagerDuty, Jira and a webhook's receiver, on one local port.

Each keeps what a person would see there — the messages of a chat, an incident and its state, an
issue and its comments — and answers as the real one does, refusals included.
:meth:`FakeChat.next` scripts the answers to come: a limit, an outage, a revoked token.

The shipped documents are used as they are, addresses included: :meth:`FakeChat.patch` puts itself
where the appliance's one HTTP client opens a connection, and says whether each request was allowed
to stay inside the network.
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
from urllib.parse import parse_qs, urlsplit

import pytest

from netcorenoc.crosscutting.net import outbound

BOT_TOKEN = "123456789:" + "A" * 35
SLACK_TOKEN = "xoxb-" + "1" * 24
PAGER_KEY = "0123456789abcdef0123456789abcdef"
JIRA_TOKEN = "jira-token-0123456789"
HOOK_SECRET = "whsec_" + base64.b64encode(b"k" * 32).decode()
HOOK = "https://hooks.example.com/s3cret-path"
GROUP = -1001234567890

Reply = tuple[int, dict[str, Any], dict[str, str]]


class FakeChat:
    def __init__(self) -> None:
        #: Every request: its host and path, and its body.
        self.calls: list[tuple[str, dict[str, Any]]] = []
        #: The hosts asked for that were let be inside this network.
        self.let_inside: set[str] = set()
        #: Telegram: chat -> message id -> what it says now; and which made a reply to which.
        self.chats: dict[int, dict[int, str]] = {GROUP: {}}
        self.titles = {GROUP: "Acme NOC"}
        self.replies: dict[int, int] = {}
        self.pictures: dict[int, bytes] = {}
        self.ticked: list[int] = []
        self.updates: list[dict[str, Any]] = []
        #: Slack: (channel, ts) -> the message, its thread and whether the channel shows it.
        self.slack: dict[tuple[str, str], dict[str, Any]] = {}
        #: PagerDuty: dedup key -> the actions it received, in order.
        self.incidents: dict[str, list[dict[str, Any]]] = {}
        #: Jira: key -> the issue's summary and its comments.
        self.issues: dict[str, dict[str, Any]] = {}
        self.hooks: list[tuple[dict[str, str], dict[str, Any]]] = []
        self._answers: deque[Reply] = deque()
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

            def do_GET(self) -> None:
                self.do_POST()

            def log_message(self, *_args: Any) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def patch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        real = outbound.request

        def request(method: str, url: str, **options: Any) -> outbound.Answer:
            parts = urlsplit(url)
            if parts.hostname == "127.0.0.1":
                return real(method, url, **options)
            if not options.pop("public_only", False):
                self.let_inside.add(parts.netloc)
            query = f"?{parts.query}" if parts.query else ""
            return real(method, f"{self.url}/{parts.netloc}{parts.path}{query}", **options)

        monkeypatch.setattr(outbound, "request", request)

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

    def writes(
        self, text: str, *, chat: int = GROUP, answers: int | None = None, who: str = "Ana"
    ) -> int:
        """Somebody in a Telegram group writes ``text``; the message's number there."""
        made = next(self._ids)
        message: dict[str, Any] = {
            "message_id": made,
            "date": 4_000_000_000,
            "chat": {"id": chat, "title": self.titles.get(chat, "Elsewhere")},
            "from": {"id": 7, "is_bot": False, "first_name": who},
            "text": text,
        }
        if answers is not None:
            message["reply_to_message"] = {"message_id": answers}
        self.updates.append({"update_id": 100 + len(self.updates), "message": message})
        return made

    # -- the systems ---------------------------------------------------------------------------

    def answer(self, path: str, headers: dict[str, str], raw: bytes) -> Reply:
        kind = headers.get("Content-Type", "")
        body: dict[str, Any] = {}
        if kind.startswith("application/x-www-form-urlencoded"):
            body = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
        elif kind.startswith("multipart/form-data"):
            body = _parts(raw, kind.partition("boundary=")[2])
        elif raw:
            body = json.loads(raw)
        host, _, rest = path.lstrip("/").partition("/")
        self.calls.append((f"{host}/{rest}", body))
        if self._answers:
            return self._answers.popleft()
        if host == "api.telegram.org":
            token, _, method = rest.removeprefix("bot").partition("/")
            return self._telegram(token, method, body)
        if host == "slack.com":
            return self._slack(headers.get("Authorization", ""), rest.rsplit("/", 1)[1], body)
        if host.startswith("events."):
            return self._pagerduty(body)
        if host.endswith(".atlassian.net"):
            return self._jira(headers.get("Authorization", ""), rest, body)
        self.hooks.append(({k.lower(): v for k, v in headers.items()}, body))
        return 200, {"path": rest, "Links": 4}, {}

    def _telegram(self, token: str, method: str, body: dict[str, Any]) -> Reply:
        def no(status: int, text: str) -> Reply:
            return status, {"ok": False, "error_code": status, "description": text}, {}

        if token != BOT_TOKEN:
            return no(401, "Unauthorized")
        if method == "getUpdates":
            since = int(body.get("offset") or 0)
            return (
                200,
                {"ok": True, "result": [u for u in self.updates if u["update_id"] >= since]},
                {},
            )
        chat = int(body["chat_id"])
        if chat not in self.chats:
            return no(400, "Bad Request: chat not found")
        messages = self.chats[chat]
        about = {"id": chat, "title": self.titles[chat], "type": "supergroup"}
        text = str(body.get("text") or body.get("caption") or "")
        if method == "setMessageReaction":
            self.ticked.append(int(body["message_id"]))
            return 200, {"ok": True, "result": True}, {}
        if method.startswith("editMessage"):
            known = int(body["message_id"])
            if known not in messages:
                return no(400, "Bad Request: message to edit not found")
            if messages[known] == text:
                return no(400, "Bad Request: message is not modified")
            messages[known] = text
            return 200, {"ok": True, "result": {"message_id": known, "chat": about}}, {}
        made = next(self._ids)
        messages[made] = text
        if method == "sendPhoto":
            self.pictures[made] = body["photo"]
        if reply := body.get("reply_parameters"):
            self.replies[made] = int(reply["message_id"])
        return 200, {"ok": True, "result": {"message_id": made, "chat": about}}, {}

    def _slack(self, authorization: str, method: str, body: dict[str, Any]) -> Reply:
        if authorization != f"Bearer {SLACK_TOKEN}":
            return 200, {"ok": False, "error": "invalid_auth"}, {}
        if method == "conversations.list":
            return 200, {"ok": True, "channels": [{"id": "C0NOC", "name": "acme-noc"}]}, {}
        channel = body["channel"]
        if channel != "C0NOC":
            return 200, {"ok": False, "error": "channel_not_found"}, {}
        if method == "conversations.history":
            since = body.get("oldest", "0")
            said = [m for (_, ts), m in self.slack.items() if float(ts) > float(since)]
            return 200, {"ok": True, "messages": [m for m in said if "thread_ts" not in m]}, {}
        if method == "reactions.add":
            return 200, {"ok": True}, {}
        if method == "chat.update":
            if (channel, body["ts"]) not in self.slack:
                return 200, {"ok": False, "error": "message_not_found"}, {}
            self.slack[channel, body["ts"]] |= body
            return 200, {"ok": True, "channel": channel, "ts": body["ts"]}, {}
        ts = f"4000000000.{next(self._ids):06d}"
        self.slack[channel, ts] = {**body, "ts": ts, "bot_id": "B1"}
        return 200, {"ok": True, "channel": channel, "ts": ts}, {}

    def _pagerduty(self, body: dict[str, Any]) -> Reply:
        if body["routing_key"] != PAGER_KEY:
            return 400, {"status": "invalid event", "errors": ["Invalid routing key"]}, {}
        self.incidents.setdefault(body["dedup_key"], []).append(body)
        return 202, {"status": "success", "dedup_key": body["dedup_key"]}, {}

    def _jira(self, authorization: str, path: str, body: dict[str, Any]) -> Reply:
        known = base64.b64encode(f"noc@acme.example:{JIRA_TOKEN}".encode()).decode()
        if authorization != f"Basic {known}":
            return 401, {"message": "Client must be authenticated to access this resource."}, {}
        rest = path.removeprefix("rest/api/3/")
        if rest == "myself":
            return 200, {"displayName": "Acme NOC"}, {}
        if rest == "issue":
            key = f"NOC-{next(self._ids)}"
            self.issues[key] = {"summary": body["fields"]["summary"], "comments": []}
            return 201, {"id": "1", "key": key}, {}
        key, _, what = rest.removeprefix("issue/").partition("/")
        issue = self.issues.get(key.partition("?")[0])
        if issue is None:
            return 404, {"errorMessages": ["Issue does not exist"]}, {}
        if what == "comment":
            text = body["body"]["content"][0]["content"][0]["text"]
            issue["comments"].append(text)
            return 201, {"id": "1"}, {}
        return 200, {"key": key, "fields": {"status": {"name": "In Progress"}}}, {}


def _parts(raw: bytes, mark: str) -> dict[str, Any]:
    """A multipart form: a file's bytes, any other part's text."""
    out: dict[str, Any] = {}
    for part in raw.split(f"--{mark}".encode())[1:-1]:
        head, _, body = part.strip(b"\r\n").partition(b"\r\n\r\n")
        name = head.split(b'name="', 1)[1].split(b'"', 1)[0].decode()
        out[name] = body if b"filename=" in head else body.decode()
    return out


def verified(headers: dict[str, str], body: dict[str, Any], secret: str) -> bool:
    """What a receiver does with a Standard Webhooks library."""
    raw = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    signed = f"{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode() + raw
    key = base64.b64decode(secret.removeprefix("whsec_"))
    mac = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(headers["webhook-signature"], f"v1,{mac}")
