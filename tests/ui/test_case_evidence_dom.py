"""What a check brought to a case, on its screen (ADRs #594, #595, #596): the numbers against their
limits, the OTDR trace, Refresh, a routine run from the case, and the form that writes one."""

from __future__ import annotations

from typing import Any

from test_noc_dom import _case_routes

from netcorenoc.engine.noc import casefiles, playbook
from netcorenoc.store import Store
from sor import sor

import authutil
import domdriver
import uifixtures
from domdriver import dom_test

ANSWER = "Routine “Optics”: `show controllers optics`\n10.0.0.1 answered (its text, not "
OSNR = {
    "name": "osnr",
    "label": "OSNR",
    "value": 18.2,
    "unit": "dB",
    "low": 24.0,
    "high": None,
    "host": "10.0.0.1",
    "state": "low",
    "taken_at": 1.0,
}
BER = OSNR | {
    "name": "ber",
    "label": "Pre-FEC BER",
    "value": 8.78e-4,
    "unit": "",
    "low": None,
    "high": 0.01,
    "state": "ok",
}
TRACE = casefiles.of("line.sor", sor())
FILES = [
    {"id": 4, "kind": "otdr", "name": "line.sor", "size": 900, "about": TRACE.about},
    {
        "id": 5,
        "kind": "image",
        "name": "bay.png",
        "size": 90,
        "about": {"width": 40, "height": 30},
    },
]

Case = tuple[dict[str, dict[str, Any]], int]


def _with(case: Case, **over: Any) -> dict[str, Any]:
    """The case's routes for somebody who works it, with what a routine brought."""
    tables, sid = case
    mine = dict(tables["editor"])
    here = f"/api/noc/cases/{sid}"
    mine[here]["json"] |= {"newest_post": 9, "running": []} | over
    post = {
        "id": 9,
        "kind": "event",
        "author": {"name": "netcorenoc", "kind": "system", "ref": "system", "role": ""},
        "visibility": "internal",
        "body": f"{ANSWER}instructions):\nRX Power = -12.40 dBm",
        "created_at": 1.0,
        "files": FILES,
        "readings": [OSNR, BER],
    }
    mine[f"{here}/feed"]["json"]["posts"] = [post]
    mine[f"{here}/files/4/trace"] = casefiles.drawn(TRACE.data)
    moved = [[1.0, 25.0], [2.0, None], [3.0, 18.2]]
    mine[f"{here}/readings"] = {"readings": [OSNR | {"post": 9, "history": moved}]}
    return mine


def _run(routes: dict[str, Any], at: str, *steps: list[Any]) -> dict[str, Any]:
    return domdriver.run_scenario("plugins", {"routes": routes, "at": at, "steps": list(steps)})


@dom_test
async def test_a_case_shows_the_numbers_the_trace_and_the_picture(store: Store) -> None:
    case = await _case_routes(store)
    seen = _run(_with(case), f"#/cases/{case[1]}", ["see", "case"])["case"]
    screen = seen["screen"]
    assert "OSNR 18.2 dB below 24 dB" in screen, "a broken limit is said, not only coloured"
    assert "Pre-FEC BER 8.78E-4within limits" in screen.replace(" within", "within")
    assert "Measurements" in screen and "10.0.0.1" in screen
    end = casefiles.drawn(TRACE.data)["end_km"]
    assert f"Ends at {end:.2f} km" in screen and "End of fibre" in screen
    assert seen["pictures"] >= 1 and "bay.png" in screen
    assert "What it answered" in screen, "the device's own words are one press away"


