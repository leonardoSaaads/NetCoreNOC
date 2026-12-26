"""Following the primary across a PostgreSQL failover (ADR #540).

A database URL may name several hosts — libpq's syntax, which asyncpg reads too:
``postgresql://netcorenoc_app@pg-1:5432,pg-2:5432/netcorenoc?target_session_attrs=read-write``.
A cluster manager (CloudNativePG, Patroni, a managed service) promotes a standby; the appliance must
then find it. Three things asyncpg leaves to its caller, each one measured in the lab:

1. **A time limit per host.** asyncpg applies ``timeout`` to the whole attempt, not to each host
   (MagicStack/asyncpg discussion #1071): a first host that does not answer at all — powered off,
   partitioned — spends all of it, and the second host is never tried. So the hosts are tried here,
   one at a time, each for ``connect_timeout_s``, as libpq's ``connect_timeout`` does.
2. **The writable one, by default.** With more than one host and no ``target_session_attrs``, a
   connection could land on a standby; this store writes, so ``read-write`` is the default. A host
   that answers as a standby is passed over, as one that does not answer is.
3. **A dead peer noticed in seconds.** asyncpg sets no TCP keepalive. A primary that vanished
   without a FIN or a RST leaves a socket the kernel keeps retransmitting on for about fifteen
   minutes (``tcp_retries2``), and the writer waits as long. Keepalive probes after ten seconds of
   silence and ``TCP_USER_TIMEOUT`` bound it to ``tcp_user_timeout_s`` (30 s by default) — idle or
   mid-statement.

4. **A primary that froze.** Its processes stopped, its kernel still acknowledging every packet:
   no time limit fires and no keepalive goes unanswered, and the writer's statement waits for as
   long as the server sleeps. Measured in the lab: the standby promoted in 9 s, and the appliance
   waited on the frozen server 66 s more, until it woke. :meth:`Follower.guard` cuts that
   connection once another host of the URL answers as the primary — and only then: a statement
   that is merely long, on the real primary, is never interrupted.

The host that answered last is tried first next time, so a reconnect to a healthy primary costs one
handshake. A refused password is the same answer from every host: it is raised at once, as libpq
does, rather than tried again on the next one.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg

__all__ = ["Follower", "NoServerError", "Target", "connect", "harden", "hosts", "targets"]

log = logging.getLogger("netcorenoc")

#: What makes a host worth passing over for the next one: it did not answer, answered too slowly,
#: was starting or stopping, had no connection slot left, or is not the kind asked for (a standby).
_NEXT_HOST: tuple[type[BaseException], ...] = (
    OSError,
    TimeoutError,
    asyncpg.PostgresConnectionError,
    asyncpg.exceptions.CannotConnectNowError,
    asyncpg.exceptions.TooManyConnectionsError,
    asyncpg.exceptions.TargetServerAttributeNotMatched,
)


#: How often :meth:`Follower.guard` looks at the writer: a statement in flight at two looks in a
#: row has waited at least this long, and the other hosts are asked whether one is the primary.
GUARD_EVERY_S = 5.0


class NoServerError(ConnectionError):
    """No host of the URL answered as the kind of server asked for. A ``ConnectionError``, so the
    store treats it as every other storage error a retry can outlive."""


@dataclass(frozen=True)
class Target:
    """One host of the URL: how it is named on screen (no credentials) and its own URL."""

    label: str
    dsn: str


def _split_hosts(hostlist: str) -> list[str]:
    """``h1:5432,[::1]:5433,h3`` -> its parts; a comma inside an IPv6 literal is not a separator."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for char in hostlist:
        depth += char == "["
        depth -= char == "]"
        if char == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return [part for part in parts if part]


def _label(host: str, port: str) -> str:
    if host.startswith("/"):
        return host  # a Unix socket directory
    shown = f"[{host}]" if ":" in host and not host.startswith("[") else host
    return f"{shown}:{port or 5432}"


