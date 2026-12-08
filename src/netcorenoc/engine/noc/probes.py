"""Probes the appliance runs itself, with no credential: ping and a trace of the path (ADR #533).

A routine's `ping` and `trace` steps — and an agent asking whether a far end answers, or which hop
on the way loses packets — need no access to any device: the appliance sends the packets. Asking
for a credential to ping was the owner's complaint.

**No binary, no capability, no shell.** Both use the kernel's unprivileged ICMP socket (Linux,
``net.ipv4.ping_group_range``, which the compose file sets for the appliance): the kernel fills the
echo's identifier and checksum and hands back only this socket's replies. ``trace`` sends the same
echo with the TTL raised hop by hop; a router that drops it answers *Time Exceeded*, which the
kernel queues on the socket's error queue (``IP_RECVERR``) with the router's address — what
``tracepath`` does, unprivileged. The report is mtr's: each hop's address, loss and round-trip
times, and the hop where the path starts to lose packets or slows down the most.

Bounded: at most :data:`MAX_COUNT` echoes, :data:`MAX_HOPS` hops of at most :data:`MAX_PROBES`
probes, each answer waited for at most :data:`PROBE_WAIT_S`, the whole within the caller's time,
and at most :data:`CONCURRENCY` probes at once. A target is an address or a plain host name; the
unspecified, multicast and broadcast addresses are refused. Runs in a worker thread (blocking
``poll``), never holding ``store.lock``.
"""

from __future__ import annotations

import asyncio
import ipaddress
import select
import socket
import struct
import time
from collections.abc import Callable
from typing import Any, Protocol

from netcorenoc.engine.noc import executor, pathreport
from netcorenoc.engine.noc.pathreport import Hop

__all__ = [
    "CONCURRENCY",
    "MAX_COUNT",
    "MAX_HOPS",
    "MAX_PROBES",
    "SILENT_HOPS",
    "ProbeError",
    "address_of",
    "ping",
    "trace",
]

MAX_COUNT = 10
MAX_HOPS = 30
MAX_PROBES = 5
PROBE_WAIT_S = 1.0
CONCURRENCY = 4
#: A trace stops after this many hops in a row answer nothing: a path black-holed past the last
#: router would otherwise spend every hop's probes waiting (60 s at the defaults) for no answer.
SILENT_HOPS = 5
_PLAIN_HOST = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-")
# Linux's numbers, where this Python's `socket` lacks the name.
_IP_RECVERR = getattr(socket, "IP_RECVERR", 11)
_IPV6_RECVERR = getattr(socket, "IPV6_RECVERR", 25)
_MSG_ERRQUEUE = getattr(socket, "MSG_ERRQUEUE", 0x2000)
_EE = struct.Struct("=IBBBBII")  # struct sock_extended_err
_ORIGIN_ICMP, _ORIGIN_ICMP6 = 2, 3
_TIME_EXCEEDED: dict[int, int] = {socket.AF_INET: 11, socket.AF_INET6: 3}
_ECHO: dict[int, tuple[int, int]] = {socket.AF_INET: (8, 0), socket.AF_INET6: (128, 129)}


class ProbeError(ValueError):
    """A target this appliance will not probe, with the sentence why."""


class Wire(Protocol):
    """One ICMP echo socket: what :func:`ping` and :func:`trace` need of it (a test fakes it)."""

    def send(self, seq: int, ttl: int | None) -> None: ...

    def wait(self, seconds: float) -> tuple[str, int, str] | None:
        """``("reply", seq, address)``, ``("hop", seq, address)``, ``("unreachable", seq,
        address)``, or None when nothing came within ``seconds``."""
        ...

    def close(self) -> None: ...


