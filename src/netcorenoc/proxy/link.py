"""The proxy's link to the server, and its trap socket (ADR #512).

Split from `forwarder.py`: what talks to the network — one HTTPS POST of one batch with the
broker's token, the probe `netcorenoc-proxy test` sends, the server's answers in words, and binding
the UDP socket with the cause of a refusal named.
"""

from __future__ import annotations

import errno
import json
import socket
import ssl
import urllib.error
import urllib.request
from typing import Any

from netcorenoc.proxy.config import ProxyConfig, check_server

__all__ = ["Link", "bind", "explain", "probe_body"]


class Link:
    """The HTTPS link to the server: one batch posted, its answer read. The token goes only here,
    only to the server named, only encrypted (`check_server`)."""

    def __init__(self, config: ProxyConfig) -> None:
        self.config = config
        self.server = check_server(config.server)

    def post(self, body: bytes) -> tuple[int, dict[str, object]]:
        request = urllib.request.Request(
            f"{self.server}/api/brokers/ingest",
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.config.token}",
                "Content-Type": "application/json",
                "User-Agent": f"netcorenoc-proxy/{self.config.version or 'dev'}",
            },
        )
        context = ssl.create_default_context(cafile=self.config.ca_file)
        try:
            with urllib.request.urlopen(request, timeout=30, context=context) as response:  # nosec B310
                return int(response.status), dict(json.loads(response.read() or b"{}"))
        except urllib.error.HTTPError as exc:
            try:
                detail: dict[str, object] = dict(json.loads(exc.read() or b"{}"))
            except ValueError:
                detail = {}
            return int(exc.code), detail
        except (urllib.error.URLError, TimeoutError) as exc:
            raise ConnectionError(str(getattr(exc, "reason", exc))) from exc


def probe_body(stream: str, version: str, probe_id: str, report: dict[str, Any]) -> bytes:
    """An empty batch carrying a probe: numbered as a heartbeat, which the server never counts."""
    return json.dumps(
        {
            "stream": stream,
            "first": 1,
            "last": 0,
            "version": version[:40],
            "records": [],
            "probe": probe_id,
            **report,
        }
    ).encode()


#: The server's answers a proxy meets, and what to do about each.
_ANSWERS = {
    401: "the token was refused — it is wrong, or a new one was issued on the broker's page",
    403: "the broker is switched off in NetCoreNOC",
    413: "the batch was too large for a proxy in front of the server",
    429: "too many requests from this address — it slows down by itself",
    503: "the server cannot store traps right now — they wait here",
}


def explain(status: int, answer: dict[str, object]) -> str:
    detail = answer.get("detail")
    return f"HTTP {status}: {_ANSWERS.get(status, detail or 'an unexpected answer')}"


def bind(config: ProxyConfig) -> socket.socket:
    """The trap socket, or a ``SystemExit`` naming the cause and the fix."""
    family = socket.AF_INET6 if ":" in config.host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_DGRAM)
    try:
        sock.bind((config.host, config.port))
    except OSError as exc:
        sock.close()
        where = f"UDP {config.host}:{config.port}"
        if exc.errno in (errno.EACCES, errno.EPERM):
            raise SystemExit(
                f"cannot listen on {where}: permission denied. A port below 1024 needs the "
                "CAP_NET_BIND_SERVICE capability (the systemd unit grants it) or a port above 1024"
            ) from exc
        if exc.errno == errno.EADDRINUSE:
            raise SystemExit(
                f"cannot listen on {where}: another program holds it — often snmptrapd. Stop it "
                "(systemctl disable --now snmptrapd) or choose another listen port"
            ) from exc
        raise SystemExit(f"cannot listen on {where}: {exc}") from exc
    return sock
