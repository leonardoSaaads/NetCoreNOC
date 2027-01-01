"""A case's files on its screen (ADRs #602-#604): the list, the viewer, attaching, a customer's
plugin that reads one, and the routine form that keeps one."""

from __future__ import annotations

from typing import Any

from test_case_evidence_dom import _lead
from test_noc_dom import _case_routes

import radiusfile
from netcorenoc.engine.noc import casefiles, playbook, radiusview
from netcorenoc.engine.noc.casefiles import Keep
from netcorenoc.store import Store

import domdriver
from domdriver import dom_test

LOG = casefiles.of("core1.log", b"up\n" * 500 + b"Gi0/1 down\n", Keep(mark=("Gi0/1", "error")))
KEPT = {
    "size": 1511,
    "created_at": 1.0,
    "removed_at": None,
    "removed_by": None,
    "may_remove": True,
    "post": 9,
}
FILES = [
    KEPT | {"id": 7, "kind": "text", "name": "core1.log", "about": LOG.about, "host": "10.0.0.1"},
    KEPT
    | {
        "id": 8,
        "kind": "data",
        "name": "core1.pcapng",
        "about": {"label": "Packet capture", "icon": "network", "sealed": True},
        "host": "",
        "author": "ana",
    },
    KEPT
    | {
        "id": 9,
        "kind": "text",
        "name": "old.conf",
        "about": {"label": "Configuration", "icon": "settings"},
        "host": "",
        "removed_at": 2.0,
        "removed_by": "bruno",
    },
]
READER = {
    "use": "capture-reader",
    "plugin": "Capture reader",
    "name": "read",
    "label": "Read a capture",
    "inputs": {
        "capture": {"about": "It", "required": True, "type": "file", "ends": ["pcapng", "mrt"]}
    },
}


def _page(first: int, lines: list[str], *, total: int = 501, after: int | None = None) -> Any:
    at = list(range(first, first + len(lines)))
    return {"total": total, "found": total, "at": at, "lines": lines, "next": after}


async def _routes(store: Store, **over: Any) -> tuple[dict[str, Any], str]:
    tables, sid = await _case_routes(store)
    mine, here = dict(tables["editor"]), f"/api/noc/cases/{sid}"
    mine[here]["json"] |= {"newest_post": 9, "running": [], "files": 2} | over
    mine[f"{here}/feed"]["json"]["posts"] = [
        {
            "id": 9,
            "kind": "event",
            "author": {"name": "netcorenoc", "kind": "system", "ref": "system", "role": ""},
            "visibility": "internal",
            "body": "Routine “Log”: `show logging`",
            "created_at": 1.0,
            "files": FILES,
        }
    ]
    mine[f"{here}/files"] = {"files": FILES}
    mine[f"{here}/plugins"] = {"actions": [READER, READER | {"name": "plain", "inputs": {}}]}
    text = f"{here}/files/7/text?first"
    mine[f"{text}=1&lines=400"] = _page(1, ["up"] * 400, after=401)
    mine[f"{text}=401&lines=400"] = _page(401, ["up"] * 100 + ["Gi0/1 down"])
    mine[f"{text}=1&lines=400&find=Gi0%2F1"] = _page(501, ["Gi0/1 down"]) | {"found": 1}
    mine[f"{text}=102&lines=400"] = _page(102, ["up"] * 399 + ["Gi0/1 down"])
    mine[f"{text}=489&lines=400"] = _page(489, ["up"] * 12 + ["Gi0/1 down"])
    return mine, here


def said(words: str) -> str:
    """The console writes a range of lines with an en dash."""
    return words.replace("-", "\N{EN DASH}")


def _run(routes: dict[str, Any], here: str, *steps: list[Any]) -> dict[str, Any]:
    at = here.replace("/api/noc", "#")
    return domdriver.run_scenario("plugins", {"routes": routes, "at": at, "steps": list(steps)})