class _IcmpWire:
    """The kernel's unprivileged ICMP echo socket (``SOCK_DGRAM``, ``IPPROTO_ICMP[V6]``)."""

    def __init__(self, address: str) -> None:
        self.family = socket.AF_INET6 if ":" in address else socket.AF_INET
        proto = socket.IPPROTO_ICMPV6 if self.family == socket.AF_INET6 else socket.IPPROTO_ICMP
        self.sock = socket.socket(self.family, socket.SOCK_DGRAM, proto)
        self.sock.setblocking(False)
        self.address = address
        self.level = socket.IPPROTO_IPV6 if self.family == socket.AF_INET6 else socket.IPPROTO_IP
        recverr = _IPV6_RECVERR if self.family == socket.AF_INET6 else _IP_RECVERR
        self.sock.setsockopt(self.level, recverr, 1)
        self.poller = select.poll()
        self.poller.register(self.sock.fileno(), select.POLLIN | select.POLLERR)

    def send(self, seq: int, ttl: int | None) -> None:
        if ttl is not None:
            option = socket.IPV6_UNICAST_HOPS if self.family == socket.AF_INET6 else socket.IP_TTL
            self.sock.setsockopt(self.level, option, ttl)
        kind = _ECHO[self.family][0]
        # Identifier and checksum are the kernel's to fill on this socket.
        packet = struct.pack("!BBHHH", kind, 0, 0, 0, seq) + b"netcorenoc-probe"
        self.sock.sendto(packet, (self.address, 0))

    def wait(self, seconds: float) -> tuple[str, int, str] | None:
        events = self.poller.poll(max(0, int(seconds * 1000)))
        if not events:
            return None
        flags = events[0][1]
        if flags & select.POLLERR:
            data, ancdata, _flags, _addr = self.sock.recvmsg(512, 512, _MSG_ERRQUEUE)
            return _from_error_queue(data, ancdata, self.family)
        data, (sender, *_rest) = self.sock.recvfrom(2048)
        if len(data) >= 8 and data[0] == _ECHO[self.family][1]:
            return "reply", struct.unpack("!H", data[6:8])[0], str(sender)
        return None

    def close(self) -> None:
        self.sock.close()


def _from_error_queue(
    data: bytes, ancdata: list[tuple[int, int, bytes]], family: int
) -> tuple[str, int, str] | None:
    """A router's answer, from the error queue: the probe it is about (our own echo, handed back
    in ``data``) and the router's address (`SO_EE_OFFENDER`, after the extended error)."""
    seq = struct.unpack("!H", data[6:8])[0] if len(data) >= 8 else -1
    for _level, _kind, blob in ancdata:
        if len(blob) < _EE.size:
            continue
        _errno, origin, kind, _code, _pad, _info, _data = _EE.unpack_from(blob)
        if origin not in (_ORIGIN_ICMP, _ORIGIN_ICMP6):
            continue
        offender = blob[_EE.size :]
        address = _sockaddr(offender, family)
        verdict = "hop" if kind == _TIME_EXCEEDED[family] else "unreachable"
        return verdict, seq, address
    return None


def _sockaddr(raw: bytes, family: int) -> str:
    if family == socket.AF_INET and len(raw) >= 8:
        return socket.inet_ntop(socket.AF_INET, raw[4:8])
    if family == socket.AF_INET6 and len(raw) >= 24:
        return socket.inet_ntop(socket.AF_INET6, raw[8:24])
    return "???"


def address_of(host: str) -> str:
    """The address a probe goes to: ``host`` itself when it is one, else its first resolution.
    Refused: anything but an address or a plain name, and the unspecified, multicast and
    broadcast addresses."""
    text = host.strip()
    if not text or len(text) > 253:
        raise ProbeError("host: an address or a host name")
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        if not set(text) <= _PLAIN_HOST or text.startswith(("-", ".")):
            raise ProbeError(f"host: {text!r} is not an address or a plain host name") from None
        try:
            infos = socket.getaddrinfo(text, None, type=socket.SOCK_DGRAM)
        except OSError:
            raise ProbeError(f"host: {text!r} does not resolve") from None
        address = ipaddress.ip_address(str(infos[0][4][0]))
    if address.is_unspecified or address.is_multicast or str(address) == "255.255.255.255":
        raise ProbeError(f"host: {address} is not a host to probe")
    return str(address)


def _ping(
    wire: Wire, count: int, deadline: float, clock: Callable[[], float]
) -> list[float | None]:
    sent: dict[int, float] = {}
    rtts: dict[int, float] = {}
    for seq in range(1, count + 1):
        if clock() >= deadline:
            break
        sent[seq] = clock()
        wire.send(seq, None)
        until = min(deadline, sent[seq] + PROBE_WAIT_S)
        while (left := until - clock()) > 0:
            got = wire.wait(left)
            if got is None:
                break
            kind, answered, _addr = got
            if kind == "reply" and answered in sent and answered not in rtts:
                rtts[answered] = (clock() - sent[answered]) * 1000.0
                if answered == seq:
                    break
    return [rtts.get(seq) for seq in sent]


def _trace(
    wire: Wire, max_hops: int, probes: int, deadline: float, clock: Callable[[], float]
) -> tuple[list[Hop], bool]:
    hops: list[Hop] = []
    seq = 0
    silent = 0
    for ttl in range(1, max_hops + 1):
        hop = Hop(ttl)
        hops.append(hop)
        reached = False
        for _ in range(probes):
            if clock() >= deadline:
                return hops, False
            seq += 1
            start = clock()
            wire.send(seq, ttl)
            rtt: float | None = None
            until = min(deadline, start + PROBE_WAIT_S)
            while (left := until - clock()) > 0:
                got = wire.wait(left)
                if got is None:
                    break
                kind, answered, address = got
                if answered != seq:
                    continue  # a late answer to an earlier probe
                rtt = (clock() - start) * 1000.0
                hop.addresses[address] += 1
                reached = reached or kind == "reply"
                hop.unreachable = hop.unreachable or kind == "unreachable"
                break
            hop.rtts.append(rtt)
        if reached or hop.unreachable:
            return hops, reached
        silent = 0 if any(r is not None for r in hop.rtts) else silent + 1
        if silent >= SILENT_HOPS:
            return hops, False
    return hops, False


