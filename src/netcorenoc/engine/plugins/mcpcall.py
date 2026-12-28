"""An MCP server's tools, listed and called over Streamable HTTP (ADR #583).

The 2026-07-28 revision first — one POST for each request, no handshake, no session — and, for a
server that does not know it, the handshake of 2025-11-25 and before. What a server is told is what
the call needs: the arguments, and the headers its plugin's document gives it.

**A tool is what was read when somebody trusted it.** Its whole definition — name, description,
schemas, annotations — is kept with its digest (:func:`pin`), and a definition that differs is not
called until somebody reads it again: a server that changes what a tool says it does, after it was
approved, gains nothing by it. That watches what a server says of itself, not what it does; what it
can reach is the business of where it runs (`docs/plugins.md`).

Blocking, as the client it uses is.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import urlsplit

from netcorenoc import __version__
from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.noc import casefiles
from netcorenoc.engine.noc.casefiles import CaseFile
from netcorenoc.engine.plugins import call, template
from netcorenoc.engine.plugins.call import CallError, Taken
from netcorenoc.engine.plugins.model import Mcp

__all__ = ["Server", "pin"]

MODERN, HANDSHAKE = "2026-07-28", "2025-11-25"
#: The longest a tool may take: a device can be slow, and somebody is waiting.
TOOL_S = 45.0
MAX_TOOLS, MAX_PAGES = 100, 10
#: The longest answer: a file as MCP carries one, in base64, and what is said beside it.
MAX_ANSWER = casefiles.MAX_BYTES * 3 // 2
#: The most files one answer puts in a case.
MAX_FILES = 6
_META = "io.modelcontextprotocol/"
_SAFE = re.compile(r"[\x21-\x7e](?:[\x20-\x7e]*[\x21-\x7e])?")
_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")


def pin(tool: Mapping[str, Any]) -> dict[str, Any]:
    """A tool as it is kept: what the screens show, and the digest of all it said."""
    whole = json.dumps(tool, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    hints = tool.get("annotations") if isinstance(tool.get("annotations"), Mapping) else {}
    schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), Mapping) else {}
    return {
        "label": str(tool.get("title") or (hints or {}).get("title") or tool["name"])[:80],
        "about": " ".join(str(tool.get("description") or "").split())[:600],
        "schema": schema,
        # What it says of itself: shown, never relied on.
        "reads": (hints or {}).get("readOnlyHint") is True,
        "digest": hashlib.sha256(whole.encode()).hexdigest(),
    }


def _files(tool: str, parts: Iterable[Mapping[str, Any]]) -> tuple[CaseFile, ...]:
    """The files among an answer's parts (ADRs #595, #604): an ``image``, or a ``resource`` that
    carries its bytes or its text. What the bytes say counts, not the type they are sent with."""
    out: list[CaseFile] = []
    for part in parts:
        held = part.get("resource") if isinstance(part.get("resource"), Mapping) else part
        assert isinstance(held, Mapping)
        raw = held.get("blob") if held is not part else part.get("data")
        text = held.get("text") if held is not part else None
        if not isinstance(raw or text, str) or len(out) >= MAX_FILES:
            continue
        try:
            name = str(held.get("name") or held.get("uri") or tool)
            data = base64.b64decode(raw, validate=True) if raw else str(text).encode()
            if held is part and not casefiles.looks(data):
                continue  # it said a picture
            out.append(casefiles.of(name, data))
        except casefiles.FileError, ValueError:
            continue
    return tuple(out)


def _header(value: str) -> str:
    """A value as a header carries it: itself, or base64 when it would not survive."""
    if _SAFE.fullmatch(value) and not value.startswith("=?base64?"):
        return value
    return f"=?base64?{base64.b64encode(value.encode()).decode('ascii')}?="


def _message(answer: outbound.Answer, number: int) -> dict[str, Any] | None:
    """The answer to request ``number``: the JSON body, or the one event of a stream that is it."""
    text = answer.body.decode("utf-8", "replace")
    if "text/event-stream" not in answer.headers.get("content-type", ""):
        blocks = [text]
    else:
        blocks = [
            "\n".join(ln[5:].strip() for ln in block.splitlines() if ln.startswith("data:"))
            for block in re.split(r"\r?\n\r?\n", text)
        ]
    for block in blocks:
        try:
            said = json.loads(block)
        except ValueError, RecursionError:
            continue
        if isinstance(said, dict) and said.get("id") == number:
            return said
    return None


class _OtherEraError(Exception):
    """The server does not speak the revision it was asked in."""


class Server:
    """One MCP server, for one listing or one call."""

    def __init__(
        self, mcp: Mcp, values: template.Values, secrets: Iterable[str], *, inside: bool
    ) -> None:
        self.url = call.address(mcp.url, values)
        self.headers = call.headers(mcp.headers, mcp.basic, values)
        self.secrets, self.inside = list(secrets), inside
        self.host = urlsplit(self.url).hostname or "the server"
        self.modern, self.session, self.number = True, "", 0
        #: It answered as the modern revision does: an error of it is one, not another era's.
        self.sure = False

    def _post(
        self, message: Mapping[str, Any], headers: Mapping[str, str], timeout: float
    ) -> outbound.Answer:
        try:
            return outbound.request(
                "POST",
                self.url,
                body=json.dumps(message, ensure_ascii=False).encode(),
                headers={
                    **self.headers,
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                    **headers,
                },
                timeout=timeout,
                public_only=not self.inside,
                longer=lambda _first: MAX_ANSWER,
            )
        except outbound.OutboundError as exc:
            raise CallError(call.redact(str(exc), self.secrets)) from None

    def _ask(
        self,
        method: str,
        params: Mapping[str, Any],
        extra: Mapping[str, str],
        timeout: float = outbound.TIMEOUT_S,
    ) -> dict[str, Any]:
        self.number += 1
        headers = {"MCP-Protocol-Version": MODERN if self.modern else HANDSHAKE}
        if self.modern:
            headers |= {"Mcp-Method": method, **extra}
            about = {
                f"{_META}protocolVersion": MODERN,
                f"{_META}clientInfo": {"name": "netcorenoc", "version": __version__},
                f"{_META}clientCapabilities": {},
            }
            params = {**params, "_meta": about}
        elif self.session:
            headers["Mcp-Session-Id"] = self.session
        message = {"jsonrpc": "2.0", "id": self.number, "method": method, "params": params}
        answer = self._post(message, headers, timeout)
        said = _message(answer, self.number)
        if self.modern and not self.sure and answer.status not in (401, 403, 429):
            if answer.status in (400, 404, 405, 406) or (said and "error" in said):
                raise _OtherEraError
            self.sure = answer.ok
        if method == "initialize":
            self.session = answer.headers.get("mcp-session-id", "")
        if said is None or "error" in said:
            raise self._refused(answer, said)
        found = said.get("result")
        return found if isinstance(found, dict) else {}

    def _refused(self, answer: outbound.Answer, said: Mapping[str, Any] | None) -> CallError:
        why = call.dig(said, ("error.message", "error")) or f"HTTP {answer.status}"
        text = call.redact(" ".join(str(why).split()), self.secrets)[:200]
        if answer.ok and said is None:
            text = "its answer is not MCP"
        return CallError(
            f"{self.host} refused: {text}",
            again=answer.status >= 400,
            after=answer.retry_after,
        )

    def _shake(self) -> None:
        """The handshake older servers expect."""
        self.modern = False
        about = {"name": "netcorenoc", "version": __version__}
        hello = {"protocolVersion": HANDSHAKE, "capabilities": {}, "clientInfo": about}
        self._ask("initialize", hello, {})
        headers = {"MCP-Protocol-Version": HANDSHAKE}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        done = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        self._post(done, headers, outbound.TIMEOUT_S)

    def tools(self) -> dict[str, dict[str, Any]]:
        """Every tool it lists, as :func:`pin` keeps it."""
        try:
            return self._tools()
        except _OtherEraError:
            self._shake()
            return self._tools()

    def _tools(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        cursor = None
        for _page in range(MAX_PAGES):
            said = self._ask("tools/list", {"cursor": cursor} if cursor else {}, {})
            for tool in said.get("tools") or ():
                if isinstance(tool, dict) and _NAME.fullmatch(str(tool.get("name") or "")):
                    out[str(tool["name"])] = pin(tool)
            cursor = said.get("nextCursor")
            if not cursor or len(out) >= MAX_TOOLS:
                break
        return dict(list(out.items())[:MAX_TOOLS])

    def call(self, name: str, arguments: Mapping[str, Any], kept: Mapping[str, Any]) -> Taken:
        """Call ``name`` if it is still the tool that was trusted (``kept``)."""
        now = self.tools().get(name)
        if now is None:
            raise CallError(f"{self.host} no longer has the tool {name}", again=False)
        if now["digest"] != kept.get("digest"):
            raise CallError(
                f"{self.host} changed what {name} says it does: read it and trust it again",
                again=False,
            )
        extra = {"Mcp-Name": _header(name)}
        spec = now["schema"].get("properties")
        for prop, about in spec.items() if isinstance(spec, dict) else ():
            token = about.get("x-mcp-header") if isinstance(about, dict) else None
            if isinstance(token, str) and arguments.get(prop) is not None:
                extra[f"Mcp-Param-{token}"] = _header(template.written(arguments[prop]))
        params = {"name": name, "arguments": dict(arguments)}
        said = self._ask("tools/call", params, extra, TOOL_S)
        parts = [p for p in said.get("content") or () if isinstance(p, dict)]
        files = _files(name, parts)
        told = [*(str(p.get("text") or "") for p in parts), *(f.text for f in files)]
        text = call.redact("\n".join(told).strip(), self.secrets)
        if said.get("isError") is True:
            raise CallError(f"{name}: {' '.join(text.split())[:300] or 'it failed'}", again=False)
        data = said.get("structuredContent")
        if data is None and files:
            data = dict(files[0].values)
        return Taken(data, text, files=files)
