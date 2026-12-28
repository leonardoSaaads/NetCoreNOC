"""An OTDR trace, read from the file the equipment keeps (Telcordia SR-4731, `.sor`; ADR #595).

An OTDR sends light into a fibre and draws what comes back: where it ends, where it is spliced,
where it bends. Line cards measure and leave the drawing on their own disk, in the one format every
vendor writes. Reading it here is what puts the trace in the case, and the distance to the break in
a routine's hands, without anybody reaching the device.

**The bytes are the device's**, so nothing in them is believed: every read is inside the file, every
count has a ceiling, and what does not add up is a :class:`TraceError`. The checksum is not one of
those: several vendors write it wrong, and the trace is readable all the same.

What is read is what a person looks for: the wavelength and the pulse, the events with their loss
and reflectance, the end of the fibre, the total loss, and the curve, reduced to what a screen can
draw. A bucket of samples keeps its highest and its lowest, so a reflection one sample wide is still
there.

Pure.
"""

from __future__ import annotations

import struct
import sys
from array import array
from dataclasses import dataclass

__all__ = ["Event", "Trace", "TraceError", "is_trace", "read"]

#: Light in vacuum, km per microsecond.
_C = 0.299792458
_MAX_BLOCKS, _MAX_EVENTS, _MAX_POINTS = 64, 2000, 2_000_000
#: The buckets the curve is reduced to: two points each.
BUCKETS = 700
#: How much past the end of the fibre is drawn: the noise that shows it ended.
_PAST = 1.12


class TraceError(ValueError):
    """A file that is not a trace this appliance can read, with the sentence why."""


@dataclass(frozen=True)
class Event:
    """One thing the light met on its way."""

    km: float
    loss_db: float
    reflectance_db: float | None
    #: ``loss`` (a splice, a bend), ``reflection`` (a connector, a break) or ``end``.
    kind: str


@dataclass(frozen=True)
class Trace:
    fibre: str
    a_end: str
    z_end: str
    equipment: str
    taken_at: int
    wavelength_nm: float
    pulse_ns: int
    loss_db: float | None
    orl_db: float | None
    events: tuple[Event, ...]
    #: Kilometres and decibels above the noise, in order.
    points: tuple[tuple[float, float], ...]

    @property
    def end_km(self) -> float | None:
        """Where the fibre ends: the event that says so, or else the last one. What comes after it
        is an echo."""
        ends = [e.km for e in self.events if e.kind == "end"]
        return min(ends) if ends else self.events[-1].km if self.events else None

    @property
    def worst(self) -> Event | None:
        """The event that loses the most on the way to the end."""
        along = [e for e in self.events if e.kind != "end" and e.km < (self.end_km or 0)]
        return max(along, key=lambda e: e.loss_db, default=None)


class _Reader:
    """Little-endian reads that never leave their block."""

    def __init__(self, data: bytes) -> None:
        self.data, self.at = data, 0

    def take(self, size: int) -> bytes:
        if size < 0 or self.at + size > len(self.data):
            raise TraceError("the trace ends before it should")
        self.at += size
        return self.data[self.at - size : self.at]

    def number(self, form: str) -> int:
        return int(struct.unpack("<" + form, self.take(struct.calcsize("<" + form)))[0])

    def numbers(self, form: str, count: int) -> list[int]:
        return [self.number(form) for _ in range(count)]

    def text(self) -> str:
        """The words up to the next zero, as a person reads them."""
        end = self.data.find(b"\0", self.at)
        if end < 0:
            raise TraceError("the trace ends before it should")
        raw = self.data[self.at : end]
        self.at = end + 1
        words = "".join(c if c.isprintable() else " " for c in raw.decode("latin-1"))
        return " ".join(words.split())[:80]


def is_trace(data: bytes) -> bool:
    """Do these bytes begin as a trace does? Issue 2 says ``Map``; issue 1 names its first block
    where issue 2 would."""
    return data.startswith(b"Map\0") or (data[8:18] == b"GenParams\0")


def _blocks(data: bytes) -> tuple[int, dict[str, _Reader]]:
    """The file's blocks by name, each on its own, and the issue of the format."""
    head = _Reader(data)
    issue = 1
    if data.startswith(b"Map\0"):
        issue, head.at = 2, 4
    head.number("H")
    start, count = head.number("I"), head.number("H") - 1
    if not 1 <= count <= _MAX_BLOCKS:
        raise TraceError("not an OTDR trace")
    out: dict[str, _Reader] = {}
    for _ in range(count):
        name = head.text()
        head.number("H")
        size = head.number("I")
        block = _Reader(data[start : start + size])
        if issue == 2 and block.text() != name:
            raise TraceError(f"the trace's {name[:20] or 'first'} block is not where it says")
        out.setdefault(name, block)
        start += size
    return issue, out