@dom_test
async def test_the_feed_says_what_a_file_is_and_a_press_opens_it(store: Store) -> None:
    routes, here = await _routes(store)
    ran = _run(
        routes,
        here,
        ["see", "feed"],
        ["press", "core1.log"],
        ["see", "open"],
        ["press", "Show more"],
        ["see", "more"],
    )
    ran |= _run(
        routes,
        here,
        ["press", "Gi0/1 1"],
        ["see", "found"],
        ["press", "Line 501: show what is around it"],
        ["see", "around"],
        ["press", "From the first line"],
        ["press", "Last lines"],
        ["see", "end"],
    )
    feed = ran["feed"]["screen"]
    assert "core1.log Log · 501 lines · 1 KB" in feed and "Gi0/1 1" in feed
    assert "error 0" not in feed, "what was not found is not news"
    assert "old.conf taken out by bruno" in feed
    opened = ran["open"]["screen"]
    assert "from 10.0.0.1" in opened and said("Lines 1-400 of 501") in opened
    assert said("Lines 1-501 of 501") in ran["more"]["screen"]
    assert "1 line of 501" in ran["found"]["screen"] and "Show more" not in ran["found"]["buttons"]
    assert said("Lines 489-501 of 501") in ran["around"]["screen"]
    assert "From the first line" in ran["around"]["buttons"]
    assert said("Lines 102-501 of 501") in ran["end"]["screen"]
    assert "Last lines" not in ran["end"]["buttons"]


@dom_test
async def test_a_concentrators_file_is_drawn_in_the_feed_and_read_by_port(store: Store) -> None:
    """ADR #621: what fell, how much of it came back and why, before the file is opened."""
    routes, here = await _routes(store)
    evening = casefiles.of("detail-20260101", radiusfile.detail().encode())
    file = KEPT | {"id": 7, "kind": "text", "name": "detail-20260101", "about": evening.about}
    for post in routes[f"{here}/feed"]["json"]["posts"]:
        post["files"] = [file]
    routes[f"{here}/files"] = {"files": [file]}
    routes[f"{here}/files/7/sessions"] = radiusview.sessions(casefiles.readable(evening.data))
    ran = _run(routes, here, ["see", "feed"], ["press", "detail-20260101"], ["see", "open"])
    feed = ran["feed"]["screen"]
    assert "00:10:00 4 of 4 fell on pon2" in feed and "Lost-Carrier 3 came back" in feed
    for words in (
        "Online at the end 11",
        "Ended by",
        "As a table",
        "The line 4",
        "Most at once 13",
    ):
        assert words in feed, words
    assert "Picture" in ran["feed"]["buttons"] and "user1" not in feed
    opened = ran["open"]["screen"]
    assert "Sessions" in ran["open"]["buttons"] and "File" in ran["open"]["buttons"]
    assert "pon1" in opened and "Worst moment" in opened


@dom_test
async def test_what_changed_says_added_and_removed_in_words_too(store: Store) -> None:
    routes, here = await _routes(store)
    rows = [
        {"kind": "same", "at": 1, "line": "interface Gi0/1"},
        {"kind": "gone", "at": 2, "line": " description A"},
        {"kind": "new", "at": 2, "line": " description B"},
        {"kind": "skip", "at": 0, "line": ""},
    ]
    before = {"id": 3, "case": 4, "at": 1.0}
    told = {"before": before, "new": 1, "gone": 1, "more": False}
    routes[f"{here}/files/7/changes"] = told | {"rows": rows}
    steps = [["press", "core1.log"], ["press", "What changed"], ["see", "it"]]
    screen = _run(routes, here, *steps)["it"]["screen"]
    assert "+1" in screen and f"1 since case #{before['case']}" in screen
    assert "added: description B" in screen and "removed: description A" in screen
    routes[f"{here}/files/7/changes"] = {"before": None}
    screen = _run(routes, here, *steps)["it"]["screen"]
    assert "Nothing to compare yet: it is the first of this name from 10.0.0.1." in screen


@dom_test
async def test_the_list_says_where_each_came_from_and_a_customers_plugin_reads_one(
    store: Store,
) -> None:
    routes, here = await _routes(store)
    answer = {"ok": True, "detail": "done", "output": {"text": "BGP closed by 10.0.0.2"}}
    routes[f"POST {here}/plugins"] = answer
    ran = _run(
        routes,
        here,
        ["press", "Files (2)"],
        ["see", "list"],
        ["press", "core1.pcapng"],
        ["see", "open"],
        ["press", "Read a capture"],
        ["see", "read"],
    )
    screen = ran["list"]["screen"]
    assert "10.0.0.1" in screen and "Packet capture · 1 KB" in screen and "ana" in screen
    opened = ran["open"]
    assert "Passwords inside it are not hidden" in opened["screen"]
    assert "What changed" not in opened["buttons"], "a capture is not compared"
    assert opened["buttons"].count("Read a capture") == 1, "only what takes a file is offered"
    of_a_log = _run(routes, here, ["press", "core1.log"], ["see", "it"])["it"]["buttons"]
    assert "Read a capture" not in of_a_log, "nor what reads another kind"
    sent = {"use": "capture-reader", "action": "read", "inputs": {"capture": "8"}}
    assert ran["posts"] == [{"path": f"{here}/plugins", "body": sent}]
    assert "BGP closed by 10.0.0.2" in ran["read"]["screen"]


