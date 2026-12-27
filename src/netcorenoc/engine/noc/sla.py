"""A customer's service level: what its circuits' outages come to, beside its contract (ADR #587).

**What is kept is the outage; every measure is worked out from it.** No two contracts measure
alike — one asks for the availability of the month, another for the mean time to repair, a third for
the time one 10G wavelength was down in six months — so a goal says what is measured, over how many
months and of which circuits, and whoever measures in yet another way takes the outages themselves.

* **Availability** is the time in service less the time down, over the time in service, circuit by
  circuit. Two outages of one circuit at the same time are one. A circuit is in service from the
  day its *ready for service* says to the day it ceased, where those are dates.
* **The time to repair** is an outage's own, whole, in the month it ended; its downtime is shared
  between the months it crossed. The 95th percentile is the nearest rank: a repair time that was
  really had, never one between two of them.
* **What does not count** — planned maintenance, the wait for access to the customer's site — is a
  person's to say, on each outage: contracts exclude ten to twenty things and no two the same.
* **A month** is the calendar's, where the customer is; the one under way is measured so far.

It is made of what was recorded. A trap that never arrived is not in it, and nothing here guesses.

Pure.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

__all__ = [
    "MEASURES",
    "MONTHS",
    "Goal",
    "Outage",
    "SlaError",
    "Window",
    "goals_of",
    "percentile",
    "report",
    "window",
    "zone_of",
]


class SlaError(ValueError):
    """What this appliance will not keep or cannot read; the message says what."""


class Measure(NamedTuple):
    label: str
    unit: Literal["%", "h", ""]


#: What a goal may be about. An availability is at least its limit; the others are at most theirs.
MEASURES: dict[str, Measure] = {
    "availability": Measure("Availability", "%"),
    "down": Measure("Time down", "h"),
    "mean": Measure("Mean time to repair", "h"),
    "p95": Measure("95th percentile of the time to repair", "h"),
    "longest": Measure("Longest outage", "h"),
    "outages": Measure("Outages", ""),
}
#: Over how many months, the one asked for the last.
MONTHS = (1, 3, 6, 12)
MAX_GOALS = 10
MAX_WORDS = 120
HOUR = 3600.0


@dataclass(frozen=True)
class Goal:
    """One thing the contract asks. ``circuits`` are the words that find them, as in the search of
    the circuit list; empty is every circuit."""

    measure: str
    limit: float
    months: int
    circuits: str

    def finds(self, search: str) -> bool:
        return all(word in search for word in self.circuits.lower().split())

    def meets(self, value: float | None) -> bool | None:
        """None when there is nothing to judge: no repair, no time to repair."""
        if value is None:
            return None
        return value >= self.limit if self.measure == "availability" else value <= self.limit


@dataclass(frozen=True)
class Outage:
    circuit_id: int
    began: float
    ended: float | None
    counts: bool = True
    less_s: float = 0.0

    @classmethod
    def kept(cls, row: Mapping[str, Any]) -> Outage:
        """An outage as the store keeps it."""
        return cls(
            int(row["circuit_id"]), row["began_at"], row["ended_at"], row["counts"], row["less_s"]
        )

    def lasted(self, now: float) -> float:
        """How long, less what does not count."""
        whole = max(0.0, (now if self.ended is None else self.ended) - self.began)
        return max(0.0, whole - self.less_s) if self.counts else 0.0

    def weight(self, now: float) -> float:
        """The part of each of its minutes that counts, so that a month has its share."""
        whole = (now if self.ended is None else self.ended) - self.began
        return self.lasted(now) / whole if whole > 0 else 0.0


@dataclass(frozen=True)
class Window:
    """Some months, up to now when the last is under way."""

    start: float
    end: float
    now: float

    @property
    def until(self) -> float:
        return max(self.start, min(self.end, self.now))


def goals_of(given: Iterable[Mapping[str, Any]]) -> tuple[Goal, ...]:
    """The goals as they are kept, checked."""
    found = []
    for number, said in enumerate(given, 1):
        measure, months = str(said.get("measure") or ""), said.get("months")
        if measure not in MEASURES:
            raise SlaError(f"goal {number}: measure is one of {', '.join(MEASURES)}")
        if months not in MONTHS:
            raise SlaError(f"goal {number}: months is one of {', '.join(map(str, MONTHS))}")
        try:
            limit = float(said.get("limit") or 0.0)
        except (TypeError, ValueError) as exc:
            raise SlaError(f"goal {number}: limit is a number") from exc
        top = 100.0 if measure == "availability" else 10_000.0
        if not (math.isfinite(limit) and 0.0 <= limit <= top):
            raise SlaError(f"goal {number}: limit is between 0 and {top:g}")
        words = " ".join(str(said.get("circuits") or "").split())
        if len(words) > MAX_WORDS:
            raise SlaError(f"goal {number}: at most {MAX_WORDS} characters to find its circuits")
        found.append(Goal(measure, limit, int(months), words))
    if len(found) > MAX_GOALS:
        raise SlaError(f"at most {MAX_GOALS} goals")
    return tuple(found)


def zone_of(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise SlaError(f"zone: this appliance does not know {name[:64]!r}") from exc


def window(month: str, zone: ZoneInfo, now: float, months: int = 1) -> Window:
    """``months`` calendar months where the customer is, ``month`` (``2027-01``) the last."""
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise SlaError("month: as in 2027-01")
    last = int(month[:4]) * 12 + int(month[5:]) - 1

    def midnight(count: int) -> float:
        return dt.datetime(count // 12, count % 12 + 1, 1, tzinfo=zone).timestamp()

    return Window(midnight(last - months + 1), midnight(last + 1), now)


def percentile(values: Sequence[float], share: float) -> float | None:
    """The nearest rank: the smallest value with at least ``share`` percent of them at or below."""
    ordered = sorted(values)
    return ordered[max(1, math.ceil(len(ordered) * share / 100.0)) - 1] if ordered else None


def _day(text: str, zone: ZoneInfo) -> float | None:
    try:
        return dt.datetime.combine(dt.date.fromisoformat(text), dt.time(), zone).timestamp()
    except ValueError:
        return None


def _in_service(circuit: Mapping[str, Any], span: Window, zone: ZoneInfo) -> Window:
    """The part of ``span`` the circuit was in service for."""
    began = _day(str(circuit["rfs_date"]), zone)
    ceased = _day(str(circuit["cease_date"]), zone)
    start = span.start if began is None else max(span.start, began)
    end = span.until if ceased is None else min(span.until, ceased)
    return Window(start, max(start, end), span.now)


def _down(outages: Iterable[Outage], span: Window) -> float:
    """The seconds of ``span`` a circuit was down, each once however many outages say so."""
    edges: list[tuple[float, int, float]] = []
    for one in outages:
        weight = one.weight(span.now)
        start = max(one.began, span.start)
        end = min(span.now if one.ended is None else one.ended, span.until)
        if weight > 0.0 and end > start:
            edges += [(start, 1, weight), (end, -1, weight)]
    total, at, open_now = 0.0, 0.0, list[float]()
    for when, step, weight in sorted(edges):
        total += (when - at) * max(open_now, default=0.0)
        at = when
        if step > 0:
            open_now.append(weight)
        else:
            open_now.remove(weight)
    return total


class _Taken(NamedTuple):
    """What one circuit — or several, added up — had in a window."""

    service_s: float
    down_s: float
    repairs: tuple[float, ...]
    still: tuple[float, ...]
    outages: int

    def value(self, measure: str) -> float | None:
        if measure == "availability":
            if self.service_s <= 0.0:
                return None
            return 100.0 * max(0.0, 1.0 - self.down_s / self.service_s)
        if measure == "outages":
            return float(self.outages)
        if measure == "down":
            return self.down_s / HOUR
        if measure == "longest":
            return max((*self.repairs, *self.still), default=0.0) / HOUR
        if not self.repairs:
            return None
        if measure == "mean":
            return sum(self.repairs) / len(self.repairs) / HOUR
        return (percentile(self.repairs, 95.0) or 0.0) / HOUR


def _take(
    circuit: Mapping[str, Any], outages: Iterable[Outage], span: Window, zone: ZoneInfo
) -> _Taken:
    served = _in_service(circuit, span, zone)
    on = [
        o
        for o in outages
        if o.counts
        and o.began < span.until
        and (o.ended is None or o.ended > span.start or o.began >= span.start)
    ]
    ended = [o for o in on if o.ended is not None and o.ended <= span.until]
    still = [o for o in on if o.ended is None]
    return _Taken(
        served.until - served.start,
        _down(on, served),
        tuple(o.lasted(span.now) for o in ended),
        tuple(o.lasted(span.now) for o in still),
        len(on),
    )


def _together(taken: Iterable[_Taken]) -> _Taken:
    each = list(taken)
    return _Taken(
        sum(t.service_s for t in each),
        sum(t.down_s for t in each),
        tuple(r for t in each for r in t.repairs),
        tuple(r for t in each for r in t.still),
        sum(t.outages for t in each),
    )


def _shown(value: float | None) -> float | None:
    """To three places, downwards: 99.9996 % is not a hundred."""
    return None if value is None else math.floor(value * 1000.0 + 1e-6) / 1000.0


def _facts(taken: _Taken) -> dict[str, Any]:
    return {
        "availability": _shown(taken.value("availability")),
        "down_s": round(taken.down_s),
        "outages": taken.outages,
        "longest_s": round(max((*taken.repairs, *taken.still), default=0.0)),
    }


def report(
    circuits: Sequence[Mapping[str, Any]],
    outages: Iterable[Outage],
    goals: Sequence[Goal],
    *,
    month: str,
    zone: ZoneInfo,
    now: float,
    every: bool = False,
) -> dict[str, Any]:
    """One month of a customer: each circuit that had an outage or missed a goal, or ``every`` one,
    how many had nothing (``clean``), and all of them together."""
    by_circuit: dict[int, list[Outage]] = {}
    for one in outages:
        by_circuit.setdefault(one.circuit_id, []).append(one)
    span = window(month, zone, now)
    spans = [window(month, zone, now, goal.months) for goal in goals]
    rows, months, clean = [], [], 0
    covered: list[list[_Taken]] = [[] for _ in goals]
    met = [0 for _ in goals]
    for circuit in circuits:
        its = by_circuit.get(int(circuit["id"]), [])
        taken = _take(circuit, its, span, zone)
        months.append(taken)
        judged: list[dict[str, Any] | None] = []
        for i, goal in enumerate(goals):
            if not goal.finds(str(circuit["search"])):
                judged.append(None)
                continue
            over = _take(circuit, its, spans[i], zone)
            covered[i].append(over)
            value = over.value(goal.measure)
            ok = goal.meets(value)
            met[i] += ok is not False
            judged.append({"value": _shown(value), "ok": ok})
        quiet = not (taken.outages or any(j and j["ok"] is False for j in judged))
        clean += quiet
        if every or not quiet:
            names = ("id", "designation", "a_end", "z_end", "bandwidth", "service")
            rows.append({**{n: circuit[n] for n in names}, **_facts(taken), "goals": judged})
    asked = []
    for i, goal in enumerate(goals):
        value = _together(covered[i]).value(goal.measure)
        asked.append(
            {
                "measure": goal.measure,
                "label": MEASURES[goal.measure].label,
                "unit": MEASURES[goal.measure].unit,
                "limit": goal.limit,
                "months": goal.months,
                "circuits": goal.circuits,
                "covers": len(covered[i]),
                "met": met[i],
                "value": _shown(value),
                "from": spans[i].start,
            }
        )
    rows.sort(key=lambda r: (-r["down_s"], str(r["designation"])))
    return {
        "month": month,
        "from": span.start,
        "to": span.end,
        "so_far": span.start <= now < span.end,
        "circuits": len(circuits),
        "clean": clean,
        "all": _facts(_together(months)),
        "goals": asked,
        "rows": rows,
    }