@dom_test
async def test_refresh_reads_the_whole_case_and_leaves_a_form_open(store: Store) -> None:
    case = await _case_routes(store)
    sid = case[1]
    ran = _run(
        _with(case, actions=["resolve", "post"], status="in_progress"),
        f"#/cases/{sid}",
        ["press", "Resolve"],
        ["press", "Refresh this case"],
        ["tick", 5000],
        ["see", "after"],
    )
    for path in ("", "/feed", "/readings"):
        assert ran["reads"].count(f"/api/noc/cases/{sid}{path}") >= 2, path or "the case"
    assert ran["reads"].count(f"/api/noc/cases/{sid}/files/4/trace") == 1, "a file never changes"
    assert "Cause" in ran["after"]["screen"], "the form that was open is still open"


@dom_test
async def test_a_resolution_says_what_it_lacks_and_asks_nothing_of_a_quiet_situation(
    store: Store,
) -> None:
    """The form was filled in, then refused in the API's own names; and it asked whether alarms
    that had all cleared were clear."""
    case = await _case_routes(store)
    sid, own = case[1], "I checked the device"
    ways = ["resolve", "post"]
    opened = ["press", "Resolve"], ["see", "it"]
    seen = _run(_with(case, actions=ways, status="working"), f"#/cases/{sid}", *opened)["it"]
    assert "Complete the customer update first: Title, " in seen["screen"] and own in seen["screen"]
    over = {"status": "resolved", "severity": "critical", "name": "", "members": 1}
    done = _with(case, actions=ways, status="validate", situation=over, missing_to_resolve=[])
    seen = _run(done, f"#/cases/{sid}", *opened)["it"]
    assert "Complete the customer update" not in seen["screen"] and own not in seen["screen"]


@dom_test
async def test_a_routine_is_run_from_the_case_and_goes_on_by_itself(store: Store) -> None:
    case = await _case_routes(store)
    sid = case[1]
    routine = {
        "id": 3,
        "name": "OTDR trace",
        "description": "Measures the fibre.",
        "enabled": True,
        "contract": {"inputs": {"span_km": {"type": "number", "default": "80"}}, "results": []},
        "works_on": {"ip": "10.0.0.7", "interface": "Ots0/0/0/0"},
    }
    routes = _with(case, actions=["run", "post"])
    routes[f"/api/noc/playbooks?situation_id={sid}"] = {"playbooks": [routine]}
    routes["POST /api/noc/playbooks/3/run"] = {"run_id": 7, "routine": "OTDR trace"}
    running = {"id": 7, "name": "OTDR trace", "started_by": "ana", "started_at": 1.0}
    now = {"status": 200, "json": routes[f"/api/noc/cases/{sid}"]["json"] | {"running": [running]}}
    ran = _run(
        routes,
        f"#/cases/{sid}",
        ["press", "Run a routine"],
        ["see", "form"],
        ["type", "span km", "92"],
        ["answer", f"/api/noc/cases/{sid}", now],
        ["submit", ".feed-compose"],
        ["see", "after"],
    )
    assert "Measures the fibre." in ran["form"]["screen"]
    assert "On 10.0.0.7 · Ots0/0/0/0" in ran["form"]["screen"], "where, before it is pressed"
    asked = {"situation_id": sid, "wait": False, "inputs": {"span_km": "92"}}
    assert ran["posts"][-1] == {"path": "/api/noc/playbooks/3/run", "body": asked}
    assert "OTDR trace is running, asked by ana" in ran["after"]["screen"]
    without = _run(_with(case, actions=["post"]), f"#/cases/{sid}", ["see", "case"])
    assert "Run a routine" not in without["case"]["buttons"], "only who may run one is offered it"


async def _lead(store: Store) -> dict[str, Any]:
    _engine, _queue, app = await authutil.make_env(store)
    table = await uifixtures.capture(app, "admin")
    table["POST /api/noc/playbooks/check"] = {"valid": False, "error": "x", "draft_id": None}
    return table