@dom_test
async def test_files_are_dropped_on_the_post_and_go_under_it(store: Store) -> None:
    routes, here = await _routes(store, actions=["post"])
    routes[f"POST {here}/feed"] = {"id": 12, "requeued": False, "mentioned": None}
    for name, status in (("a.log", 200), ("b.exe", 400)):
        said = {"name": name} if status == 200 else {"detail": "a program is not kept in a case"}
        one = f"POST {here}/files?name={name}&post=12"
        routes[one] = {"status": status, "json": said}
    dropped = [
        {"name": "a.log", "size": 2048},
        {"name": "b.exe", "size": 10},
        {"name": "c.bin", "size": 13 * 1024 * 1024},
    ]
    ran = _run(
        routes,
        here,
        ["drop", ".feed-compose", dropped],
        ["see", "chosen"],
        ["submit", ".feed-compose"],
        ["see", "after"],
    )
    chosen = ran["chosen"]["screen"]
    assert "a.log 2 KB" in chosen and "c.bin is larger than 12 MB." in chosen
    paths = [p["path"] for p in ran["posts"]]
    assert paths == [
        f"{here}/feed",
        f"{here}/files?name=a.log&post=12",
        f"{here}/files?name=b.exe&post=12",
    ]
    assert ran["posts"][0]["body"]["body"] == "Attached:", "files with no words are a post too"
    assert "b.exe was not attached: a program is not kept in a case" in ran["after"]["screen"]


@dom_test
async def test_taking_one_out_says_what_goes_before_it_does(store: Store) -> None:
    routes, here = await _routes(store)
    routes[f"POST {here}/files/7/remove"] = {"id": 7, "removed": True}
    ran = _run(
        routes,
        here,
        ["press", "Files (2)"],
        ["press", "core1.log"],
        ["press", "Take it out…"],
        ["see", "asked"],
        ["press", "Take it out"],
        ["see", "done"],
    )
    asked = ran["asked"]["screen"]
    assert "This cannot be undone." in asked and "keeps its name and who took it out" in asked
    assert [p["path"] for p in ran["posts"]] == [f"{here}/files/7/remove"]
    assert "Download" not in ran["done"]["buttons"], "the viewer closed"
    routes[here]["json"]["frozen"] = True
    closed = _run(routes, here, ["press", "Files (2)"], ["press", "core1.log"], ["see", "x"])
    assert "or drop files here" not in closed["x"]["screen"]
    assert "Take it out…" not in closed["x"]["buttons"], "a closed case is a record"
    assert "kept as it was" in closed["x"]["screen"]
    routes[here]["json"]["erased_at"] = 5.0  # ADR #611: past what its customer keeps
    erased = _run(routes, here, ["see", "x"])["x"]["screen"]
    assert "kept as it was" not in erased and "Show the case's history" not in erased


@dom_test
async def test_the_form_keeps_an_answer_as_a_file_and_reads_it_back(store: Store) -> None:
    routes = await _lead(store)
    steps = [["press", "New routine"], ["press", "Log and configuration"], ["press", "Check"]]
    params = {"routes": routes, "at": "#/routines", "steps": steps}
    document = domdriver.run_scenario("plugins", params)["posts"][-1]["body"]["document"]
    playbook.validate(document)  # raises when it is not one
    kept = {"as": "{ip}.log", "mark": ["{interface}", "error"]}
    assert document["steps"]["step_1"]["keep"] == kept
    assert _again(routes, document) == document
    document["steps"]["step_1"]["do"] = {"fetch": {"path": "/var/log/messages"}}
    assert _again(routes, document) == document
    document["steps"]["step_1"]["keep"]["mark"] = ["a, b"]
    assert _again(routes, document) is None, "what the form would change goes to the JSON editor"


def _again(routes: dict[str, Any], document: dict[str, Any]) -> Any:
    """A stored routine read into the form and written back; None when the form cannot draw it."""
    params = {"routes": routes, "module": "app/views/noc/routines/routinedoc.js"}
    stored = {"document": document, "customer_id": None, "tier": 1}
    call = {"it": {"fn": "fromRoutine", "args": [stored]}}
    state = domdriver.run_scenario("moduleCalls", params | {"calls": call})["out"]["it"]
    if state is None:
        return None
    call = {"it": {"fn": "compile", "args": [state]}}
    return domdriver.run_scenario("moduleCalls", params | {"calls": call})["out"]["it"]
