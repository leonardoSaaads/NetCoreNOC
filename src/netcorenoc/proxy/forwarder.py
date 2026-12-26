"""The remote proxy: a customer's traps, spooled where they arrive, forwarded over HTTPS (ADR #494).

A broker in **proxy** mode is a network this appliance cannot hear directly — behind a customer's
firewall, across a WAN. The proxy runs there, like a Zabbix proxy:

* it **receives** the traps on the local UDP port and writes each, raw, to its own spool before
  anything else (the same spool, the same record, the same fsync as the appliance — ADR #450), so a
  WAN link that drops loses nothing: the traps wait on the proxy's disk — its **buffer**, bounded
  by ``spool_max_mb``;
* it **forwards** them in numbered batches to `POST /api/brokers/ingest`, authenticated by the
  broker's token, and moves its cursor only once the server answered that the batch is durable
  there. The numbers are the spool's own; a batch sent again because the answer was lost is
  recognised by the server and not spooled twice. A reinstalled proxy starts a new **stream**.

ADR #512 adds what an administrator needs to see it working, as Zabbix's proxy shows its queue:

* every minute without traps it says it is alive, with its **backlog** (traps waiting on its disk),
  how many it **dropped** (a full buffer) and its host name — the broker's page shows them;
* it writes its counters to a **status file** every few seconds, which ``netcorenoc-proxy status``
  and ``netcorenoc-proxy test`` read;
* a **probe** — an empty batch carrying an identifier — proves the whole path to the server (DNS,
  firewall, TLS, token) without a trap, and the broker's page shows the identifier it received; a
  datagram starting with :data:`PROBE_MAGIC` on the trap port proves the listener and is never
  forwarded as a trap.

It does not parse the traps: the appliance's decoder does that, with its SNMP policy and its
catalogue, so the proxy carries no configuration that could disagree with the appliance. It never
sends its token anywhere but the server named, and only over HTTPS (or to a loopback address).

The Python standard library alone: the modules of this folder and the two `ingest` modules it uses
travel as one file to the customer's host (`package.py`).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from netcorenoc.ingest.pipeline import rawrecord, spool
from netcorenoc.proxy.config import (
    ProxyConfig,
    allowed,
    check_server,
    parse_allowlist,
    plain_source,
)
from netcorenoc.proxy.credential import stamp
from netcorenoc.proxy.link import Link, explain, probe_body

__all__ = [
    "BACKOFF_S",
    "PROBE_MAGIC",
    "Forwarder",
    "Link",
    "ProxyConfig",
    "check_server",
    "probe_body",
]

log = logging.getLogger("netcorenoc.proxy")

#: How long to wait before sending again after a failure, step by step, then the last for ever.
BACKOFF_S = (1.0, 2.0, 5.0, 10.0)  # the last one repeats: a server back is found within it
SAID_EVERY = 30  # after those, one failure in so many is logged: every 5 minutes, not every 10 s
#: Between two batches when the first was not full: ten a second carry any rate, and one batch per
#: trap would pass the server's limit on calls — at 200 traps a second it did (ADR #563).
PACE_S = 0.1
#: With nothing to send for this long, the proxy says it is alive (an empty batch), so the server
#: can tell a quiet network from a proxy that is down — Zabbix's proxy heartbeat, for that reason.
HEARTBEAT_S = 60.0
#: How often the status file is rewritten.
STATUS_S = 5.0
#: The most records in one batch, and the most base64 characters: well inside the server's 1 MiB.
BATCH_RECORDS = 500
BATCH_CHARS = 600_000
STREAM_FILE = "stream"
CURSOR_FILE = "cursor"
#: A datagram that starts with this is the proxy's own test of its listener, never a trap.
PROBE_MAGIC = b"NETCORENOC-PROXY-PROBE "

#: ``post(body) -> (status, answer)``: one batch to the server. Injected by a test.
Post = Callable[[bytes], tuple[int, dict[str, object]]]


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return None


def _write(path: Path, text: str) -> None:
    """Replace a small file durably: a temporary, fsynced, then renamed over it."""
    temp = path.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    try:
        os.write(fd, text.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temp, path)


class Forwarder:
    """The proxy's two halves over one spool: `receive` (one thread) and `forward` (another)."""

    def __init__(self, config: ProxyConfig, post: Post | None = None) -> None:
        self.config = config
        self.server = check_server(config.server)
        config.spool_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        stream_path = config.spool_dir / STREAM_FILE
        self.stream = _read(stream_path) or ""
        if not self.stream:
            self.stream = secrets.token_hex(16)
            _write(stream_path, self.stream)
        self.cursor = int(_read(config.spool_dir / CURSOR_FILE) or 0)
        self.writer = spool.SpoolWriter(config.spool_dir, config.max_bytes)
        self.reader = spool.SpoolReader(config.spool_dir, self.cursor)
        self.networks = parse_allowlist(config.allowlist)
        self.post = post or Link(config).post
        self.host = socket.gethostname()[:64]
        self.pending: list[tuple[int, bytes]] = []
        #: The most records the next batch carries: BATCH_RECORDS, or less while a refused batch
        #: goes again in halves (ADR #557).
        self.limit = BATCH_RECORDS
        self.started = time.time()
        self.received = 0
        self.denied = 0  # a source outside `allowed_sources`
        self.dropped = 0  # the spool was full: the oldest unsent traps are kept, the newest lost
        self.forwarded = 0
        self.failures = 0
        self.probes = 0  # the listener's own test datagrams
        #: The latest distinct senders, newest last: what `status` shows, and how `test` sees a NAT
        #: in front of a container that rewrites every device to one address.
        self.sources: dict[str, float] = {}
        self.last_ok_at: float | None = None
        self.last_error: str | None = None
        self.last_error_at: float | None = None
        self.stop = threading.Event()

    # -- receiving ------------------------------------------------------------------------------

    def admit(self, datagrams: list[tuple[bytes, str, int]]) -> None:
        """Spool what arrived, raw, durable on return. Thread-confined: the receiving thread."""
        now = time.time()
        payloads = []
        for data, sender, port in datagrams:
            source = plain_source(sender)
            if data.startswith(PROBE_MAGIC):
                self.probes += 1
                log.info("listener test received from %s", source)
            elif not allowed(self.networks, source):
                self.denied += 1
                log.debug("refused a trap from %s: not in allowed_sources", source)
            else:
                payloads.append(rawrecord.raw(source, port, now, data))
                self.sources.pop(source, None)
                self.sources[source] = now
                if len(self.sources) > 16:
                    del self.sources[next(iter(self.sources))]
        if not payloads:
            return
        try:
            self.writer.append(payloads)
            self.received += len(payloads)
        except spool.SpoolFullError:
            if not self.dropped:
                log.error(
                    "the buffer is full (spool_max_mb): new traps are dropped until it drains"
                )
            self.dropped += len(payloads)

    def receive(self, sock: socket.socket) -> None:
        """Read the socket until stopped, spooling each burst in one group commit."""
        sock.settimeout(0.5)
        last_measure = time.monotonic()
        while not self.stop.is_set():
            try:
                data, (source, port, *_rest) = sock.recvfrom(65535)
            except TimeoutError:
                continue
            except ConnectionResetError:  # Windows: an ICMP unreachable for a reply we never sent
                continue
            burst = [(data, source, port)]
            sock.setblocking(False)
            try:
                while len(burst) < 256:
                    data, (source, port, *_rest) = sock.recvfrom(65535)
                    burst.append((data, source, port))
            except (BlockingIOError, ConnectionResetError):
                pass
            finally:
                sock.settimeout(0.5)
            self.admit(burst)
            if time.monotonic() - last_measure > 5.0:
                self.writer.refresh_usage()  # the forwarding thread deletes what was sent
                last_measure = time.monotonic()

    # -- forwarding -----------------------------------------------------------------------------

    @property
    def backlog(self) -> int:
        """Traps on this proxy's disk the server has not confirmed yet."""
        return max(0, self.writer.head - self.cursor)

    def _batch(self) -> list[tuple[int, bytes]]:
        """The next records to send: at most `limit` of them, and BATCH_CHARS of base64. The reader
        returns *about* what it is asked for (a whole chunk of the spool), so both bounds are kept
        here: a backlog after an outage once left as one batch of 2 700 records, more than the
        server takes in one (ADR #557)."""
        if len(self.pending) < BATCH_RECORDS:
            self.pending.extend(self.reader.read(BATCH_RECORDS - len(self.pending)))
        batch: list[tuple[int, bytes]] = []
        chars = 0
        for seq, payload in self.pending:
            size = (len(payload) + 2) // 3 * 4
            if batch and (len(batch) >= self.limit or chars + size > BATCH_CHARS):
                break
            batch.append((seq, payload))
            chars += size
        return batch

    def _body(self, batch: list[tuple[int, bytes]], **extra: Any) -> bytes:
        first, last = (batch[0][0], batch[-1][0]) if batch else (self.cursor + 1, self.cursor)
        return json.dumps(
            {
                "stream": self.stream,
                "first": first,
                "last": last,
                "version": self.config.version[:40],
                "records": [base64.b64encode(p).decode("ascii") for _seq, p in batch],
                **extra,
            }
        ).encode()

    def _report(self) -> dict[str, Any]:
        """What a heartbeat and a probe tell the server about this proxy (ADR #512)."""
        return {"backlog": self.backlog, "dropped": self.dropped, "host": self.host}

    def send_once(self) -> int:
        """Send the next batch; the number of records the server confirmed (0: nothing to send).

        Raises `ConnectionError` when the server did not take it — the same batch goes next time.
        """
        batch = self._batch()
        if not batch:
            return 0
        status, answer = self.post(self._body(batch))
        while status == 422 and len(batch) > 1:
            # Refused as a whole: the batch may be what the server cannot take, not its records.
            # Its halves go again at once; only a record refused on its own is set aside.
            log.warning(
                "the server refused a batch of %d record(s): sending it in parts", len(batch)
            )
            self.limit = max(1, len(batch) // 2)
            batch = self._batch()
            status, answer = self.post(self._body(batch))
        if status == 422:
            # The server cannot read these records and never will: keep them for an administrator
            # and move on, rather than send them for ever.
            for seq, payload in batch:
                spool.dead_letter(self.config.spool_dir, seq, payload, f"refused: {answer}")
            log.error(
                "the server refused %d record(s) it cannot read: kept in %s",
                len(batch),
                self.config.spool_dir / spool.DEAD_LETTER,
            )
        elif status != 200 or answer.get("accepted") != batch[-1][0]:
            raise ConnectionError(explain(status, answer))
        del self.pending[: len(batch)]
        self.limit = BATCH_RECORDS
        self.cursor = batch[-1][0]
        _write(self.config.spool_dir / CURSOR_FILE, str(self.cursor))
        for path in spool.prunable(self.config.spool_dir, self.cursor):
            path.unlink(missing_ok=True)
        self.forwarded += len(batch)
        log.debug("forwarded %d trap(s), up to %d", len(batch), self.cursor)
        return len(batch)

    def heartbeat(self) -> None:
        """An empty batch after the last one sent: alive, with its backlog and its drops."""
        status, answer = self.post(self._body([], **self._report()))
        if status != 200:
            raise ConnectionError(explain(status, answer))

    def probe(self, probe_id: str) -> tuple[int, dict[str, object]]:
        """An empty batch carrying ``probe_id``: the whole path to the server, without a trap. The
        broker's page shows the identifier it received (ADR #512)."""
        return self.post(probe_body(self.stream, self.config.version, probe_id, self._report()))

    def forward(self) -> None:
        """Send until stopped; after a failure, wait longer each time, up to ten seconds."""
        step, told = 0, set[str]()  # the failures, and the reasons said, since it last answered
        # The first thing it says is that it is alive: the broker's page shows it at once.
        quiet_since = time.monotonic() - HEARTBEAT_S
        greeted = False
        status_at = 0.0
        while not self.stop.is_set():
            if time.monotonic() - status_at >= STATUS_S:
                self.write_status()
                status_at = time.monotonic()
            try:
                sent = self.send_once()
                if sent:
                    quiet_since, self.last_ok_at = time.monotonic(), time.time()
                elif time.monotonic() - quiet_since >= HEARTBEAT_S:
                    self.heartbeat()
                    quiet_since, self.last_ok_at = time.monotonic(), time.time()
            except (ConnectionError, OSError) as exc:
                self.failures += 1
                self.last_error, self.last_error_at = str(exc), time.time()
                wait = BACKOFF_S[min(step, len(BACKOFF_S) - 1)]
                step += 1
                said = str(exc) not in told or step <= len(BACKOFF_S) or step % SAID_EVERY == 0
                told.add(str(exc))
                log.log(
                    logging.WARNING if said else logging.DEBUG,
                    "cannot reach the server: %s; %d trap(s) wait on disk; trying again in %.0f s",
                    exc,
                    self.backlog,
                    wait,
                )
                self._pause(wait)
                continue
            if step:
                log.info("the server answers again after %d failed attempt(s)", step)
            elif not greeted:
                log.info("connected: %s accepted this proxy's token", self.server)
            greeted = True
            step, told = 0, set()
            if sent < BATCH_RECORDS:
                self.stop.wait(PACE_S if sent else 0.5)
        self.write_status()

    def _pause(self, seconds: float) -> None:
        """Wait before trying again — less when the token file changes meanwhile: a new token is
        used within a second or so, not after a minute (ADR #562)."""
        path = self.config.token_file
        before = stamp(path)
        until = time.monotonic() + seconds
        while not self.stop.is_set() and time.monotonic() < until:
            self.stop.wait(min(1.0, max(0.05, until - time.monotonic())))
            if not self.config.token and stamp(path) != before:
                log.info("the token changed: trying again now")
                return

    # -- status ---------------------------------------------------------------------------------

    def status(self) -> dict[str, Any]:
        """The counters `netcorenoc-proxy status` prints, as of now."""
        return {
            "pid": os.getpid(),
            "version": self.config.version,
            "host": self.host,
            "server": self.server,
            "listen": (
                f"[{self.config.host}]:{self.config.port}"
                if ":" in self.config.host
                else f"{self.config.host}:{self.config.port}"
            ),
            "sources": list(self.sources.copy())[-5:],
            "stream": self.stream,
            "started_at": self.started,
            "written_at": time.time(),
            "received": self.received,
            "forwarded": self.forwarded,
            "backlog": self.backlog,
            "buffer_bytes": self.writer.used,
            "buffer_max_bytes": self.config.max_bytes,
            "dropped": self.dropped,
            "denied": self.denied,
            "probes": self.probes,
            "failures": self.failures,
            "last_ok_at": self.last_ok_at,
            "last_error": self.last_error,
            "last_error_at": self.last_error_at,
        }

    def write_status(self) -> None:
        path = self.config.status_file
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            _write(path, json.dumps(self.status(), indent=1))
        except OSError as exc:  # never stop forwarding for a status file
            log.debug("cannot write %s: %s", path, exc)

    def close(self) -> None:
        self.stop.set()
        self.writer.close()
        self.reader.close()
