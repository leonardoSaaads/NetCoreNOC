"""One evening of a concentrator, as each open-source one writes it, for the tests that read it.

Written here from one list of sessions, in the words of accel-ppp's log (VyOS has the same one in
the system log) and of FreeRADIUS's `detail`, `radacct` and `radius.log`, so that no customer's
file is in the repository. Three ports of four subscribers; `pon2` loses all of its own together,
ten minutes in, and three come back.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

START = 1_767_225_600  # 2026-01-01 00:00:00 UTC
CUT, BACK, END = START + 600, START + 660, START + 900
PORTS, EACH = ("pon1", "pon2", "pon3"), 4
SECRET = "0xf3e9970064977fafbf893fa1600fade6"
NAS = "BNG-01"

#: (session, subscriber, port, started, ended or 0, why it ended)
Row = tuple[str, str, str, int, int, str]


def sessions() -> list[Row]:
    rows: list[Row] = []
    for p, port in enumerate(PORTS):
        for n in range(EACH):
            ended = CUT + n if port == "pon2" else 0
            why = "Lost-Carrier" if ended else ""
            rows.append((f"s{p}{n}", f"user{p}{n}", port, START + n, ended, why))
    rows += [(f"b{n}", f"user1{n}", "pon2", BACK + n, 0, "") for n in range(EACH - 1)]
    rows.append(("s99", "user99", "pon3", START + 100, START + 300, "User-Request"))
    return rows


def _station(user: str) -> str:
    return f"02:00:00:00:00:{user[-2:]}"


def _records() -> Iterator[tuple[int, str, dict[str, str]]]:
    """Every start, update and stop, in the order they happened."""
    out: list[tuple[int, str, dict[str, str]]] = []
    for sid, user, port, began, ended, why in sessions():
        said = {
            "User-Name": user,
            "NAS-Identifier": NAS,
            "NAS-Port-Id": f"ppp{sid}",
            "Calling-Station-Id": _station(user),
            "Called-Station-Id": f"{port}:0a:00:00:00:00:01",
            "Acct-Session-Id": sid,
        }
        out.append((began, "Start", said))
        out += [
            (at, "Interim-Update", said | {"Acct-Session-Time": str(at - began)})
            for at in range(began + 60, ended or END + 1, 60)
        ]
        if ended:
            last = {"Acct-Session-Time": str(ended - began), "Acct-Terminate-Cause": why}
            out.append((ended, "Stop", said | last))
    yield from sorted(out, key=lambda r: (r[0], r[1] == "Start", r[2]["Acct-Session-Id"]))


def _at(moment: int, how: str) -> str:
    return f"{datetime.fromtimestamp(moment, UTC):{how}}"


def detail() -> str:
    """FreeRADIUS, `radacct/<concentrator>/detail-…`."""
    out = []
    for at, kind, said in _records():
        out.append(_at(at, "%a %b %e %H:%M:%S %Y"))
        words = said | {"Acct-Status-Type": kind, "Timestamp": str(at)}
        bare = ("Acct-Status-Type", "Timestamp", "Acct-Session-Time", "Acct-Terminate-Cause")
        out += [f"\t{k} = {v}" if k in bare else f'\t{k} = "{v}"' for k, v in words.items()]
        out.append("")
    return "\n".join(out)


def radacct(mark: str = ",") -> str:
    """FreeRADIUS, its `radacct` table as a database's client writes it."""
    names = "radacctid acctsessionid username nasipaddress nasportid acctstarttime acctupdatetime"
    names += " acctstoptime acctinterval calledstationid callingstationid acctterminatecause"
    out = [mark.join(names.split())]
    for n, (sid, user, port, began, ended, why) in enumerate(sessions(), 1):
        stamps = [_at(t, "%Y-%m-%d %H:%M:%S") if t else "" for t in (began, ended or END, ended)]
        cells = [str(n), sid, user, "10.255.0.1", f"ppp{sid}", *stamps, "60"]
        out.append(mark.join([*cells, f"{port}:0a:00:00:00:00:01", _station(user), why]))
    return "\n".join(out) + "\n"


def accel(syslog: bool = False) -> str:
    """accel-ppp's own log, or the system log that VyOS keeps it in."""
    out = []

    def line(at: int, what: str, level: str = "info") -> None:
        if syslog:
            out.append(f"{_at(at, '%b %e %H:%M:%S')} vyos accel-pppoe[812]: {what}")
        else:
            out.append(f"[{_at(at, '%Y-%m-%d %H:%M:%S')}]: {level:>5}: {what}")

    for at, kind, said in _records():
        name, user = said["NAS-Port-Id"], said["User-Name"]
        if kind == "Start":
            asked = f'<User-Name "{user}"> <User-Password {SECRET}>'
            line(at, f"{name}: send [RADIUS(1) Access-Request id=1 {asked}]")
            line(at, f"{name}: {user}: authentication succeeded")
        pairs = " ".join(
            f"<{k} {v}>" if k.endswith("-Time") or k.endswith("-Cause") else f'<{k} "{v}">'
            for k, v in said.items()
        )
        line(
            at,
            f"{name}: send [RADIUS(1) Accounting-Request id=1 <Acct-Status-Type {kind}> {pairs}]",
        )
    line(END - 5, "ppp9: user77: authentication failed")
    line(END - 4, "ppp8: radius: server(1) not responding", "warn")
    line(END - 3, "ppp8: user78: authentication failed")  # of the one nobody answered
    return "\n".join(out) + "\n"


def logins() -> str:
    """FreeRADIUS, `radius.log` with `auth = yes`."""
    stamp = _at(START, "%a %b %e %H:%M:%S %Y")
    out = [f"{stamp} : Info: Ready to process requests"]
    for n in range(4):
        at = _at(START + 60 * n, "%a %b %e %H:%M:%S %Y")
        out.append(f"{at} : Auth: ({n}) Login OK: [user{n}] (from client bng port {n} cli 02:00)")
    at = _at(START + 300, "%a %b %e %H:%M:%S %Y")
    why = 'pap: Cleartext password does not match "known good" password'
    out.append(
        f"{at} : Auth: (9) Login incorrect ({why}): [user9/{SECRET}] (from client bng port 9)"
    )
    return "\n".join(out) + "\n"
