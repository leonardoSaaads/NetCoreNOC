"""Which syslog lines come in, decided before anything is written (ADR #606).

A trap is a device's word on one fault; syslog is its whole diary, and one device in a loop writes
thousands of lines a second. So the choice is made where the datagram is read — in the ingest
process, or in the proxy beside the devices — for the price of reading three digits:

* **on or off**, for each broker, and off until an admin turns it on;
* **the level**: the priority at the front of the line says how serious it is (RFC 5424 §6.2.1);
* **the quota**: lines a second for the broker. One device never takes more than half of it, and
  the last quarter is kept for errors and worse, so a chatty device cannot hide a serious line.

Traps never pass through here and are never counted against a quota. Everything refused is counted
by its reason. Python's standard library alone: the proxy ships this file.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from typing import Any

__all__ = [
    "BURST_S",
    "DEFAULT",
    "REASONS",
    "SERIOUS",
    "Gate",
    "Policy",
    "is_syslog",
    "priority",
]

#: Seconds of quota a broker may use at once: a fault writes its lines together.
BURST_S = 5.0
#: Error and worse (RFC 5424): the last quarter of the quota is theirs alone.
SERIOUS = 3
_KEPT_FOR_SERIOUS = 0.25
#: Devices whose share is remembered; the one heard least recently is forgotten.
_DEVICES = 8192
#: What can become of a line.
REASONS = ("taken", "off", "level", "quota")

#: ``(broker, on, level, lines a second)``.
Policy = tuple[int, bool, int, float]
DEFAULT: Policy = (1, False, 5, 100.0)


def is_syslog(datagram: bytes) -> bool:
    """A syslog line begins ``<``; an SNMP message is a BER sequence and begins with byte 0x30."""
    return datagram[:1] == b"<"


def priority(datagram: bytes) -> int | None:
    """The number in ``<PRI>``, 0 to 191, or None where there is none."""
    end = datagram.find(b">", 1, 5)
    digits = datagram[1:end]
    if end < 2 or not digits.isdigit():
        return None
    value = int(digits)
    return value if value <= 191 else None


class _Bucket:
    __slots__ = ("at", "left")

    def __init__(self, left: float, at: float) -> None:
        self.left, self.at = left, at

    def take(self, now: float, rate: float, size: float, floor: float) -> bool:
        self.left = min(size, self.left + max(0.0, now - self.at) * rate)
        self.at = now
        if self.left - 1.0 < floor:
            return False
        self.left -= 1.0
        return True


class Gate:
    """The policies as one document, and what each broker has used of its quota.

    The document is ``{"default": P, "ports": {"1163": P}, "nets": [["10.0.0.0/8", P], …]}``, each
    ``P`` a :data:`Policy` as a list and the networks longest first: a line is its port's, or its
    source's, as a trap is (`engine/operate/routing.py`).
    """

    def __init__(self, document: Mapping[str, Any] | None = None) -> None:
        self.counts: dict[int, list[int]] = {}
        self._brokers: dict[int, _Bucket] = {}
        self._devices: dict[tuple[int, str], _Bucket] = {}
        self._of: dict[str, Policy] = {}
        self.document: dict[str, Any] = {}
        self.set(document or {})

    def set(self, document: Mapping[str, Any]) -> None:
        self.document = dict(document)
        self._default = _policy(document.get("default"))
        self._ports = {int(p): _policy(v) for p, v in dict(document.get("ports") or {}).items()}
        self._nets = [
            (ipaddress.ip_network(net), _policy(v)) for net, v in document.get("nets") or ()
        ]
        self._of.clear()

    def policy(self, source: str, port: int = 0) -> Policy:
        own = self._ports.get(port)
        if own is not None:
            return own
        if not self._nets:
            return self._default
        known = self._of.get(source)
        if known is None:
            address = ipaddress.ip_address(source)
            known = next(
                (p for net, p in self._nets if net.version == address.version and address in net),
                self._default,
            )
            if len(self._of) >= _DEVICES:
                self._of.clear()
            self._of[source] = known
        return known

    def takes(self, datagram: bytes, source: str, now: float, port: int = 0) -> bool:
        """Whether this line comes in. ``now`` is a clock that only goes forward."""
        broker, on, level, rate = self.policy(source, port)
        counts = self.counts.setdefault(broker, [0] * len(REASONS))
        if not on:
            counts[1] += 1
            return False
        pri = priority(datagram)
        severity = 5 if pri is None else pri & 7  # RFC 3164 §4.3.3: no priority reads as notice
        if severity > level:
            counts[2] += 1
            return False
        if not self._room(broker, source, severity, rate, now):
            counts[3] += 1
            return False
        counts[0] += 1
        return True

    def _room(self, broker: int, source: str, severity: int, rate: float, now: float) -> bool:
        whole = max(1.0, rate * BURST_S)
        key = (broker, source)
        device = self._devices.pop(key, None) or _Bucket(max(1.0, whole / 2), now)
        self._devices[key] = device
        if len(self._devices) > _DEVICES:
            del self._devices[next(iter(self._devices))]
        shared = self._brokers.get(broker)
        if shared is None:
            shared = self._brokers[broker] = _Bucket(whole, now)
        floor = 0.0 if severity <= SERIOUS else whole * _KEPT_FOR_SERIOUS
        if not device.take(now, rate / 2, max(1.0, whole / 2), 0.0):
            return False
        return shared.take(now, rate, whole, floor)


def _policy(value: object) -> Policy:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return DEFAULT
    broker, on, level, rate = value
    return int(broker), bool(on), int(level), float(rate)
