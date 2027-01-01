"""The lines of *Where it runs* (ADR #592): each can be followed from its box to the next.

`availroutes.js` is pure — rectangles in, paths out — so these hand it the columns a deployment
draws and read the points. What is asserted is what made the old picture unreadable: a line through
a box, two lines on top of each other, two arriving at the same point.
"""

from __future__ import annotations

import itertools
import re
from typing import Any

import domdriver
from domdriver import dom_test

MODULE = "app/views/admin/settings/availroutes.js"
Point = tuple[float, float]


def _box(left: float, top: float, width: float = 160, height: float = 60) -> dict[str, float]:
    return {
        "left": left,
        "top": top,
        "right": left + width,
        "bottom": top + height,
        "width": width,
        "height": height,
    }


#: Two that send, three appliance pods, three databases: the columns of a cluster.
COLUMNS = {"send": 0.0, "app": 260.0, "db": 520.0}
SEND = [_box(COLUMNS["send"], y) for y in (40, 160)]
APP = [_box(COLUMNS["app"], y) for y in (0, 100, 200)]
DB = [_box(COLUMNS["db"], y) for y in (0, 100, 200)]


def _line(
    names: tuple[str, str], kind: str, a: dict[str, float], b: dict[str, float], **more: Any
) -> dict[str, Any]:
    gap = [a["right"], b["left"]] if b["left"] > a["right"] else [a["right"], a["right"] + 60]
    return {"from": names[0], "to": names[1], "kind": kind, "a": a, "b": b, "gap": gap, **more}


CLUSTER = [
    _line(("brokers", "app-0"), "traps", SEND[0], APP[0]),
    _line(("monitor", "app-0"), "checks", SEND[1], APP[0]),
    _line(("app-0", "db-0"), "writes", APP[0], DB[0]),
    _line(("app-1", "db-0"), "writes", APP[1], DB[0]),
    _line(("app-2", "db-0"), "writes", APP[2], DB[0]),
    _line(("db-0", "db-1"), "streams", DB[0], DB[1], back=True),
    _line(("db-0", "db-2"), "streams", DB[0], DB[2], back=True),
]


def _routes(
    lines: list[dict[str, Any]], heads: list[dict[str, float]] | None = None
) -> list[dict[str, Any]]:
    result = domdriver.run_scenario(
        "moduleCalls",
        {
            "routes": {},
            "module": MODULE,
            "calls": {"drawn": {"fn": "routes", "args": [lines, heads or []]}},
        },
    )
    drawn: list[dict[str, Any]] = result["out"]["drawn"]
    return drawn


def _points(d: str) -> list[Point]:
    """The corners of a path: where it starts, each curve's control point, where it ends."""
    numbers = re.findall(r"([MLQ])([^MLQ]*)", d)
    pairs = [(op, [float(n) for n in body.split()]) for op, body in numbers]
    corners = [(p[0], p[1]) for op, p in pairs if op == "Q"]
    return [(pairs[0][1][0], pairs[0][1][1]), *corners, (pairs[-1][1][0], pairs[-1][1][1])]


def _segments(d: str) -> list[tuple[Point, Point]]:
    return list(itertools.pairwise(_points(d)))


@dom_test
async def test_no_line_crosses_a_box_and_every_turn_is_square() -> None:
    boxes = [*SEND, *APP, *DB]
    for line, drawn in zip(CLUSTER, _routes(CLUSTER), strict=True):
        for (x0, y0), (x1, y1) in _segments(drawn["d"]):
            assert x0 == x1 or y0 == y1, (line["from"], line["to"], drawn["d"])
            for box in boxes:
                inside_x = max(min(x0, x1), box["left"]) < min(max(x0, x1), box["right"])
                inside_y = max(min(y0, y1), box["top"]) < min(max(y0, y1), box["bottom"])
                level = y0 == y1 and box["top"] < y0 < box["bottom"] and inside_x
                upright = x0 == x1 and box["left"] < x0 < box["right"] and inside_y
                assert not level and not upright, (line["from"], line["to"], box)


@dom_test
async def test_two_lines_never_lie_on_each_other_unless_they_are_one_trunk() -> None:
    drawn = _routes(CLUSTER)
    for (a, da), (b, db) in itertools.combinations(zip(CLUSTER, drawn, strict=True), 2):
        if a["from"] == b["from"] and a["kind"] == b["kind"]:
            continue  # one line that branches
        for (p, q), (r, s) in itertools.product(_segments(da["d"]), _segments(db["d"])):
            for along, across in ((0, 1), (1, 0)):
                if p[across] == q[across] == r[across] == s[across]:
                    shared = min(max(p[along], q[along]), max(r[along], s[along])) - max(
                        min(p[along], q[along]), min(r[along], s[along])
                    )
                    assert shared <= 0, (a["from"], a["to"], b["from"], b["to"])


@dom_test
async def test_lines_arrive_apart_and_a_trunk_says_its_word_once() -> None:
    drawn = _routes(CLUSTER)
    arrivals: dict[str, list[float]] = {}
    for line, path in zip(CLUSTER, drawn, strict=True):
        arrivals.setdefault(line["to"], []).append(_points(path["d"])[-1][1])
    assert len(arrivals["db-0"]) == 3
    for heights in arrivals.values():
        ordered = sorted(heights)
        assert all(b - a >= 10 for a, b in itertools.pairwise(ordered)), arrivals
    words = [
        (line["from"], line["kind"]) for line, p in zip(CLUSTER, drawn, strict=True) if p["word"]
    ]
    assert len(words) == len(set(words)) == 6, words


@dom_test
async def test_boxes_that_stand_level_are_joined_by_a_straight_line() -> None:
    one = _line(("app", "db"), "writes", _box(260, 100), _box(520, 96))
    [path] = _routes([one])
    assert len(_points(path["d"])) == 2 and "Q" not in path["d"], path


@dom_test
async def test_a_trunks_word_is_not_written_over_a_nodes_name() -> None:
    """Seen on k3s (ADR #623): `writes` stood on the version of a server whose name reached the
    gap between the columns. A name that stops short of the line moves nothing."""
    line = [_line(("app-1", "db-0"), "writes", APP[2], DB[0])]
    (alone,) = _routes(line)
    over = _box(260, alone["y"] - 20, 220, 32)
    (moved,) = _routes(line, [over])
    assert moved["y"] - 4 < over["top"] or moved["y"] - 4 > over["bottom"]
    assert (moved["x"], moved["d"]) == (alone["x"], alone["d"])
    assert _routes(line, [_box(260, alone["y"] - 20, 120, 32)]) == [alone]
