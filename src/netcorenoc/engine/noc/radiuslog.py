"""The files a broadband concentrator and its RADIUS server write, read as sessions (ADR #621).

Four ways of saying the same thing, each as its program writes it:

* **`detail`** — FreeRADIUS, one accounting request after another, an attribute a line;
* **`radacct`** — its table, exported: commas, tabs, or what `psql` and `mysql` print;
* **accel-ppp's log** — the same requests in one line each, with who was let in, who was refused and
  the moments RADIUS did not answer: its own file, or the system's, which is where VyOS has it;
* **`radius.log`** — FreeRADIUS again: who was let in and who was not.

Each becomes :class:`Session` and the moments of the rest. A session is known from its start, or
from how long it says it has lasted: a file that begins at noon still has the ones of the morning.
One that stops being heard of, in a network that does report, ended without a word: that is what a
concentrator that lost its power looks like. So did one whose subscriber began another from the same
equipment: RADIUS was away when it stopped, and to count both would be to count one twice.

**The text is the equipment's**, so nothing in it is believed: a line that says nothing known is
passed over, a moment past this century is none, every count has a ceiling, and each line is read
once.

Pure.
"""

from __future__ import annotations

import csv
import re
import time
from calendar import timegm
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from statistics import median

__all__ = ["SILENT", "Log", "Session", "read"]

#: What is looked at to know a file by; a ceiling on what is kept of it.
_HEAD = 65536
_MAX_SESSIONS, _MAX_MOMENTS = 200_000, 500_000
#: The cause of a session that was reported on and then was not.
SILENT = "No stop received"

_DETAIL = re.compile(r"^[ \t]+Acct-Status-Type = ", re.MULTILINE)
_ACCEL = re.compile(
    r"\[RADIUS(?:\(\d+\))? Accounting-Request |\bradius: server\(\d+\) not responding"
)
#: Its own file's line, or the system log's, with the interface it speaks of when it names one.
_ACCEL_TIME = re.compile(
    r"(?:\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)[.\d]*\]: +\w+: |"
    r"([A-Z][a-z]{2} [ \d]\d \d\d:\d\d:\d\d|\d{4}-\d\d-\d\dT[\d:.]{8,20}(?:Z|[+-][\d:]{4,5})?) "
    r"\S+ accel\S*: )(?:(?!radius:)(\S+): )?"
)
_ACCEL_ATTR = re.compile(r'<([A-Za-z][\w-]{1,60}) (?:"([^">]*)"|([^>]*))>')
_LOGIN = re.compile(r"Auth: (?:\(\d+\) )?Login (OK|incorrect)(?: \(([^\n]{0,300}?)\))?: \[")
_ATTR = re.compile(r'[ \t]+([A-Za-z][\w-]{1,60}) [+:]?= (?:"([^"]*)"|(\S.*))')
_STAMP = "%a %b %d %H:%M:%S %Y"
#: Past this, a number is no moment: the year 2100.
_LATEST = 4_102_444_800.0
_NOTHING = frozenset({"", "null", "\\n", "0000-00-00 00:00:00"})


@dataclass(slots=True)
class Session:
    user: str
    #: The subscriber's own equipment, by its address.
    station: str
    nas: str
    #: Where it came in, as each attribute says it: the line's own circuit, the port, the station.
    places: tuple[str, str, str]
    start: float
    #: The last that was heard of it, and the last before its end was.
    seen: float
    heard: float
    end: float | None = None
    cause: str = ""


@dataclass
class Log:
    sessions: list[Session] = field(default_factory=list)
    accepted: list[float] = field(default_factory=list)
    #: When somebody was refused, and why, as the server says it.
    refused: list[tuple[float, str]] = field(default_factory=list)
    #: When RADIUS did not answer.
    unanswered: list[float] = field(default_factory=list)
    #: How often a session is reported on, when it is.
    every: float = 0.0
    #: Whether its times are moments in the world; else the clock of who wrote it, zone unknown.
    zoned: bool = True
    first: float = 0.0
    last: float = 0.0
    now: float = 0.0


def _table(head: str) -> bool:
    top = head[:4096].lower()
    return "acctsessionid" in top and "acctstarttime" in top


def _reader(text: str) -> Callable[[str, Log], None] | None:
    head = text[:_HEAD]
    if _DETAIL.search(head):
        return _detail
    if _table(head):
        return _radacct
    if _ACCEL.search(head):
        return _accel
    return _logins if _LOGIN.search(head) else None


