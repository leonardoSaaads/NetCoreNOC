"""What the server asks of this proxy, besides forwarding traps (ADRs #605, #606).

The proxy is where the devices are, so some questions are only answered from here: which of them
still answer (`echo.py`). The server says what to ask in its answers, never by calling: the proxy
opens every connection. One document — which addresses to ask and how often, and which syslog lines
to let in — with a revision, kept on disk so a proxy that restarts while the link is down goes on
with the last one it was given.

**Old and new meet safely.** A server that knows nothing of this never names a revision, and is
then never sent a field it would refuse; a proxy that knows nothing of it ignores the answer.
"""

from __future__ import annotations

import contextlib
import json
import logging
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from netcorenoc.ingest.wire import echo, sysgate

__all__ = ["ORDERS_FILE", "Orders"]

log = logging.getLogger("netcorenoc.proxy")

ORDERS_FILE = "orders.json"


class Orders:
    """The document, the thread that carries it out, and the results waiting to be told."""

    def __init__(
        self,
        directory: Path,
        sweep: Callable[[Mapping[str, str]], echo.Sweep] = echo.sweep,
    ) -> None:
        self.path = directory / ORDERS_FILE
        self.sweep = sweep
        self.named: str | None = None  # the revision the server last named; None: it knows of none
        self.held: dict[str, Any] = {}
        self.results: dict[str, Any] | None = None
        self.patience = echo.Patience()
        self.syslog = sysgate.Gate()  # ADR #606: which syslog lines the server takes from here
        with contextlib.suppress(OSError, ValueError):  # none was given yet
            self.held = dict(json.loads(self.path.read_text(encoding="utf-8")))
            self._apply()

    def _apply(self) -> None:
        self.syslog.set({"default": self.held.get("syslog")})

    @property
    def revision(self) -> str:
        return str(self.held.get("revision", ""))

    def due(self) -> bool:
        """Whether the server is worth calling now: it has something new, or this proxy does."""
        return self.named is not None and (self.named != self.revision or self.results is not None)

    def body(self) -> dict[str, Any]:
        """What the next empty batch adds; nothing for a server that never spoke of orders."""
        if self.named is None:
            return {}
        out: dict[str, Any] = {"orders": self.revision}
        counts = self.syslog.counts.get(self.syslog.policy("")[0])
        if counts is not None:
            out["syslog"] = counts
        if self.results is not None:
            out["heard"] = self.results
        return out

    def take(self, answer: Mapping[str, object], told: Mapping[str, Any]) -> None:
        """Read the server's answer to a body that carried ``told``."""
        if told.get("heard") is self.results:
            self.results = None
        orders = answer.get("orders")
        if isinstance(orders, str):
            self.named = orders
        elif isinstance(orders, dict) and isinstance(orders.get("revision"), str):
            self.named = str(orders["revision"])
            self.held = dict(orders)
            self._apply()
            try:
                self.path.write_text(json.dumps(self.held), encoding="utf-8")
            except OSError as exc:  # it is asked for again after a restart
                log.warning("cannot keep %s: %s", self.path, exc)
            log.info("the server asks for %d address(es) to be watched", len(self._hosts()))
        else:
            self.named = None

    def forget(self) -> None:
        """The server refused these fields: it is an older one."""
        self.named = self.results = None

    def _hosts(self) -> dict[str, str]:
        hosts = dict(self.held.get("watch") or {}).get("hosts")
        return hosts if isinstance(hosts, dict) else {}

    def turn(self, now: float) -> None:
        """Ask every address once, and leave what they answered to be told."""
        wanted = {ip: via for ip, via in self._hosts().items() if via or self.patience.due(ip, now)}
        if not wanted:
            return
        heard = self.sweep(wanted)
        silent = [ip for ip in wanted if ip not in heard.answers and ip not in heard.unasked]
        self.results = {
            "at": now,
            "answers": {ip: [round(ms, 1), via] for ip, (ms, via) in heard.answers.items()},
            "silent": silent,
        }

    def run(self, stop: threading.Event) -> None:
        """Ask at the rate the server gave, until stopped."""
        while not stop.is_set():
            started = time.monotonic()
            try:
                self.turn(time.time())
            except Exception:  # a failure here must never stop a trap
                log.exception("could not ask the devices; trying again at the next turn")
            every = float(dict(self.held.get("watch") or {}).get("every_s") or 60)
            wait = max(5.0, every - (time.monotonic() - started)) if self._hosts() else 5.0
            stop.wait(wait)
