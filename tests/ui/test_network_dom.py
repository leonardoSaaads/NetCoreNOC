"""The network map's text half, the estate map, and what an operator declares about an element."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import uicss

import domdriver
import uifixtures
from domdriver import dom_test
from uiscreens import _stats_with_resources


def tap_floor_tags(css: str) -> set[str]:
    """Which element types the stylesheet's tap-target floor actually reaches.

    **This is where F103 hid, and the reason it is a function now.** The v0.16.2 version of this
    read the floor's selector and normalised each part with
    ``part.strip().split(":")[0].split("[")[0]`` — which turns
    ``input:not([type="checkbox"]):not([type="radio"])`` into ``input`` and reports that inputs are
    covered. The exclusion that *was the defect* is exactly the substring the normaliser threw
    away, so the guard came back green over 72 controls measuring 13x13 px in the same tree. A
    guard that passes over the control it exists to protect is worse than no guard.

    So a part carrying a negation is **not** counted as covering its tag. ``input:not([disabled])``
    would be refused too, and that is deliberate: the question this answers is *"does the floor
    reach every control of this kind"*, and any negation means the honest answer is no. A floor
    that genuinely needs to exclude something should say so where a reader sees it, not inside a
    selector a normaliser flattens.
    """
    floor = re.search(r"^([^\n{]*)\{\s*min-height: var\(--tap\);", css, re.M)
    assert floor is not None, "the stylesheet no longer states a tap-target floor at all"
    covered: set[str] = set()
    for part in floor.group(1).split(","):
        selector = part.strip()
        if ":not(" in selector:
            continue  # a negation is an exclusion, and an excluded control is F103
        covered.add(selector.split(":")[0].split("[")[0])
    return covered


# --- v0.16.1: the graph's text half, which IS executed -------------------------------------------


def _with_edges(captured: dict[str, Any]) -> dict[str, Any]:
    """The captured graph payload with one learned edge between two real nodes.

    The corpus's own graph has **no** edges: `MIN_EDGE_N = 5.0` and the fixture's traffic never
    clears it. Asserting the affinity table against that fixture would assert nothing — the same
    accident `_routes_with_links_past_the_old_cap` exists to avoid one screen over — so the edge
    is supplied, with the two numbers the table reads and nothing else.
    """
    graph = captured["/api/graph"]["json"]
    nodes = graph["nodes"]
    assert len(nodes) >= 2, "the fixture must offer two elements to draw an edge between"
    edges = [{"a_id": nodes[0]["id"], "b_id": nodes[1]["id"], "weight": 0.91, "n": 240.0}]
    return {**captured, "/api/graph": {"status": 200, "json": {**graph, "edges": edges}}}


@dom_test
async def test_the_graph_screen_answers_its_two_questions_in_ordinary_dom(
    routes: dict[str, Any],
) -> None:
    """**Part of the graph's coverage gap, closed** (§V.7).

    *(v0.22.0: d3 is gone. The drawing is `netgraph.js` — buttons and SVG lines the harness can
    execute, and `test_graph_layout.py` asserts the placement as a pure function.)*

    What changes is that the screen's two answers are no longer *only* in the drawing. "Which
    elements alarm most" and "which relationships are strongest" are rendered as tables, from
    `active_alarms`, `weight` and `n` — three numbers `/api/graph` has served since v0.13.0 and
    the console encoded as a radius and an opacity and then discarded. **Tables the harness can
    execute**, which is why this test exists at all and why no route was added to produce them.

    What this does NOT cover: the drawing, still. And the numbers' correctness against a live
    appliance — this asserts the screen renders what the payload carries, not that the payload is
    right.
    """
    result = domdriver.run_scenario(
        "render", {"routes": _with_edges(routes["editor"]), "navigate": "#/graph"}
    )
    dump = result["dump"]
    # v0.22.0 (item 12): the table is ranked by load — active alarms, then edges — under the name
    # the screen now uses. The question it answers is unchanged.
    assert "Elements by load" in dump, "the busiest-element table is not on the screen"
    assert "Strongest learned relationships" in dump, "the affinity table is not on the screen"
    # `n` beside the weight, because a strong-looking edge over six observations is a weaker claim
    # than the same score over hundreds (F61) and a table that hid it would say they were equal.
    assert "evidence (n)" in dump, "the affinity is shown without the evidence behind it"
    # **v0.16.3: the rename is gone from this screen, and the assertion is inverted rather than
    # deleted.** It lived here because there was nowhere else, and it wrote
    # `label(kind='device', target_id=node.id)` while Entities read the `ne` table — so the name an
    # operator gave a host was invisible on the screen built to describe that host. An element is
    # named from the row in a situation's member table now, with its class and its severity
    # (DECISIONS #281). A screen that offers a control cannot un-offer it silently, so this says so.
    assert "rename" not in dump.lower(), (
        "the graph still offers a rename. The declaration moved to the situation's member row, "
        "where the operator already is and where all three declarations are made together."
    )
    # …and it still links to where the element's situations are, which is where the naming went.
    # v0.22.0: that link is in the element panel, which opens on the element named in `?ne=` —
    # so the busiest node is selected, the way a click on it would select it.
    graph = routes["editor"]["/api/graph"]["json"]
    busiest = max(graph["nodes"], key=lambda node: node.get("active_alarms", 0))
    selected = domdriver.run_scenario(
        "render",
        {"routes": _with_edges(routes["editor"]), "navigate": f"#/graph?ne={busiest['id']}"},
    )["dump"]
    # The dump prints text, not `href`: the panel's "Situations" list is asserted by its heading
    # and by an entry in it, which is a link to the situation in the markup.
    head = selected.find('"Situations"')
    # v0.23.0 (#394): the panel was redrawn and its list carries the panel's own class.
    assert head != -1 and "<ul .elp-list>" in selected[head:], (
        "the graph no longer points at where an element is worked on"
    )


@dom_test
async def test_the_graph_tables_are_absent_when_there_is_nothing_to_rank(
    routes: dict[str, Any],
) -> None:
    """**The control.** A table that renders unconditionally would say "nothing alarms most" on a
    quiet appliance, which is a sentence, not a fact.

    Driven with an empty graph payload rather than by hoping the fixture is quiet: the assertion
    above would otherwise be satisfiable by a screen that always prints both headings.
    """
    quiet = {**routes["editor"], "/api/graph": {"status": 200, "json": {"nodes": [], "edges": []}}}
    result = domdriver.run_scenario("render", {"routes": quiet, "navigate": "#/graph"})
    dump = result["dump"]
    assert "Elements alarming most" not in dump
    assert "Strongest learned relationships" not in dump
    assert "No network elements yet" in dump, "the empty state is what should be there instead"


# --- v0.16.3: the three declarations, and the one interruption they may cause -------------------


def _declaring(
    routes: dict[str, Any], sid: int, *, learned: tuple[str, int] | None
) -> dict[str, Any]:
    """The captured editor payload with a learned severity on every member, and none declared.

    A real corpus resolves no severity at all — 0 of 2 252 alarms — which is a fact about the
    corpus and about the floors `severity.py` refuses below. It is not a reason to leave the
    interruption rule undriven by any test.
    """
    import copy

    doctored = copy.deepcopy(routes)
    for alarm in doctored[f"/api/situations/{sid}"]["json"]["alarms"]:
        alarm["severity"], alarm["severity_rank"] = learned or (None, None)
        alarm["severity_ranks"] = [] if learned is None else [learned[1]]
        alarm["declared_severity"] = alarm["declared_severity_rank"] = None
    return doctored


@dom_test
async def test_each_declaration_sends_exactly_the_kind_and_target_it_names(
    routes: dict[str, Any],
) -> None:
    """**One mechanism, three times**, driven end to end from the row the operator is looking at.

    Every declaration goes through `POST /api/labels`, and each names the id of the thing it is
    about: the alarm's NE, the alarm's class, the alarm's class again for the severity. A control
    that sent the wrong id would still be a 200, which is why the id is asserted against the
    payload the row actually rendered from rather than against a constant.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    alarm = routes["editor"][f"/api/situations/{sid}"]["json"]["alarms"][0]

    named = domdriver.run_scenario(
        "declare",
        {"routes": routes["editor"], "sid": sid, "control": "ne", "row": 0, "value": "CORE-SW-01"},
    )
    assert named["posts"] == [{"kind": "ne", "id": alarm["ne_id"], "label": "CORE-SW-01"}]
    assert not named["warned"], "naming an element raised a severity disagreement"

    klass = domdriver.run_scenario(
        "declare",
        {"routes": routes["editor"], "sid": sid, "control": "class", "row": 0, "value": "LOS"},
    )
    assert klass["posts"] == [{"kind": "class", "id": alarm["class_id"], "label": "LOS"}]

    sev = domdriver.run_scenario(
        "declare",
        {
            "routes": routes["editor"],
            "sid": sid,
            "control": "severity",
            "row": 0,
            "value": "critical",
        },
    )
    assert sev["posts"] == [{"kind": "severity", "id": alarm["class_id"], "label": "critical"}]


