"""Which of these addresses answer, asked all at once (ADR #605).

Every element is asked every minute, so asking one after the other would never end: a thousand
echoes leave in a second and their answers are collected as they come, as ``fping`` does. What does
not answer is asked twice more before it counts as silence — one lost packet is not a device that
is off. An address with no ICMP answer is then tried over TCP, where **a refusal is an answer too**:
only something that is there can refuse. That is also the whole check where ICMP is not permitted.

Nothing but the question is sent: no credential, no payload of anybody's. The kernel's unprivileged
ICMP socket is used (``net.ipv4.ping_group_range``), so it needs no capability.

The Python standard library alone: the same module runs in a broker's remote proxy, where the
devices of a network this appliance cannot reach are (`netcorenoc/proxy/package.py`).
"""

from __future__ import annotations

import contextlib
import errno
import ipaddress
import selectors
import socket
import struct
import time
from collections.abc import Iterator, Mapping
from typing import NamedTuple

__all__ = ["PORTS", "Answers", "Patience", "Sweep", "askable", "sweep"]

#: Address → (milliseconds, how it answered: ``icmp`` or ``tcp/22``). Absent: it did not.
Answers = dict[str, tuple[float, str]]


class Sweep(NamedTuple):
    """Who answered, and who could not be asked: of them nothing is known, least of all silence."""

    answers: Answers
    unasked: frozenset[str] = frozenset()


#: Where a device that ignores ICMP may still say it is there: its command line, its web page.
PORTS = (22, 443, 23, 80)
TRIES = 3
WAIT_S = 1.0
#: Echoes sent before their answers are read, so the replies fit the socket's buffer.
BURST = 64
#: TCP connections open at the same time.
CONNECTIONS = 256
_ECHO: dict[int, tuple[int, int]] = {4: (8, 0), 6: (128, 129)}
_REFUSED = (errno.ECONNREFUSED, 10061)


class Patience:
    """When to ask again an address that has never answered: every turn would only fill somebody's
    firewall log. Now, after ten minutes, and then once an hour."""

    def __init__(self) -> None:
        self._asked: dict[str, tuple[int, float]] = {}

    def due(self, address: str, now: float) -> bool:
        times, at = self._asked.get(address, (0, 0.0))
        if times and now - at < (600.0 if times < 3 else 3600.0):
            return False
        self._asked[address] = (times + 1, now)
        return True