def _general(block: _Reader, issue: int) -> tuple[str, str, str]:
    """The fibre and its two ends, as whoever set the equipment up named them."""
    block.take(2)
    cable, fibre = block.text(), block.text()
    block.take(4 if issue == 2 else 2)
    return fibre or cable, block.text(), block.text()


def _made_by(block: _Reader | None) -> str:
    if block is None:
        return ""
    maker, model = block.text(), block.text()
    return " ".join(part for part in (maker, model) if part)


@dataclass(frozen=True)
class _Fixed:
    taken_at: int
    wavelength_nm: float
    pulse_ns: int
    #: Kilometres between two samples, and for one 100 ps of travel.
    step_km: float
    tick_km: float


def _fixed(block: _Reader, issue: int) -> _Fixed:
    taken_at = block.number("I")
    block.take(2)
    wavelength = block.number("H") / 10
    if wavelength < 600:  # some write nanometres where the format has tenths of one
        wavelength *= 10
    block.take(8 if issue == 2 else 4)
    widths = block.number("H")
    if not 1 <= widths <= 16:
        raise TraceError("the trace gives no pulse width")
    pulses = block.numbers("H", widths)
    spacings = block.numbers("I", widths)
    block.numbers("I", widths)
    index = block.number("I") * 1e-5
    if not 1.0 <= index <= 2.0 or not spacings[0]:
        raise TraceError("the trace gives no distance")
    per_us = _C / index
    return _Fixed(taken_at, wavelength, pulses[0], spacings[0] * 1e-8 * per_us, 1e-4 * per_us)


def _events(
    block: _Reader | None, issue: int, tick_km: float
) -> tuple[list[Event], float | None, float | None]:
    """The events, the total loss and the return loss."""
    if block is None:
        return [], None, None
    count = block.number("H")
    if count > _MAX_EVENTS:
        raise TraceError(f"the trace has more than {_MAX_EVENTS} events")
    found = []
    for _ in range(count):
        block.take(2)
        km = block.number("I") * tick_km
        block.take(2)
        loss, reflectance = block.number("h") / 1000, block.number("i") / 1000
        code = block.take(8).decode("latin-1")
        if issue == 2:
            block.take(20)
        block.text()
        kind = "end" if code[1] in "ED" else "reflection" if code[0] in "12" else "loss"
        found.append(Event(round(km, 4), loss, reflectance if code[0] in "12" else None, kind))
    try:
        total = block.number("i") / 1000
        block.take(8)
        returned = block.number("H") / 1000
    except TraceError:  # some leave the summary out
        return found, None, None
    return found, total or None, returned or None


def _samples(block: _Reader) -> tuple[array[int], float]:
    """The first curve's samples, in decibels down, and how much one unit of them is worth."""
    count, curves = block.number("I"), block.number("H")
    size, scale = block.number("I"), block.number("H")
    if not curves or not 1 <= size <= _MAX_POINTS or size > count:
        raise TraceError("the trace has no curve this appliance can read")
    out = array("H")
    out.frombytes(block.take(size * 2))
    if sys.byteorder == "big":
        out.byteswap()
    return out, (scale or 1000) / 1e6


def _curve(
    samples: array[int], unit: float, step_km: float, until: float
) -> list[tuple[float, float]]:
    """The curve up to ``until``: the highest and the lowest of each bucket, as they come."""
    shown = samples[: max(2, min(len(samples), int(until / step_km) + 1))]
    floor = max(samples)
    width = max(1, -(-len(shown) // BUCKETS))
    out: list[tuple[float, float]] = []
    for start in range(0, len(shown), width):
        bucket = shown[start : start + width]
        low, high = max(bucket), min(bucket)
        for at in sorted({bucket.index(low), bucket.index(high)}):
            out.append((round((start + at) * step_km, 4), round((floor - bucket[at]) * unit, 2)))
    return out


def read(data: bytes) -> Trace:
    """The trace in ``data``, or a :class:`TraceError` that says why it is not one."""
    if not is_trace(data):
        raise TraceError("not an OTDR trace")
    issue, blocks = _blocks(data)
    missing = [n for n in ("GenParams", "FxdParams", "DataPts") if n not in blocks]
    if missing:
        raise TraceError(f"the trace has no {missing[0]} block")
    fibre, a_end, z_end = _general(blocks["GenParams"], issue)
    fixed = _fixed(blocks["FxdParams"], issue)
    events, loss, returned = _events(blocks.get("KeyEvents"), issue, fixed.tick_km)
    samples, unit = _samples(blocks["DataPts"])
    reach = len(samples) * fixed.step_km
    trace = Trace(
        fibre,
        a_end,
        z_end,
        _made_by(blocks.get("SupParams")),
        fixed.taken_at,
        fixed.wavelength_nm,
        fixed.pulse_ns,
        loss,
        returned,
        tuple(events),
        (),
    )
    until = reach if trace.end_km is None else min(reach, trace.end_km * _PAST + 0.5)
    curve = _curve(samples, unit, fixed.step_km, until)
    return Trace(**{**vars(trace), "points": tuple(curve)})