def targets(dsn: str) -> list[Target]:
    """The hosts of ``dsn``, each with a URL naming it alone, in the order written.

    One host gives ``dsn`` back untouched. More than one gets ``target_session_attrs=read-write``
    when the URL sets none (nor ``PGTARGETSESSIONATTRS``, which asyncpg also reads)."""
    parts = urlsplit(dsn)
    query = parse_qsl(parts.query, keep_blank_values=True)
    userinfo, _, hostlist = parts.netloc.rpartition("@")
    if hostlist:
        hosts = [_host_port(entry) for entry in _split_hosts(hostlist)]
    else:  # ``postgresql:///db?host=a,b&port=5432,5433`` — the query form
        names = _split_hosts(next((v for k, v in query if k == "host"), ""))
        ports = (next((v for k, v in query if k == "port"), "") or "").split(",")
        ports = ports if len(ports) == len(names) else [ports[0]] * len(names)
        hosts = list(zip(names, ports, strict=True))
    if len(hosts) <= 1:
        host, port = hosts[0] if hosts else ("localhost", "")
        return [Target(_label(host, port), dsn)]
    if not any(k == "target_session_attrs" for k, _ in query) and not os.environ.get(
        "PGTARGETSESSIONATTRS"
    ):
        query.append(("target_session_attrs", "read-write"))
    out = []
    for host, port in hosts:
        if hostlist:
            netloc = f"{userinfo}@" if userinfo else ""
            netloc += _label(host, port) if not host.startswith("/") else host
            single = urlunsplit(
                (parts.scheme, netloc, parts.path, urlencode(query), parts.fragment)
            )
        else:
            rest = [(k, v) for k, v in query if k not in ("host", "port")]
            rest += [("host", host), *([("port", port)] if port else [])]
            single = urlunsplit(
                (parts.scheme, parts.netloc, parts.path, urlencode(rest), parts.fragment)
            )
        out.append(Target(_label(host, port), single))
    return out


def _host_port(entry: str) -> tuple[str, str]:
    """``h:5432`` -> (h, 5432); ``[::1]:5433`` -> (::1, 5433); ``h`` -> (h, '')."""
    if entry.startswith("["):
        host, _, rest = entry[1:].partition("]")
        return host, rest.lstrip(":")
    host, _, port = entry.partition(":")
    return host, port


def hosts(dsn: str) -> frozenset[str]:
    """The names in ``dsn``, whose addresses the loop keeps when the DNS stops answering (#577)."""
    return frozenset(_host_port(target.label)[0] for target in targets(dsn))