def askable(address: str) -> bool:
    """Whether it is one host's address: not a group, a broadcast or nobody's."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return not (ip.is_unspecified or ip.is_multicast or str(ip) == "255.255.255.255")


def _version(address: str) -> int:
    return 6 if ":" in address else 4


def _chunks(items: list[str], size: int) -> Iterator[list[str]]:
    for at in range(0, len(items), size):
        yield items[at : at + size]


def _speaks(version: int) -> bool:
    """Whether this host has that version of IP at all."""
    try:
        socket.socket(socket.AF_INET6 if version == 6 else socket.AF_INET).close()
    except OSError:
        return False
    return True


def _icmp(version: int) -> socket.socket | None:
    family, proto = (
        (socket.AF_INET6, getattr(socket, "IPPROTO_ICMPV6", 58))
        if version == 6
        else (socket.AF_INET, socket.IPPROTO_ICMP)
    )
    try:
        sock = socket.socket(family, socket.SOCK_DGRAM, proto)
    except OSError:  # not permitted here, or no such family
        return None
    for buffer in (socket.SO_RCVBUF, socket.SO_SNDBUF):
        with contextlib.suppress(OSError):
            sock.setsockopt(socket.SOL_SOCKET, buffer, 1 << 20)
    return sock


def _ping(sock: socket.socket, version: int, addresses: list[str], wait: float) -> Answers:
    """One round of echoes: who answered within ``wait`` of the last one sent."""
    ask, reply = _ECHO[version]
    sent: dict[int, tuple[str, float]] = {}
    out: Answers = {}

    def read(seconds: float) -> None:
        until = time.monotonic() + seconds
        while len(out) < len(sent) and (left := until - time.monotonic()) > 0:
            sock.settimeout(left)
            try:
                data, _sender = sock.recvfrom(1024)
            except OSError:  # nothing came in time, or an "unreachable" for one of them
                continue
            if len(data) < 8 or data[0] != reply:
                continue
            # By the number of the question, not by the sender: a router answers for its loopback.
            asked = sent.get(struct.unpack("!H", data[6:8])[0])
            if asked is not None and asked[0] not in out:
                out[asked[0]] = ((time.monotonic() - asked[1]) * 1000.0, "icmp")

    for number, address in enumerate(addresses, 1):
        question = struct.pack("!BBHHH", ask, 0, 0, 0, number) + b"netcorenoc"
        sent[number] = (address, time.monotonic())
        sock.settimeout(0.05)  # a full buffer empties in less; the next round asks again
        with contextlib.suppress(OSError):  # no route to this one: the others are still asked
            sock.sendto(question, (address, 0))
        if number % BURST == 0:
            read(0.02)
    read(wait)
    return out


def _knock(addresses: list[str], port: int, wait: float) -> Answers:
    """Who accepts a TCP connection on ``port`` — or refuses it, which is an answer."""
    out: Answers = {}
    with selectors.DefaultSelector() as selector:
        for address in addresses:
            family = socket.AF_INET6 if _version(address) == 6 else socket.AF_INET
            sock = socket.socket(family, socket.SOCK_STREAM)
            sock.setblocking(False)
            started = time.monotonic()
            code = sock.connect_ex((address, port))
            if code == 0 or code in _REFUSED:
                out[address] = ((time.monotonic() - started) * 1000.0, f"tcp/{port}")
                sock.close()
            elif code in (errno.EINPROGRESS, errno.EWOULDBLOCK, 10035):
                selector.register(sock, selectors.EVENT_WRITE, (address, started))
            else:
                sock.close()
        until = time.monotonic() + wait
        while selector.get_map() and (left := until - time.monotonic()) > 0:
            for key, _events in selector.select(left):
                sock, (address, started) = key.fileobj, key.data  # type: ignore[assignment]
                code = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if code == 0 or code in _REFUSED:
                    out[address] = ((time.monotonic() - started) * 1000.0, f"tcp/{port}")
                selector.unregister(sock)
                sock.close()
        for key in list(selector.get_map().values()):
            key.fileobj.close()  # type: ignore[union-attr]
    return out


def sweep(known: Mapping[str, str], *, tries: int = TRIES, wait: float = WAIT_S) -> Sweep:
    """Ask every address of ``known``, each with how it answered before (empty: it never did).
    Blocking: a caller on an event loop gives it a thread.

    One that answers echoes is asked by echo alone: a firewall that refuses connections for a
    device that is off would otherwise speak for it. Where ICMP is not permitted here, such a
    device may still be reached over TCP; when it is not, nothing is said of it.
    """
    asking = {a: how for a, how in known.items() if askable(a)}
    wanted = {a: how for a, how in asking.items() if _speaks(_version(a))}
    out: Answers = {}
    unasked = set(asking) - set(wanted)
    for version in (4, 6):
        mine = [a for a, how in wanted.items() if how in ("", "icmp") and _version(a) == version]
        sock = _icmp(version) if mine else None
        if sock is None:
            unasked.update(a for a in mine if wanted[a] == "icmp")
            continue
        with sock:
            for _ in range(tries):
                for some in _chunks([a for a in mine if a not in out], 4096):
                    out |= _ping(sock, version, some, wait)
    for port in PORTS:
        for turn in range(tries):
            asked = [a for a, how in wanted.items() if a not in out and how == f"tcp/{port}"]
            if turn == 0:  # one never heard of is asked once: it raises no alarm by its silence
                asked += [a for a in wanted if a not in out and (not wanted[a] or a in unasked)]
            for some in _chunks(asked, CONNECTIONS):
                out |= _knock(some, port, wait)
    return Sweep(out, frozenset(unasked - set(out)))