def read(text: str, now: float | None = None) -> Log:
    """What the file says; an empty :class:`Log` for one that says nothing that can be read.
    ``now`` gives the system log's lines the year they leave out."""
    log = Log(now=time.time() if now is None else now)
    reader = _reader(text)
    if reader is None:
        return log
    reader(text, log)
    moments = [*log.accepted, *(at for at, _why in log.refused), *log.unanswered]
    moments += (s.seen for s in log.sessions)
    if moments:
        log.last = max(moments)
        log.first = min([log.first or _LATEST, *moments, *(s.start for s in log.sessions)])
    return log


# --- the four ways -----------------------------------------------------------------------------


def _detail(text: str, log: Log) -> None:
    def records() -> Iterator[tuple[float, dict[str, str]]]:
        header = ""
        said: dict[str, str] = {}
        for line in text.splitlines():
            if found := _ATTR.match(line):
                said.setdefault(found[1], found[2] if found[2] is not None else found[3])
                continue
            if said and (not line.strip() or not line[0].isspace()):
                yield _moment(header, said, log), said
                said = {}
            header = line if line.strip() else header
        if said:
            yield _moment(header, said, log), said

    _accounting(records(), log)


def _moment(header: str, said: dict[str, str], log: Log) -> float:
    """When it happened: the server's own count of seconds, what the concentrator says, or the
    line the record begins with, which has no zone."""
    late = _number(said.get("Acct-Delay-Time"))
    at = _number(said.get("Timestamp")) or _when(said.get("Event-Timestamp", ""), log)
    return (at or _when(header, log) or 0.0) - min(late, 86400.0)


def _accel(text: str, log: Log) -> None:
    #: The interfaces whose request nobody answered: what fails next on them is not a refusal.
    alone: set[str] = set()

    def records() -> Iterator[tuple[float, dict[str, str]]]:
        for line in text.splitlines():
            head = _ACCEL_TIME.match(line)
            if head is None or (at := _when(head[1] or head[2], log)) is None:
                continue
            # The system log has the user beside the interface: `ppp0:maria: `.
            what, where = line[head.end() :], (head[3] or "").partition(":")[0]
            if "Accounting-Request" in what[:60]:
                if what.startswith("send"):
                    yield at, {a: b or c for a, b, c in _ACCEL_ATTR.findall(what)}
            elif len(log.accepted) + len(log.refused) + len(log.unanswered) >= _MAX_MOMENTS:
                continue
            elif what.startswith("radius: server(") and "not responding" in what:
                log.unanswered.append(at)
                alone.add(where)
            # Each is written twice: with the interface, which is the one read, and without it.
            elif what.endswith(": authentication succeeded"):
                log.accepted.append(at)
            elif what.endswith(": authentication failed"):
                if where not in alone:
                    log.refused.append((at, ""))
                alone.discard(where)

    _accounting(records(), log)


def _logins(text: str, log: Log) -> None:
    for line in text.splitlines():
        found = _LOGIN.search(line)
        if found is None or len(log.refused) + len(log.accepted) >= _MAX_MOMENTS:
            continue
        at = _when(line[:24], log)
        if at is None:
            continue
        if found[1] == "OK":
            log.accepted.append(at)
        else:
            log.refused.append((at, (found[2] or "").split(":")[0].strip()[:120]))


def _radacct(text: str, log: Log) -> None:
    lines = (line for line in text.splitlines() if line.strip(" +-|\t"))
    first = next((line for line in lines if "acctsessionid" in line.lower()), "")
    mark = max(",\t|;", key=first.count)
    names = [_plain(name).lower() for name in first.split(mark)]
    gaps: list[float] = []
    for cells in csv.reader(lines, delimiter=mark):
        if len(cells) != len(names) or len(log.sessions) >= _MAX_SESSIONS:
            continue
        row = {name: _plain(cell) for name, cell in zip(names, cells, strict=True)}
        start = _when(row.get("acctstarttime", ""), log)
        if start is None:
            continue
        end = _when(row.get("acctstoptime", ""), log)
        heard = _when(row.get("acctupdatetime", ""), log) or start
        if every := _number(row.get("acctinterval")):
            gaps.append(every)
        log.sessions.append(
            Session(
                row.get("username", "")[:120],
                row.get("callingstationid", "").lower(),
                row.get("nasidentifier", "") or row.get("nasipaddress", ""),
                (
                    row.get("circuitid", ""),
                    row.get("nasportid", ""),
                    row.get("calledstationid", ""),
                ),
                start,
                max(start, end or heard),
                max(start, heard),
                end if end is None else max(start, end),
                "" if end is None else row.get("acctterminatecause", "")[:60],
            )
        )
    _unheard(log, gaps)


