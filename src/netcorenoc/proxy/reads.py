"""Reading devices for the broker, where only this proxy reaches them (ADR #612).

The server says which objects to read of which device, and with what, in its answers: the proxy
opens every connection. It reads (`reading.py`, the appliance's own code), and tells what came with
its next call.

**What it signs in with is never on this host's disk.** An access arrives with the jobs that need
it, over the encrypted connection this proxy opened, is held in memory while they run, and is
dropped with them: a proxy that restarts, or a disk somebody takes away, holds none. It is also
never logged, and never part of ``netcorenoc-proxy status``.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
import zlib
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from netcorenoc.ingest.wire import libcrypto, reading, snmpread
from netcorenoc.ingest.wire.reading import Login

__all__ = ["Reads"]

log = logging.getLogger("netcorenoc.proxy")

#: The most told in one call, before it is packed: it then fits the server's 1 MiB several times.
TOLD_CHARS = 4_000_000
#: Between two calls that tell results: they come one device at a time, and go together.
GATHER_S = 1.0


def _read(ip: str, port: int, access: snmpread.Access, **what: Any) -> snmpread.Values:
    return snmpread.read(ip, port, access, libcrypto.cipher, **what)


class Reads:
    """The jobs under way and the results waiting to be told."""

    def __init__(self, read: reading.Read = _read) -> None:
        self.read = read
        self.pace: float | None = None  # as the server says; None: it asks for no readings
        self.called_at = 0.0
        self.known: dict[str, str] = {}  # address → the access it last answered to, by name
        self.under_way: set[str] = set()
        self.results: dict[str, str] = {}  # job → what came, as JSON
        self.telling: list[str] = []  # those the call under way carries
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(reading.CONCURRENCY, thread_name_prefix="proxy-read")

    def due(self) -> bool:
        """Whether to call the server for this alone."""
        if self.pace is None:
            return False
        waited = time.monotonic() - self.called_at
        return waited >= (min(GATHER_S, self.pace) if self.results else self.pace)

    def body(self) -> str:
        """What the next call carries: what was read since the last one, packed; often nothing."""
        self.called_at = time.monotonic()
        with self.lock:
            told: list[str] = []
            size = 0
            for job_id, text in self.results.items():
                if told and size + len(text) > TOLD_CHARS:
                    break
                told.append(job_id)
                size += len(text)
            parts = ",".join(f"{json.dumps(j)}:{self.results[j]}" for j in told)
        self.telling = told
        return base64.b64encode(zlib.compress(f"{{{parts}}}".encode())).decode() if told else ""

    def take(self, answer: Mapping[str, object]) -> None:
        """The server has what the call carried, and may have asked for more."""
        with self.lock:
            for job_id in self.telling:
                self.results.pop(job_id, None)
        self.telling = []
        asked = answer.get("reads")
        if not isinstance(asked, dict):
            self.pace = None
            return
        self.pace = max(1.0, float(asked.get("pace") or 10))
        logins = {
            str(ref): Login(
                int(given["port"]),
                snmpread.Access.of(str(given["version"]), dict(given["fields"])),
            )
            for ref, given in dict(asked.get("access") or {}).items()
        }
        for job in asked.get("jobs") or ():
            job_id = str(job["id"])
            with self.lock:
                if job_id in self.under_way or job_id in self.results:
                    continue  # asked again while it runs: once is enough
                self.under_way.add(job_id)
            self.pool.submit(self._one, job_id, job, logins)

    def _one(self, job_id: str, job: Mapping[str, Any], logins: Mapping[str, Login]) -> None:
        try:
            text = json.dumps(reading.packed(reading.carry_out(job, logins, self.read, self.known)))
        except Exception as exc:  # a failure here must never stop a trap, nor hide what it was
            log.warning("could not read %s: %s", job.get("ip"), type(exc).__name__)
            text = json.dumps({"error": "the proxy could not read it"})
        with self.lock:
            self.under_way.discard(job_id)
            self.results[job_id] = text

    def forget(self) -> None:
        """The server knows nothing of readings."""
        self.pace = None

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)
