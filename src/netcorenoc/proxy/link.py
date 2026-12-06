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
        context = ssl.create_default_context(cafile=config.ca_file)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        # The HTTP proxy named in the configuration, or none: never one from the environment
        # (HTTPS_PROXY), which `test` would not see and a service manager may or may not set.
        proxies = (
            {"https": config.http_proxy, "http": config.http_proxy} if config.http_proxy else {}
        )
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(proxies), urllib.request.HTTPSHandler(context=context)
        )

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
        try:
            with self.opener.open(request, timeout=30) as response:  # nosec B310 - https (check_server)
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
    try:
        sock = socket.socket(family, socket.SOCK_DGRAM)
    except OSError as exc:
        raise SystemExit(
            f"cannot listen on [{config.host}]:{config.port}: this host has no IPv6 ({exc}) — "
            "listen on 0.0.0.0 instead"
        ) from exc
    if family == socket.AF_INET6 and config.host == "::":
        # Dual stack on every OS (Windows defaults to IPv6 only): IPv4 devices are heard too,
        # and `plain_source` gives them back their IPv4 address.
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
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