# --- what they share ---------------------------------------------------------------------------


def _accounting(records: Iterable[tuple[float, dict[str, str]]], log: Log) -> None:
    """Sessions from their starts, updates and stops, in whatever order those came."""
    known: dict[str, Session] = {}
    gaps: list[float] = []
    for at, said in records:
        kind = said.get("Acct-Status-Type", "")
        nas = said.get("NAS-Identifier") or said.get("NAS-IP-Address", "")
        if at <= 0 or not kind:
            continue
        log.first = min(log.first or at, at)
        if kind in ("Accounting-On", "Accounting-Off"):
            for s in known.values():
                if s.nas == nas and s.end is None and s.start < at:
                    s.end, s.seen, s.cause = at, at, "NAS-Reboot"
            continue
        key = f"{nas} {said.get('Acct-Session-Id', '')}"
        session = known.get(key)
        if session is None:
            if len(known) >= _MAX_SESSIONS:
                continue
            began = max(1.0, at - _number(said.get("Acct-Session-Time")))
            known[key] = session = Session(
                said.get("User-Name", "")[:120],
                said.get("Calling-Station-Id", "").lower(),
                nas,
                (
                    said.get("ADSL-Agent-Circuit-Id") or said.get("Agent-Circuit-Id", ""),
                    said.get("NAS-Port-Id", ""),
                    said.get("Called-Station-Id", ""),
                ),
                began,
                at,
                at,
            )
        elif kind in ("Interim-Update", "Alive") and len(gaps) < 10_000 and at > session.seen:
            gaps.append(at - session.seen)
        session.seen = max(session.seen, at)
        if kind != "Stop":
            session.heard = max(session.heard, at)
        else:
            session.end, session.cause = (
                max(session.start, at),
                said.get("Acct-Terminate-Cause", ""),
            )
    log.sessions = list(known.values())
    _unheard(log, gaps)


def _unheard(log: Log, gaps: list[float]) -> None:
    """End the sessions nobody spoke of again, where the concentrator does speak of them, and the
    ones whose subscriber is on another."""
    latest: dict[tuple[str, str, str], Session] = {}
    for s in sorted(log.sessions, key=lambda s: s.start):
        if s.user and s.station:
            who = (s.nas, s.user, s.station)
            old, latest[who] = latest.get(who), s
            if old is not None and (old.end is None or old.end > s.start):
                old.end, old.cause = min(old.heard, s.start), old.cause or SILENT
    if not log.sessions or len(gaps) < len(log.sessions) / 2:
        return
    log.every = median(gaps)
    last = max(s.seen for s in log.sessions)
    for s in log.sessions:
        if s.end is None and last - s.seen > 3 * max(log.every, 60.0):
            s.end, s.cause = s.seen, SILENT


def _plain(cell: str) -> str:
    return cell.strip().strip('"').strip()


def _number(text: str | None) -> float:
    try:
        value = float(text or 0)
    except ValueError:
        return 0.0
    return value if 0 < value < _LATEST else 0.0


def _when(text: str, log: Log) -> float | None:
    """A moment from the ways these files write one; its zone is noted when it has none."""
    text = text.strip()
    if text.lower() in _NOTHING:
        return None
    if text.isdecimal():
        return _number(text) or None
    zone = text.endswith(" UTC")
    try:
        if zone:
            at = datetime.strptime(text, "%b %d %Y %H:%M:%S UTC")
        elif text[:1].isdigit():
            at = datetime.fromisoformat(text)
        elif text[4:7].isalpha():
            at = datetime.strptime(text[:24], _STAMP)
        else:
            year = datetime.fromtimestamp(log.now, UTC).year
            at = datetime.strptime(f"{year} {text}", "%Y %b %d %H:%M:%S")
            if timegm(at.timetuple()) > log.now + 86400:
                at = at.replace(year=year - 1)
    except ValueError:
        return None
    if at.tzinfo is None and not zone:
        log.zoned = False
    return _number(str(timegm(at.utctimetuple()))) or None
