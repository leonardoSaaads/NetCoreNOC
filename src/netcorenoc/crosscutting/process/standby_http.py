"""What a standby answers on the console's port while it waits for the schema (ADR #542).

A standby has no engine, no API and no console: it waits for the instance lock (`lifecycle.py`).
Its orchestrator still asks two things of it, on the port the console will use once it leads:

* ``GET /healthz`` — *is the process alive?* — **200**, ``{"status": "standby"}``. A liveness probe
  that failed here would restart, again and again, the one process ready to take over.
* ``GET /readyz`` and everything else — **503**, with ``Retry-After``. Not ready, so the Services
  send it neither traps nor requests; and no page, no API and no detail beyond the one word.

Once the lock is taken it goes on answering while the engine warms up, so the new leader stays
Ready and the traps' Service keeps sending to the receiver that already spools them (the lab
measured ~8 s on half a core); ``/healthz`` stays alive for a bounded time only, so a start that
hangs is still restarted. It runs on a thread and an event loop of its own — that warm-up holds the
main loop for seconds at a time, and the lab's probes timed out on it — and it hands its listening
socket to the real server, so a request that arrives between the two waits instead of being refused.

Kept to the standard library's ``asyncio`` server on purpose: nothing of the application is loaded
to answer it. A request line or header block that is too long or too slow is dropped — this port
faces the same network as the console.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import socket
import ssl
import threading
from collections.abc import Callable, Coroutine
from typing import Any

__all__ = ["HEADER_LIMIT", "READ_TIMEOUT_S", "ProbeServer", "answer", "serve", "tls_context"]

#: The most a request's line and headers may hold, and how long they may take to arrive.
HEADER_LIMIT = 8192
READ_TIMEOUT_S = 5.0
#: How long a closing server lets a request it already accepted finish before cutting it.
CLOSE_WAIT_S = 1.0

_REASONS = {200: "OK", 400: "Bad Request", 503: "Service Unavailable"}


def answer(request_line: bytes, alive: bool = True) -> tuple[int, dict[str, str]]:
    """The status and body for one request line: alive on ``/healthz``, unavailable elsewhere."""
    parts = request_line.decode("latin-1").split()
    if len(parts) != 3 or not parts[2].startswith("HTTP/"):
        return 400, {"status": "bad request"}
    method, target = parts[0], parts[1].split("?", 1)[0]
    if alive and method in ("GET", "HEAD") and target == "/healthz":
        return 200, {"status": "standby"}
    return 503, {"status": "standby"}


async def _handle(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, alive: Callable[[], bool]
) -> None:
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            head = await reader.readuntil(b"\r\n\r\n")
    except TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, OSError:
        writer.close()
        return
    status, body = answer(head.split(b"\r\n", 1)[0], alive())
    payload = b"" if head.startswith(b"HEAD ") else json.dumps(body).encode()
    lines = [
        f"HTTP/1.1 {status} {_REASONS[status]}",
        "Content-Type: application/json",
        f"Content-Length: {len(payload)}",
        "Cache-Control: no-store",
        "X-Content-Type-Options: nosniff",
        "Connection: close",
        *(["Retry-After: 5"] if status == 503 else []),
    ]
    with contextlib.suppress(OSError):
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode() + payload)
        await writer.drain()
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()


def tls_context(cert: str, key: str) -> ssl.SSLContext:
    """The console's certificate, TLS 1.2 at least: a probe over HTTPS sees what it will see."""
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


class ProbeServer:
    """The probe server on a thread and an event loop of its own (see the module's text)."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="probes", daemon=True)
        self._server: asyncio.Server | None = None

    @property
    def port(self) -> int:
        assert self._server is not None
        return int(self._server.sockets[0].getsockname()[1])

    async def start(
        self, host: str, port: int, context: ssl.SSLContext | None, alive: Callable[[], bool]
    ) -> None:
        handle = functools.partial(_handle, alive=alive)
        listen = asyncio.start_server(
            handle, host, port, ssl=context, limit=HEADER_LIMIT, reuse_address=True
        )
        self._thread.start()
        try:
            self._server = await self._call(listen)
        except BaseException:
            await self._end()
            raise

    async def close(self, keep: bool = False) -> list[socket.socket]:
        """Stop answering. With ``keep``, the listening sockets stay open and are returned, for the
        console's own server to accept on; a connection that arrives meanwhile waits in the
        backlog."""
        assert self._server is not None
        kept = [sock.dup() for sock in self._server.sockets] if keep else []
        await self._call(self._shut(self._server))
        await self._end()
        return kept

    @staticmethod
    async def _shut(server: asyncio.Server) -> None:
        server.close()
        try:
            async with asyncio.timeout(CLOSE_WAIT_S):
                await server.wait_closed()
        except TimeoutError:  # a client that holds its connection open
            server.close_clients()
            await server.wait_closed()

    async def _call[T](self, coroutine: Coroutine[Any, Any, T]) -> T:
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(coroutine, self._loop))

    async def _end(self) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        await asyncio.to_thread(self._thread.join)
        self._loop.close()


async def serve(
    host: str, port: int, context: ssl.SSLContext | None, alive: Callable[[], bool] = lambda: True
) -> ProbeServer:
    """Listen on the console's address until the caller closes the server; ``/healthz`` answers
    alive while ``alive()`` holds."""
    server = ProbeServer()
    await server.start(host, port, context, alive)
    return server
