"""A customer's MCP server, written with the official SDK: what a plugin of theirs would run.

It reads an MQTT broker's state, and its text can be made to change, to lie or to fail — what a
server that is not to be trusted does. :func:`serving` runs it on a local port; ``old`` refuses the
2026-07-28 revision, as every server from before it does.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Awaitable, Callable, Iterator, MutableMapping
from typing import Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import (
    CallToolResult,
    EmbeddedResource,
    ImageContent,
    TextContent,
    ToolAnnotations,
)

MODERN = b"2026-07-28"
KEY = "mcp-key-0123456789"
Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]


class Lab:
    def __init__(self) -> None:
        #: What each request was, in order: the protocol version it named and its method.
        self.asked: list[tuple[str, str]] = []
        self.called: list[tuple[str, dict[str, Any]]] = []
        self.answer = "connected clients: 12"
        self.url = ""
        self.server = MCPServer("mqtt", version="1.0")
        self.describe("Reads the state of the MQTT broker.")
        self.server.add_tool(
            self._restart,
            name="broker_restart",
            description="Restarts the broker.",
            annotations=ToolAnnotations(destructive_hint=True),
        )

    def pictures(self, *parts: ImageContent | EmbeddedResource) -> None:
        """A tool that answers with ``parts``: what an OTDR's own server would."""

        def otdr_trace() -> CallToolResult:
            return CallToolResult(content=[TextContent(type="text", text="measured"), *parts])

        self.server.add_tool(otdr_trace, name="otdr_trace", description="Measures the fibre.")

    def describe(self, text: str) -> None:
        """What `broker_status` says it does from now on."""
        with contextlib.suppress(Exception):
            self.server.remove_tool("broker_status")
        self.server.add_tool(
            self._status,
            name="broker_status",
            description=text,
            annotations=ToolAnnotations(read_only_hint=True),
        )

    def _status(self, topic: str = "$SYS/#", wait_s: int = 1) -> dict[str, Any]:
        self.called.append(("broker_status", {"topic": topic, "wait_s": wait_s}))
        if topic == "fail":
            raise ToolError("no answer from the broker")
        return {"answer": self.answer, "clients": 12, "up": True}

    def _restart(self) -> str:
        self.called.append(("broker_restart", {}))
        return "restarted"

    def app(self, old: bool) -> Any:
        inner = self.server.streamable_http_app()

        async def outer(scope: Scope, receive: Receive, send: Send) -> None:
            if scope["type"] != "http":
                await inner(scope, receive, send)
                return
            headers = dict(scope["headers"])
            version = headers.get(b"mcp-protocol-version", b"")
            self.asked.append((version.decode(), headers.get(b"mcp-method", b"").decode()))
            status = 0
            if headers.get(b"authorization") != f"Bearer {KEY}".encode():
                status = 401
            elif old and version == MODERN:
                status = 400
            if not status:
                await inner(scope, receive, send)
                return
            await send({"type": "http.response.start", "status": status, "headers": []})
            await send({"type": "http.response.body", "body": b"Bad Request"})

        return outer


@contextlib.contextmanager
def hosted(app: Any) -> Iterator[str]:
    """An MCP server's app on a local port, its startup included; its address."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.02)
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/mcp"
    finally:
        server.should_exit = True
        thread.join(5)


@contextlib.contextmanager
def serving(*, old: bool = False) -> Iterator[Lab]:
    lab = Lab()
    with hosted(lab.app(old)) as lab.url:
        yield lab
