"""The proxy as a running process: its socket, its user and its two threads (ADR #512, #562).

It binds the trap port first, with the cause of a refusal named, then gives up what that needed,
and only then reads a packet or the token.
"""

from __future__ import annotations

import errno
import logging
import os
import signal
import socket
import sys
import threading

from netcorenoc.proxy.config import ProxyConfig
from netcorenoc.proxy.forwarder import Forwarder

__all__ = ["bind", "drop_privileges", "run"]

log = logging.getLogger("netcorenoc.proxy")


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
                "CAP_NET_BIND_SERVICE capability (the installer grants it) or a port above 1024"
            ) from exc
        if exc.errno == errno.EADDRINUSE:
            raise SystemExit(
                f"cannot listen on {where}: another program holds it — often snmptrapd. Stop it "
                "(systemctl disable --now snmptrapd) or choose another listen port"
            ) from exc
        raise SystemExit(f"cannot listen on {where}: {exc}") from exc
    return sock


def drop_privileges(user: str) -> None:
    """Become the numeric `user` for good: root was needed to bind the trap port alone.

    A container gives a capability to root only, so its proxy starts as root holding just
    NET_BIND_SERVICE, SETUID and SETGID, and this gives the three up (ADR #562)."""
    if sys.platform == "win32" or not user or os.geteuid() != 0:
        return
    os.setgroups([])
    os.setgid(int(user))
    os.setuid(int(user))


def run(config: ProxyConfig) -> int:
    """Receive and forward until interrupted."""
    sock = bind(config)
    drop_privileges(config.run_as)
    forwarder = Forwarder(config)
    log.info(
        "NetCoreNOC proxy %s listening on UDP %s:%d, forwarding to %s (buffer %s, %d trap(s) "
        "waiting)",
        config.version or "dev",
        config.host,
        config.port,
        forwarder.server,
        config.spool_dir,
        forwarder.backlog,
    )
    # systemd and Docker stop a service with SIGTERM: finish the batch in hand, then stop.
    signal.signal(signal.SIGTERM, lambda *_: forwarder.stop.set())
    sender = threading.Thread(target=forwarder.forward, name="proxy-forward", daemon=True)
    sender.start()
    threading.Thread(
        target=forwarder.orders.run, args=(forwarder.stop,), name="proxy-watch", daemon=True
    ).start()
    try:
        forwarder.receive(sock)
    except KeyboardInterrupt:
        pass
    finally:
        forwarder.stop.set()
        sender.join(timeout=5)
        sock.close()
        forwarder.close()
        log.info(
            "stopped: %d received, %d forwarded, %d waiting on disk",
            forwarder.received,
            forwarder.forwarded,
            forwarder.backlog,
        )
    return 0