def harden(raw: asyncpg.Connection, user_timeout_s: float) -> None:
    """TCP keepalive and ``TCP_USER_TIMEOUT`` on the connection's socket (Linux; a no-op where the
    options or the socket are not there — a Unix socket has no peer to lose).

    asyncpg offers no option for either, so the socket is reached through the connection's
    transport, as asyncpg itself reaches it to set ``TCP_NODELAY``."""
    transport = getattr(raw, "_transport", None)
    sock = transport.get_extra_info("socket") if transport is not None else None
    if sock is None or sock.family not in (socket.AF_INET, socket.AF_INET6):
        return
    idle = max(1, int(user_timeout_s / 3))
    options = [
        (socket.SOL_SOCKET, getattr(socket, "SO_KEEPALIVE", None), 1),
        (socket.IPPROTO_TCP, getattr(socket, "TCP_KEEPIDLE", None), idle),
        (socket.IPPROTO_TCP, getattr(socket, "TCP_KEEPINTVL", None), max(1, idle // 2)),
        (socket.IPPROTO_TCP, getattr(socket, "TCP_KEEPCNT", None), 3),
        (socket.IPPROTO_TCP, getattr(socket, "TCP_USER_TIMEOUT", None), int(user_timeout_s * 1000)),
    ]
    for level, option, value in options:
        if option is not None:
            with contextlib.suppress(OSError):
                sock.setsockopt(level, option, value)


async def _open(target: Target, options: dict[str, Any], limits: tuple[float, float]) -> Any:
    """One host's connection, hardened. **A pooler says it has no server to give with PostgreSQL's
    code for a defect** (XX000: ``EMAXCONNSESSION``, ``EAUTHQUERY`` while the database restarts),
    and only here, before any statement: so here it is what it means, a server that did not answer,
    and is retried (ADR #575)."""
    connect_timeout_s, user_timeout_s = limits
    try:
        raw = await asyncpg.connect(target.dsn, timeout=connect_timeout_s, **options)
    except asyncpg.exceptions.InternalServerError as exc:
        raise NoServerError(f"{target.label} has no connection to give: {exc}") from exc
    harden(raw, user_timeout_s)
    return raw


async def connect(
    hosts: Sequence[Target],
    *,
    connect_timeout_s: float,
    tcp_user_timeout_s: float,
    preferred: str | None = None,
    **options: Any,
) -> tuple[asyncpg.Connection, Target]:
    """A connection to the first host that answers as asked, and which host it is.

    ``preferred`` (a label) is tried first. One host raises what asyncpg raised, as before; with
    several, :class:`NoServerError` names each host and why it was passed over."""
    ordered = sorted(hosts, key=lambda t: t.label != preferred)
    limits = (connect_timeout_s, tcp_user_timeout_s)
    if len(ordered) == 1:
        return await _open(ordered[0], options, limits), ordered[0]
    passed: list[str] = []
    for target in ordered:
        try:
            return await _open(target, options, limits), target
        except _NEXT_HOST as exc:
            reason = (
                "a standby"
                if isinstance(exc, asyncpg.exceptions.TargetServerAttributeNotMatched)
                else (type(exc).__name__ if not str(exc) else f"{type(exc).__name__}: {exc}")
            )
            passed.append(f"{target.label} ({reason})")
            log.debug("database host %s passed over: %s", target.label, reason)
    raise NoServerError("no database host answered as asked: " + "; ".join(passed))


class Follower:
    """The URL's hosts, and which of them the writer is on (ADR #540).

    A reconnect that lands on another host than before is a **switch** — a failover or a planned
    switchover — counted and timed for Settings → Availability and ``/api/metrics``."""

    def __init__(self, dsn: str, *, connect_timeout_s: float, tcp_user_timeout_s: float) -> None:
        self.targets = targets(dsn)
        self.connect_timeout_s = connect_timeout_s
        self.tcp_user_timeout_s = tcp_user_timeout_s
        self.server: str | None = None
        self.previous: str | None = None
        self.switches = 0
        self.reconnects = 0
        self.switched_at: float | None = None
        self.fenced = 0  # writer connections cut on a server that was no longer the primary
        self._hint: str | None = None  # the host the guard found writable: tried first, once

    async def writer(self, dsn: str | None, **options: Any) -> asyncpg.Connection:
        """The writer's connection, the host it is on first; or ``dsn``'s (the schema owner's)."""
        raw, target = await connect(
            targets(dsn) if dsn else self.targets,
            connect_timeout_s=self.connect_timeout_s,
            tcp_user_timeout_s=self.tcp_user_timeout_s,
            preferred=None if dsn else (self._hint or self.server),
            **options,
        )
        if not dsn:
            self._hint = None
            if self.server is not None and target.label != self.server:
                self.previous, self.switched_at = self.server, time.time()
                self.switches += 1
                log.warning("database primary is now %s (was %s)", target.label, self.previous)
            self.server = target.label
        return raw

    async def pooled(self, *_args: Any, **options: Any) -> asyncpg.Connection:
        """A reader's connection (asyncpg's pool ``connect`` hook), host by host as the writer's."""
        options.pop("loop", None)
        raw, _target = await connect(
            self.targets,
            connect_timeout_s=self.connect_timeout_s,
            tcp_user_timeout_s=self.tcp_user_timeout_s,
            preferred=self.server,
            **options,
        )
        return raw

    async def guard(
        self,
        in_flight: Callable[[], tuple[asyncpg.Connection | None, int]],
        every_s: float = GUARD_EVERY_S,
    ) -> None:
        """Cut the writer's connection when its statement waits on a server that is no longer the
        primary (the module docstring's fourth point). ``in_flight`` gives the writer's connection
        and the number of the statement on its wire, 0 when none is.

        The same statement in flight at two looks ``every_s`` apart has waited that long. Only then
        are the URL's other hosts asked, as the writer would ask them (read-write); if one answers,
        the writer's server is not the primary, and its connection is cut: the statement fails as
        on a lost connection, the store reconnects — to that host first — and the spool replays
        whatever the frozen server held and the new primary lacks. A URL of one host has nothing
        to ask."""
        if len(self.targets) < 2:
            return
        seen: tuple[int, int] | None = None
        while True:
            await asyncio.sleep(every_s)
            raw, statement = in_flight()
            if raw is None or raw.is_closed() or not statement:
                seen = None  # idle
                continue
            if seen != (id(raw), statement):
                seen = (id(raw), statement)  # a statement newer than the last look
                continue
            seen = None
            others = [t for t in self.targets if t.label != self.server]
            try:
                probe, target = await connect(
                    others,
                    connect_timeout_s=self.connect_timeout_s,
                    tcp_user_timeout_s=self.tcp_user_timeout_s,
                )
            except _NEXT_HOST:  # NoServerError too: a ConnectionError
                continue  # no other primary: the statement is only slow, and is left alone
            with contextlib.suppress(Exception):
                await probe.close(timeout=2)
            self.fenced += 1
            self._hint = target.label
            log.warning(
                "database host %s answers as the primary while the writer has waited over %.0f s "
                "on %s: cutting that connection to follow it",
                target.label,
                every_s,
                self.server,
            )
            raw.terminate()

    def status(self) -> dict[str, Any]:
        """What Settings → Availability shows of it: no credentials, only host names."""
        return {
            "hosts": [t.label for t in self.targets],
            "server": self.server,
            "previous": self.previous,
            "switches": self.switches,
            "switched_at": self.switched_at,
            "reconnects": self.reconnects,
            "fenced": self.fenced,
            "connect_timeout_s": self.connect_timeout_s,
            "tcp_user_timeout_s": self.tcp_user_timeout_s,
        }