@dom_test
async def test_a_viewer_is_offered_no_declaration_control_at_all(routes: dict[str, Any]) -> None:
    """The controls exist only for a principal who holds `label.write`.

    The same shape as the member checkbox: a viewer is not shown a control whose request would be
    refused, so the console never invites an action it knows will fail.
    """
    sid, _ = uifixtures.largest_situation(routes["viewer"])
    with pytest.raises(domdriver.HarnessError, match="no declaration control"):
        domdriver.run_scenario(
            "declare",
            {"routes": routes["viewer"], "sid": sid, "control": "ne", "row": 0, "value": "x"},
        )


@dom_test
async def test_the_disagreement_prompt_fires_on_two_steps_and_not_on_one(
    routes: dict[str, Any],
) -> None:
    """**§I.4's rule, with the control that makes it a rule rather than a dialog** (#285).

    The prompt appears only when the appliance's severity is **confirmed** — writing
    `alarm.severity` at all means it passed both of `severity.py`'s gates — and the declared rank
    is two or more steps away on the 0-4 vocabulary scale.

    Three arms, and the middle one is the whole point: *the same control, the same click, a
    one-step difference, and no interruption*. A prompt that fired on every declaration would be
    dismissed unread, and then it would be worth nothing on the one occasion it matters.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    learned_minor = _declaring(routes["editor"], sid, learned=("minor", 2))

    two_steps = domdriver.run_scenario(
        "declare",
        {
            "routes": learned_minor,
            "sid": sid,
            "control": "severity",
            "row": 0,
            "value": "critical",
            "anyway": True,
        },
    )
    assert two_steps["warned"], "a 2-step disagreement raised no confirmation"
    assert "minor" in two_steps["warnText"], two_steps["warnText"]

    one_step = domdriver.run_scenario(
        "declare",
        {"routes": learned_minor, "sid": sid, "control": "severity", "row": 0, "value": "major"},
    )
    assert not one_step["warned"], "a 1-step disagreement interrupted the operator"
    assert one_step["posts"] == [
        {"kind": "severity", "id": one_step["posts"][0]["id"], "label": "major"}
    ]

    # Nothing learned at all: the appliance holds no opinion, so it can contradict none.
    silent = domdriver.run_scenario(
        "declare",
        {
            "routes": _declaring(routes["editor"], sid, learned=None),
            "sid": sid,
            "control": "severity",
            "row": 0,
            "value": "critical",
        },
    )
    assert not silent["warned"], "an unlearned severity was treated as a contradiction"
    assert len(silent["posts"]) == 1


@dom_test
async def test_cancelling_the_disagreement_writes_nothing_and_confirming_writes_once(
    routes: dict[str, Any],
) -> None:
    """**A cancel does not write** (#285), and its control is the confirm beside it.

    The brief reads a declined disagreement as *"kept, with the disagreement recorded"*. A
    confirmation that saved regardless is not a confirmation — it is a notification wearing a
    dialog's clothes, and the second one an operator meets is dismissed unread. What is recorded
    is recorded server-side, on the declarations that land.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    learned_minor = _declaring(routes["editor"], sid, learned=("minor", 2))
    params = {
        "routes": learned_minor,
        "sid": sid,
        "control": "severity",
        "row": 0,
        "value": "critical",
    }

    cancelled = domdriver.run_scenario("declare", {**params, "anyway": False})
    assert cancelled["warned"]
    assert cancelled["posts"] == [], f"a cancelled declaration was written: {cancelled['posts']}"

    confirmed = domdriver.run_scenario("declare", {**params, "anyway": True})
    assert len(confirmed["posts"]) == 1, confirmed["posts"]
    assert confirmed["posts"][0]["label"] == "critical"


@dom_test
async def test_an_integer_learned_rank_never_raises_the_disagreement_prompt(
    routes: dict[str, Any],
) -> None:
    """F99's scale is not the declaration's scale, so it holds no comparable opinion (#285).

    A vendor numbering severity 10, 20, 30 would otherwise be "10 steps" from every declaration an
    operator could make, and the prompt would fire on all of them — which is precisely the failure
    mode §I.4 exists to avoid. The control is the vocabulary arm in the test above, where the same
    two-step comparison does interrupt.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    result = domdriver.run_scenario(
        "declare",
        {
            "routes": _declaring(routes["editor"], sid, learned=("30", 30)),
            "sid": sid,
            "control": "severity",
            "row": 0,
            "value": "critical",
        },
    )
    assert not result["warned"], "an out-of-scale learned rank was compared against a token"
    assert len(result["posts"]) == 1


@dom_test
async def test_a_declaration_can_be_withdrawn_from_the_row_that_made_it(
    routes: dict[str, Any],
) -> None:
    """**A declaration that cannot be undone is a declaration nobody will make** (#284).

    The revert is driven rather than described: the control offers `Clear` only when a declaration
    is in force, and it sends a DELETE naming the same kind and target the POST named.

    **The two arms, and what changed in v0.20.0.** Until then the opener was a worded button —
    `Edit element` when something was declared, `Declare element` when nothing was — and the arms
    were told apart by that word. The opener is now the value itself, so the word is gone and the
    rule is measured where it lives: `clearOffered` is read off the *open editor* in both arms.
    That is the stronger of the two checks; the label only ever stood in for it.

    **And an operator can still tell the three apart.** v0.16.4 collapsed them into one actions
    cell, where three buttons reading `Declare` were three controls nobody could distinguish, and
    the repair was to put the noun in each. Each opener is now the value it declares, under the
    column header that names it, which is the same property reached without the word: the three
    labels on a row differ, and `device`, `class` and `severity` are the headers above them.
    """
    import copy

    sid, _ = uifixtures.largest_situation(routes["editor"])
    doctored = copy.deepcopy(routes["editor"])
    alarms = doctored[f"/api/situations/{sid}"]["json"]["alarms"]
    for alarm in alarms:
        alarm["device_label"] = "CORE-SW-01"
    ne_id = alarms[0]["ne_id"]

    result = domdriver.run_scenario(
        "withdraw", {"routes": doctored, "sid": sid, "control": "ne", "row": 0}
    )
    assert result["openerLabel"].startswith("CORE-SW-01"), result["openerLabel"]
    assert result["deletePaths"] == [f"/api/labels/ne/{ne_id}"], result["deletePaths"]
    assert result["posts"] == [], "withdrawing a declaration also wrote one"

    # The declared arm offers `Clear`; a row with nothing declared must not.
    declared = domdriver.run_scenario(
        "declare", {"routes": doctored, "sid": sid, "control": "ne", "row": 0, "value": "y"}
    )
    assert declared["clearOffered"], "a declaration in force cannot be withdrawn from its editor"

    plain = domdriver.run_scenario(
        "declare",
        {"routes": routes["editor"], "sid": sid, "control": "ne", "row": 0, "value": "x"},
    )
    assert not plain["clearOffered"], (
        "the editor offers `Clear` with nothing declared; there is nothing to withdraw"
    )
    assert plain["deletePaths"] == []

    # **Identifiable, not merely reachable** (v0.16.4's finding, v0.20.0's shape). Three controls
    # an operator cannot tell apart are unusable however correctly each is wired.
    assert len(set(plain["openerLabels"])) == 3, plain["openerLabels"]
    assert {"device", "class", "severity"} <= set(plain["headers"]), plain["headers"]


@dom_test
async def test_every_declaration_control_clears_the_tap_floor_at_all_three_widths(
    routes: dict[str, Any],
) -> None:
    """**F103's lesson, applied to what this release added.**

    The tap floor's selector was `button, select, input:not([type="checkbox"]):not([type="radio"])`
    and the one control an operator ticks most was excluded from it, at 13x13 px. So the question
    for four new controls is not *"is there a floor"* but *"does the floor's selector cover what I
    added"* — which is checked against the stylesheet's own rule rather than against a number
    copied out of it.

    Each declaration control is a `button`, a `select` or an `input[type=text]`, and every one of
    those three is inside that selector. A control introduced as a `div` with a click handler, or
    as a checkbox, would fail here.

    **v0.16.4: the reading of that rule moved into `tap_floor_tags`, and it changed answer.** This
    test passed in v0.16.2 and v0.16.3 while the checkbox measured 13x13, because the normaliser
    flattened away the very `:not([type="checkbox"])` that was the defect. The floor no longer
    carries an exclusion and the reader no longer tolerates one; see that function.
    """
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui"
    covered = tap_floor_tags(uicss.stylesheet())
    assert {"button", "select", "input"} <= covered, (
        f"the tap floor covers {sorted(covered)}; the declaration controls are buttons, a select "
        f"and text inputs, and a control the floor's selector excludes is exactly F103"
    )

    # Every element in `declare.js` that carries a handler — which is what "interactive" means at
    # the DOM, and what a `<div onClick>` would fail. Derived from the source rather than listed,
    # so a control added later is measured rather than assumed.
    source = (ui / "app" / "views" / "broker" / "network" / "declare.js").read_text(
        encoding="utf-8"
    )
    #
    # `onSubmit` is deliberately not in the set: a form is a container, and the event is raised by
    # a control inside it that this same scan already covers. Every other handler here is one a
    # finger lands on directly, which is what a touch-target floor is about.
    interactive = {
        tag
        for tag, body in re.findall(r"<(\w+)((?:[^<>]|\$\{[^}]*\})*?)>", source, re.S)
        if re.search(r"\bon(Click|Change|Input|KeyDown)=", body)
    }
    assert interactive, "no interactive control was found in declare.js; the scan matched nothing"
    assert interactive <= covered, (
        f"declare.js makes {sorted(interactive - covered)} interactive, and the tap floor's "
        f"selector covers {sorted(covered)}. A control outside it is below the touch target at "
        f"every width, which is exactly F103."
    )
    assert 'type="checkbox"' not in source, (
        "a declaration control is a checkbox, which is the one shape the tap floor excludes (F103)"
    )


@dom_test
async def test_the_estate_map_is_a_pure_function_of_the_payload(routes: dict[str, Any]) -> None:
    """**Decision 7's second reason**, kept by the graph that replaced the map (v0.22.0, item 6).

    The d3 force layout was why the map existed: two glances at an unchanged estate did not agree.
    `layout.js` is deterministic — it reads the topology and never the payload's order — so the
    Overview's compact graph draws the same nodes in the same places whatever order they arrive in.
    That second half is the assertion worth having: a drawing that merely followed its input would
    pass a repeat-render test and fail the day the API's node order changed.
    """
    nodes = [
        {"id": 1, "ip": "127.0.0.1", "label": None, "active_alarms": 1359},
        {"id": 2, "ip": "127.0.0.2", "label": None, "active_alarms": 4},
        {"id": 3, "ip": "127.0.0.3", "label": None, "active_alarms": 4},
        {"id": 4, "ip": "127.0.0.4", "label": None, "active_alarms": 501},
    ]
    edges = [{"a_id": 1, "b_id": 4, "weight": 0.8, "n": 40.0}]
    stats = _stats_with_resources(cpu_pct=6.0, cpu_series=[6.0, 6.0])

    def draw(order: list[dict[str, Any]]) -> list[tuple[str, str]]:
        result = domdriver.run_scenario(
            "charts",
            {
                "routes": routes["admin"],
                "navigate": "#/overview",
                "updates": [{"stats": stats, "graph": {"nodes": order, "edges": edges}}],
            },
        )
        graphs = [c for c in result["charts"] if c["kind"] == "graph"]
        assert graphs, result["charts"]
        return [(node["label"], node["style"]) for node in graphs[0]["nodes"]]

    forward = draw(nodes)
    shuffled = draw([nodes[2], nodes[0], nodes[3], nodes[1]])
    assert forward == shuffled, (
        "the estate graph is not order-independent, so two glances at one estate can differ:\n"
        f"  {forward}\n  {shuffled}"
    )
    # Busiest first, with the exact count in the node's accessible name — the fact a saturating
    # radius throws away. Ties break on the id, so equal loads have a decided order.
    labels = [label for label, _style in forward]
    assert "1,359" in labels[0], labels
    assert "501" in labels[1], labels
    assert "127.0.0.2" in labels[2], labels
    assert "127.0.0.3" in labels[3], labels
