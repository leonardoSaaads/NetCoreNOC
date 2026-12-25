"""The proxy's link to the server (ADR #512).

Split from `forwarder.py`: what talks to the network — one HTTPS POST of one batch with the
broker's token, the probe `netcorenoc-proxy test` sends, and the server's answers in words.
"""

from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from typing import Any

from netcorenoc.proxy.config import ProxyConfig, check_server

__all__ = ["Link", "explain", "probe_body"]

#: A server that says nothing for this long is asked again. Not a limit on the whole batch: on
#: k3s a pod that died with the batch in hand kept it waiting 30 s (ADR #563). Sending it twice is
#: harmless: it is recognised by its numbers.
SILENCE_S = 10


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
        """One batch. The token is read now, so a new one is used from the next batch on
        (ADR #562); `TokenError` when there is none to send."""
        request = urllib.request.Request(
            f"{self.server}/api/brokers/ingest",
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.config.credential()}",
                "Content-Type": "application/json",
                "User-Agent": f"netcorenoc-proxy/{self.config.version or 'dev'}",
            },
        )
        try:
            with self.opener.open(request, timeout=SILENCE_S) as response:  # nosec B310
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
