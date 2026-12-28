"""A number a routine read, and whether it is where it should be (ADR #594).

Optical power, OSNR, bit error rate, the distance to the end of the fibre: what a NOC looks at is a
number, its unit and the limits it should keep. **The limits are the customer's**: what is healthy
for a 400G channel is broken for a 100G one, and every vendor has its own, so a routine says them
and nothing here assumes one.

A value the equipment did not give (``N/A`` while the signal is lost) is a reading too: it is
neither inside its limits nor outside them, and a routine that tests for either goes on to its
default.

Pure.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

__all__ = ["Reading", "spelled", "told", "within"]


def spelled(value: float) -> str:
    """The number as equipment prints it: ``-12.4``, and ``8.78E-04`` for an error rate."""
    if value and abs(value) < 1e-2:
        return f"{value:.2E}"
    return f"{value:.4f}".rstrip("0").rstrip(".") if abs(value) < 1e6 else f"{value:g}"


@dataclass(frozen=True)
class Reading:
    name: str
    label: str
    #: None: the equipment answered without it.
    value: float | None
    unit: str = ""
    low: float | None = None
    high: float | None = None
    #: The device it was read on.
    host: str = ""
    #: The routine, when one called another, whose step took it: ``span/``.
    prefix: str = ""

    @property
    def state(self) -> str:
        """``unread``; ``low`` or ``high`` (outside its limits); ``ok``; ``plain`` (it has none)."""
        if self.value is None:
            return "unread"
        if self.low is not None and self.value < self.low:
            return "low"
        if self.high is not None and self.value > self.high:
            return "high"
        return "plain" if self.low is None and self.high is None else "ok"

    def said(self) -> str:
        """``OSNR 18.2 dB, below 24``; the limit only when it is broken."""
        if self.value is None:
            return f"{self.label} not read"
        crossed = {
            "low": f", below {spelled(self.low or 0)}",
            "high": f", above {spelled(self.high or 0)}",
        }
        unit = f" {self.unit}" if self.unit else ""
        return f"{self.label} {spelled(self.value)}{unit}{crossed.get(self.state, '')}"


def told(readings: Iterable[Reading]) -> str:
    """What a run measured, in one line: the last value of each, those out of their limits first.
    What a conclusion says beside a routine's own words, which rarely name a number. Empty when it
    read none."""
    last = {(r.host, r.prefix, r.name): r for r in readings if r.value is not None}
    ranked = sorted(last.values(), key=lambda r: r.state not in ("low", "high"))
    return " · ".join(r.said() for r in ranked) + "." if ranked else ""


def within(readings: Iterable[Reading]) -> bool | None:
    """True when every reading keeps its limits, False when one does not, None when one is missing
    and no other is outside: that is not an answer."""
    states = [r.state for r in readings]
    if any(s in ("low", "high") for s in states):
        return False
    return None if not states or "unread" in states else True
