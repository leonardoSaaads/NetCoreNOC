"""What a RADIUS file says, for whoever has to solve the case (ADR #621).

Three questions, in the order they are asked: **how many were online**, minute by minute; **what
took them down**, by what the concentrator gave as the reason; and **where**: one port that lost
all of its own is a cut, every port at once is the concentrator. So :func:`of` counts
`radiuslog.py`'s sessions along the time and by place, and finds the worst moment of each.

Nobody is named here: who the subscribers are is in the file, for who opens it.

Pure.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from netcorenoc.engine.noc.radiuslog import SILENT, Log, Session, read

__all__ = ["ASKED", "FIELDS", "GROUPS", "View", "of", "sessions"]

#: What a routine tests of one, as ``step.field``.
FIELDS = frozenset(
    {"online", "peak", "ended", "refused", "unanswered", "lost", "lost_place", "lost_cause", "back"}
)
#: Why a session ended (`Acct-Terminate-Cause`, RFC 2866), as three answers a NOC acts on: the
#: line went, the concentrator did it (or stopped saying), or somebody asked. What is not here was
#: asked for.
GROUPS: dict[str, frozenset[str]] = {
    "line": frozenset(
        {"Lost-Carrier", "Lost-Service", "Lost-Power", "Port-Error", "Port-Suspended"}
    ),
    "nas": frozenset(
        {"NAS-Error", "NAS-Request", "NAS-Reboot", "Service-Unavailable", "Port-Unneeded"}
        | {"Port-Preempted", "Port-Reinit", "Admin-Reboot", "Callback", SILENT}
    ),
}
ASKED = "asked"
#: The steps the time is cut in, in seconds: the first that gives no more than this many.
_STEPS = (1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 43200, 86400)
_MOST = 96
#: The places a screen lists; the text an agent reads has fewer.
_PLACES, _TOLD = 40, 12
#: What ends this close together ended for one reason.
_TOGETHER = 60.0
#: The worst moments of the places that are looked at to find the one of the file.
_MOMENTS = 12
_STATION = re.compile(r":?(?:[0-9a-f]{2}[:.-]){5}[0-9a-f]{2}\Z", re.IGNORECASE)
_TAIL = re.compile(r"[^A-Za-z0-9]+[A-Za-z0-9]*\Z")


@dataclass(frozen=True)
class View:
    #: What the screen's card says before the picture is drawn.
    about: dict[str, Any]
    values: dict[str, str]
    text: str
    drawn: dict[str, Any]


@dataclass(frozen=True)
class _Drop:
    """The most sessions a place lost together, of how many, and how many came back."""

    at: float
    lost: int
    of: int
    cause: str
    back: int


def of(text: str) -> View | None:
    """What ``text`` says, or None when it is not RADIUS or says nothing."""
    log = read(text)
    if not log.last:
        return None
    sessions = log.sessions
    places = _places(sessions)
    silent = any(s.cause == SILENT for s in sessions)
    # What nobody reported is known only as often as the sessions are reported on.
    together = max(_TOGETHER, log.every) if silent else _TOGETHER
    drops = {name: _drop(its, together) for name, its in places.items()}
    rows = [_row(name, its, drops[name]) for name, its in places.items()]
    rows.sort(key=lambda row: (-(row["lost"] or 0), -row["ended"], row["place"]))
    worst = _worst(places, drops, together)
    step, at = _clock(log)
    online = _online(sessions, [*(t + step for t in at[:-1]), log.last])
    about: dict[str, Any] = {
        "online": online[-1] if sessions else None,
        "peak": max(online) if sessions else None,
        "ended": sum(s.end is not None for s in sessions) if sessions else None,
        "refused": len(log.refused),
        "unanswered": len(log.unanswered),
        "zoned": log.zoned,
        "first": log.first,
        "last": log.last,
        "worst": worst,
    }
    drawn = {
        "zoned": log.zoned,
        "at": at,
        "step": step,
        "online": online if sessions else None,
        "ended": _by_reason(sessions, at) if sessions else None,
        "signed": {
            "accepted": _count(log.accepted, at),
            "refused": _count((t for t, _why in log.refused), at),
            "unanswered": _count(log.unanswered, at),
        }
        if log.accepted or log.refused or log.unanswered
        else None,
        "places": rows[:_PLACES],
        "more": max(0, len(rows) - _PLACES),
        "causes": Counter(s.cause or "—" for s in sessions if s.end is not None).most_common(8),
        "reasons": Counter(why for _t, why in log.refused if why).most_common(5),
        "worst": worst,
    }
    known = {
        **{key: about[key] for key in ("online", "peak", "ended", "refused", "unanswered")},
        "lost": worst and worst["lost"],
        "lost_place": worst and worst["place"],
        "lost_cause": worst and worst["cause"],
        "back": worst and worst["back"],
    }
    values = {key: str(value) for key, value in known.items() if value not in (None, "")}
    return View(about, values, _told(about, drawn), drawn)


def sessions(text: str | None) -> dict[str, Any] | None:
    """What the screen draws of ``text``: along the time and by port; None when it says nothing."""
    view = of(text or "")
    return None if view is None else view.drawn


# --- where --------------------------------------------------------------------------------------


class _Place:
    """The sessions of one port, and the order they ended in."""

    def __init__(self, sessions: list[Session]) -> None:
        self.sessions = sessions
        self.gone = sorted(
            ((s.end, s) for s in sessions if s.end is not None), key=lambda pair: pair[0]
        )
        self.ends = [end for end, _s in self.gone]

    def lost(self, begin: float, until: float) -> _Drop | None:
        """What it lost between two moments, when it was more than people coming and going."""
        gone = self.gone[bisect_left(self.ends, begin) : bisect_right(self.ends, until)]
        who = {_who(s): end for end, s in reversed(gone)}  # the first time, of who fell twice
        if len(who) < 3:
            return None
        at = gone[0][0]
        there = sum(s.start < at and (s.end is None or s.end >= at) for s in self.sessions)
        if len(who) * 5 < there:
            return None
        back = {s.user for s in self.sessions if s.user in who and s.start >= who[s.user]}
        causes = Counter(s.cause for _end, s in gone)
        return _Drop(at, len(who), max(there, len(who)), causes.most_common(1)[0][0], len(back))


def _who(s: Session) -> str:
    """The subscriber, or the session itself when it names none."""
    return s.user or str(id(s))


def _places(sessions: Sequence[Session]) -> dict[str, _Place]:
    """The sessions by the port they came in by.

    The concentrator says it in one of three attributes, and often with the subscriber's own part
    after it (`olt-1 xpon 0/1/3:12.1`): the first one that puts subscribers together is taken, cut
    from its end until it does.
    """
    users = len({_who(s) for s in sessions})
    chosen: list[str] | None = None
    for which in range(3):
        names = [_STATION.sub("", s.places[which]) for s in sessions]
        for _cut in range(6):
            if chosen is not None or sum(map(bool, names)) * 2 < len(names):
                break
            if len(set(names)) * 2 <= users:
                chosen = names
            names = [_TAIL.sub("", name) for name in names]
    many = len({s.nas for s in sessions}) > 1
    out: dict[str, list[Session]] = defaultdict(list)
    for name, s in zip(chosen or [""] * len(sessions), sessions, strict=True):
        out[(f"{s.nas} {name}".strip() if many or not name else name)[:80]].append(s)
    return {name: _Place(its) for name, its in out.items()}


def _row(name: str, place: _Place, drop: _Drop | None) -> dict[str, Any]:
    causes = Counter(s.cause for _end, s in place.gone)
    return {
        "place": name or "—",
        "online": len(place.sessions) - len(place.gone),
        "peak": _peak(place.sessions),
        "ended": len(place.gone),
        "cause": causes.most_common(1)[0][0] if causes else "",
        "lost": drop and drop.lost,
        "lost_at": drop and drop.at,
        "back": drop and drop.back,
    }


def _drop(place: _Place, together: float) -> _Drop | None:
    """The moment a place lost the most of its subscribers: of two as large, the first and the last
    are weighed, and the one fewer came back from is the worse."""
    first = most = 0
    moments: list[float] = []
    inside: Counter[str] = Counter()
    for end, s in place.gone:
        inside[_who(s)] += 1
        while end - place.ends[first] > together:
            old = _who(place.gone[first][1])
            inside[old] -= 1
            if not inside[old]:
                del inside[old]
            first += 1
        if len(inside) > most:
            most, moments = len(inside), [place.ends[first]]
        elif len(inside) == most and place.ends[first] > moments[-1] + together:
            moments[1:] = [place.ends[first]]
    drops = [drop for at in moments if (drop := place.lost(at, at + together))]
    return min(drops, key=_least, default=None)


def _least(drop: _Drop) -> tuple[int, int]:
    """Worst first: who lost more, then who got fewer back."""
    return -drop.lost, drop.back


def _worst(
    places: dict[str, _Place], drops: dict[str, _Drop | None], together: float
) -> dict[str, Any] | None:
    """The worst moment of the file: the places that lost theirs at the same time are one."""
    seen = sorted((d for d in drops.values() if d is not None), key=_least)
    moments = []
    for at in sorted({d.at for d in seen[:_MOMENTS]}):
        its = {name: place.lost(at - 1, at + together) for name, place in places.items()}
        moments.append({name: drop for name, drop in its.items() if drop is not None})
    best = min(
        moments,
        key=lambda its: (-sum(d.lost for d in its.values()), sum(d.back for d in its.values())),
        default=None,
    )
    if not best:
        return None
    causes: Counter[str] = Counter()
    for drop in best.values():
        causes[drop.cause] += drop.lost
    return {
        "at": min(d.at for d in best.values()),
        "lost": sum(d.lost for d in best.values()),
        "of": sum(d.of for d in best.values()),
        "place": next(iter(best)) if len(best) == 1 else "",
        "places": len(best),
        "cause": causes.most_common(1)[0][0],
        "back": sum(d.back for d in best.values()),
    }


# --- when ---------------------------------------------------------------------------------------


def _clock(log: Log) -> tuple[int, list[float]]:
    """The step the time is cut in and where each begins: on round moments, as a clock has them."""
    first, last = log.first, log.last
    ends = [s.end for s in log.sessions if s.end is not None]
    if ends and last - first > 4 * (last - min(ends)) > 0:
        first = min(ends)  # one session open since last month does not stretch the picture
    span = max(1.0, last - first)
    step = next((s for s in _STEPS if span / s <= _MOST), None)
    if step is None:
        step = 86400 * (int(span / 86400 / _MOST) + 1)
    begin = int(first // step) * step
    return step, [float(t) for t in range(begin, int(last) + 1, step)]


def _online(sessions: Sequence[Session], at: Sequence[float]) -> list[int]:
    starts = sorted(s.start for s in sessions)
    ends = sorted(s.end for s in sessions if s.end is not None)
    return [bisect_right(starts, t) - bisect_right(ends, t) for t in at]


def _peak(sessions: Sequence[Session]) -> int:
    """The most at once; who ends and who starts at the same second are not two."""
    return max(_online(sessions, [s.start for s in sessions]), default=0)


def _count(moments: Iterable[float], at: Sequence[float]) -> list[int]:
    ordered = sorted(moments)
    edges = [bisect_left(ordered, t) for t in at] + [len(ordered)]
    return [edges[i + 1] - edges[i] for i in range(len(at))]


def _by_reason(sessions: Sequence[Session], at: Sequence[float]) -> dict[str, list[int]]:
    ends: dict[str, list[float]] = {name: [] for name in (*GROUPS, ASKED)}
    for s in sessions:
        if s.end is not None:
            ends[next((g for g, causes in GROUPS.items() if s.cause in causes), ASKED)].append(
                s.end
            )
    return {name: _count(moments, at) for name, moments in ends.items()}


# --- in words -----------------------------------------------------------------------------------


def _told(about: dict[str, Any], drawn: dict[str, Any]) -> str:
    """What an agent reads, and the feed's line."""
    zone = " UTC" if about["zoned"] else ", by the clock of who wrote it"

    def when(at: float, how: str = "%Y-%m-%d %H:%M:%S") -> str:
        return f"{datetime.fromtimestamp(at, UTC):{how}}"

    lines = [f"From {when(about['first'])} to {when(about['last'])}{zone}."]
    if about["online"] is not None:
        lines.append(
            f"Sessions online at the end: {about['online']}; the most at once: {about['peak']}; "
            f"ended: {about['ended']}."
        )
    if worst := about["worst"]:
        place = worst["place"] or (f"{worst['places']} places" if worst["places"] > 1 else "")
        lines.append(
            f"Worst moment: at {when(worst['at'], '%H:%M:%S')}, {worst['lost']} sessions ended "
            f"together, of {worst['of']} online{f' on {place}' if place else ''} "
            f"({worst['cause'] or 'no cause given'}); {worst['back']} came back."
        )
    if about["unanswered"]:
        lines.append(f"RADIUS did not answer {about['unanswered']} requests.")
    if about["refused"]:
        why = ", ".join(f"{many} {reason}" for reason, many in drawn["reasons"])
        lines.append(f"Refused: {about['refused']}{f' ({why})' if why else ''}.")
    if drawn["causes"]:
        causes = ", ".join(f"{cause} {many}" for cause, many in drawn["causes"])
        lines.append(f"Why sessions ended: {causes}.")
    if len(drawn["places"]) > 1:
        lines.append("  place: online now / most at once / ended")
        lines += [
            f"  {row['place']}: {row['online']} / {row['peak']} / {row['ended']}"
            for row in drawn["places"][:_TOLD]
        ]
        if (left := len(drawn["places"]) + drawn["more"] - _TOLD) > 0:
            lines.append(f"  … and {left} more")
    return "\n".join(lines)