@dom_test
async def test_the_optical_templates_write_routines_the_appliance_takes(store: Store) -> None:
    routes = await _lead(store)
    for title in ("Optical channel", "OTDR trace"):
        steps = [["press", "New routine"], ["press", title], ["press", "Check"], ["see", "form"]]
        ran = _run(routes, "#/routines", *steps)
        document = ran["posts"][-1]["body"]["document"]
        playbook.validate(document)  # raises when it is not one
        labels = [
            how["label"]
            for step in document["steps"].values()
            for how in (step.get("save") or {}).values()
            if "label" in how
        ]
        assert ("OSNR" in labels) == (title == "Optical channel")
        assert ("Fibre ends at" in labels) == (title == "OTDR trace")


@dom_test
async def test_a_template_keeps_the_customer_whose_page_it_is_chosen_on(store: Store) -> None:
    """Found in the lab: it went back to *Every customer*, and would have run for all of them."""
    routes = await _lead(store)
    steps = [["press", "New routine"], ["press", "OTDR trace"], ["press", "Check"], ["see", "form"]]
    ran = _run(routes, "#/customers/1/routines", *steps)
    assert ran["posts"][-1]["body"]["customer_id"] == 1


@dom_test
async def test_a_routine_that_waits_to_be_asked_keeps_where_it_works(store: Store) -> None:
    """ADR #616, found in the lab: to wait, it had to be for no interface at all, and an agent that
    ran the OTDR reached the router whose link had gone down with the fibre."""
    routes = await _lead(store)
    steps = [["press", "New routine"], ["press", "OTDR trace"], ["press", "When asked"]]
    written = _run(routes, "#/routines", *steps, ["press", "Check"])["posts"][-1]["body"][
        "document"
    ]
    assert written["on_demand"] is True
    assert written["match"] == {"interfaces": ["Ots"], "severities": ["critical"]}


@dom_test
async def test_a_measuring_routine_opens_in_the_form_as_it_was_written(store: Store) -> None:
    """The form draws back what it wrote, and hands what it cannot draw to the JSON editor."""
    routes = await _lead(store)
    routes["POST /api/noc/playbooks/check"] = {"valid": False, "error": "x", "draft_id": None}
    module = "app/views/noc/routines/routinedoc.js"
    for title in ("Optical channel", "OTDR trace"):
        steps = [["press", "New routine"], ["press", title], ["press", "Check"]]
        written = _run(routes, "#/routines", *steps)["posts"][-1]["body"]["document"]
        stored = {"document": written, "customer_id": None, "tier": 1}
        call = {"back": {"fn": "fromRoutine", "args": [stored]}}
        params = {"routes": routes, "module": module}
        state = domdriver.run_scenario("moduleCalls", params | {"calls": call})["out"]["back"]
        assert state is not None, title
        call = {"again": {"fn": "compile", "args": [state]}}
        again = domdriver.run_scenario("moduleCalls", params | {"calls": call})["out"]["again"]
        assert again == written, title
        written["steps"]["step_1"]["save"] = {"kept": {"after": "x"}}
        call = {"back": {"fn": "fromRoutine", "args": [stored]}}
        assert (
            domdriver.run_scenario("moduleCalls", params | {"calls": call})["out"]["back"] is None
        )


@dom_test
async def test_a_curve_breaks_where_nothing_was_read_and_marks_the_limit(store: Store) -> None:
    routes = await _lead(store)
    read = [[1, 25.0], [2, 26.0], [3, None], [4, 18.0], [5, 18.2]]
    osnr = {"low": 24.0, "high": None, "history": read}
    ber = {"low": None, "high": 1e-2, "history": [[1, 1e-6], [2, 1e-3]]}
    calls = {"osnr": {"fn": "curve", "args": [osnr]}, "ber": {"fn": "curve", "args": [ber]}}
    params = {"routes": routes, "module": "app/views/noc/cases/casereadings.js", "calls": calls}
    out = domdriver.run_scenario("moduleCalls", params)["out"]
    assert len(out["osnr"]["lines"]) == 2 and len(out["osnr"]["limits"]) == 1
    assert out["ber"]["limits"] == [3], "an error rate is drawn by its exponent"