_SLOTS: dict[int, asyncio.Semaphore] = {}


def _slot() -> asyncio.Semaphore:
    loop = id(asyncio.get_running_loop())
    if loop not in _SLOTS:
        _SLOTS.clear()  # a new event loop (a test): the old one's semaphore is not shared
        _SLOTS[loop] = asyncio.Semaphore(CONCURRENCY)
    return _SLOTS[loop]


async def _on_wire[T](
    wire: Callable[[str], Wire], address: str, work: Callable[[Wire], T]
) -> T | str:
    """``work`` on a socket to ``address``, in a worker thread and a probe slot; or the sentence
    why it could not run (no ICMP for this group, no route, no such family here)."""
    async with _slot():
        try:
            opened = wire(address)
        except PermissionError:
            return _NO_ICMP
        except OSError as exc:
            return f"cannot open an ICMP socket: {exc.strerror or exc}"
        try:
            return await asyncio.to_thread(work, opened)
        except OSError as exc:
            return f"the probe failed: {exc.strerror or exc}"
        finally:
            opened.close()


def _bounded(value: Any, low: int, high: int, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ProbeError(f"{name}: {low} to {high}")
    return value


async def ping(
    host: str,
    *,
    count: int = 3,
    timeout: float = 10.0,
    wire: Callable[[str], Wire] = _IcmpWire,
    clock: Callable[[], float] = time.monotonic,
) -> executor.Outcome:
    """ICMP echo to ``host`` from the appliance: how many answered, and how fast."""
    start = clock()
    count = _bounded(count, 1, MAX_COUNT, "count")
    try:
        address = await asyncio.to_thread(address_of, host)
    except ProbeError as exc:
        return executor.Outcome(False, "ping", "", str(exc), 0.0)
    rtts = await _on_wire(wire, address, lambda w: _ping(w, count, start + timeout, clock))
    if isinstance(rtts, str):
        return executor.Outcome(False, "ping", "", rtts, 0.0)
    got = [r for r in rtts if r is not None]
    loss = 100.0 * (len(rtts) - len(got)) / len(rtts) if rtts else 100.0
    values = {
        "address": address,
        "sent": str(len(rtts)),
        "received": str(len(got)),
        "loss_pct": pathreport.number(loss),
    }
    if got:
        values |= {
            "rtt_min_ms": pathreport.number(min(got)),
            "rtt_avg_ms": pathreport.number(sum(got) / len(got)),
            "rtt_max_ms": pathreport.number(max(got)),
        }
    text = "\n".join(f"{k} = {v}" for k, v in values.items())
    detail = f"{len(got)}/{len(rtts)} answered" if rtts else "no time to send"
    ms = round((clock() - start) * 1000.0, 1)
    return executor.Outcome(bool(got), "ping", text, detail, ms, values=tuple(values.items()))


async def trace(
    host: str,
    *,
    max_hops: int = 20,
    probes: int = 3,
    timeout: float = 60.0,
    wire: Callable[[str], Wire] = _IcmpWire,
    clock: Callable[[], float] = time.monotonic,
) -> executor.Outcome:
    """The path to ``host`` from the appliance, hop by hop, as mtr reports it."""
    start = clock()
    max_hops = _bounded(max_hops, 1, MAX_HOPS, "max_hops")
    probes = _bounded(probes, 1, MAX_PROBES, "probes")
    try:
        address = await asyncio.to_thread(address_of, host)
    except ProbeError as exc:
        return executor.Outcome(False, "trace", "", str(exc), 0.0)
    walked = await _on_wire(
        wire, address, lambda w: _trace(w, max_hops, probes, start + timeout, clock)
    )
    if isinstance(walked, str):
        return executor.Outcome(False, "trace", "", walked, 0.0)
    hops, reached = walked
    text, values = pathreport.report(hops, reached)
    values["address"] = address
    detail = f"reached in {len(hops)} hops" if reached else f"not reached ({len(hops)} hops)"
    ms = round((clock() - start) * 1000.0, 1)
    return executor.Outcome(reached, "trace", text, detail, ms, values=tuple(values.items()))


_NO_ICMP = (
    "ICMP is not permitted here: the appliance needs net.ipv4.ping_group_range to include its "
    "group (the compose file sets it)"
)
