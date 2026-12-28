"""The proxy's receiving half: what arrives on its port, spooled raw first (ADR #494).

One thread, one socket and the spool's one writer; `forwarder.py` sends what is written here.
"""

from __future__ import annotations

import logging
import socket
import threading
import time

from netcorenoc.ingest.pipeline import rawrecord, spool
from netcorenoc.ingest.wire import sysgate
from netcorenoc.proxy.config import Network, allowed, plain_source

__all__ = ["PROBE_MAGIC", "Receiving"]

log = logging.getLogger("netcorenoc.proxy")

#: A datagram that starts with this is the proxy's own test of its listener, never a trap.
PROBE_MAGIC = b"NETCORENOC-PROXY-PROBE "


class Receiving:
    """What `Forwarder` receives with; its attributes are assigned there."""

    writer: spool.SpoolWriter
    networks: list[Network] | None
    stop: threading.Event
    received: int
    denied: int
    dropped: int
    probes: int
    sources: dict[str, float]
    syslog: sysgate.Gate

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
            elif sysgate.is_syslog(data) and not self.syslog.takes(data, source, time.monotonic()):
                continue  # ADR #606: the server takes no syslog here, or not this line; counted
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
