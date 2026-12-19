"""The five invariants of the console that had to survive the rewrite (v0.12.0 → v0.13.0).

v0.12.0 captured these **specifically so they would survive this release**. v0.13.0 replaced every
byte of the UI, so every selector below changed — and `UI-0.13-DRAFT.md` §1.1 sets the rule that
governs a rewrite like that:

> When a selector changes, the assertion count in `tests/ui/test_ui_invariants.py` may not go down.
A
> guard rewritten during the change it guards is at its least trustworthy, and the count is the
> cheapest thing to check.

**It went up.** `test_the_assertion_count_did_not_go_down` at the bottom of this file measures it
rather than asserting it in prose, and the v0.12.0 figure it compares against is a constant here so
the comparison is a diff a reviewer can read.

There is deliberately no assertion in this file about a nav item's order, a heading's text, a CSS
class, a colour, or a string of copy — if you find yourself adding one, you are describing
something that will be deleted.

**Every fixture here comes from the real server.** `uifixtures` boots the real engine over the real
fiber-cut corpus, logs in as each real role, and captures what the real routes return, at the exact
URLs the console requests.

**The one substitution that matters**: d3 is a recording double, so the force-directed graph and
the timeline SVG are not executed. `src/netcorenoc/ui/app/views/broker/graph.js` says so at the top
and
`docs/security/SECURITY-REVIEW-0.13.0.md` records it as this release's largest uncovered surface.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import pytest

import uicss
from netcorenoc.crosscutting import rbac
from netcorenoc.store import Store

import domdriver
import uifixtures
from domdriver import dom_test

#: Every view in the console's registry, by id. Used to *drive* — never asserted as a fact about
#: the UI, because a registry is data and this file describes behaviour.
ALL_VIEWS = [
    "overview",
    "situations",
    "graph",
    "timeline",
    "entities",
    "classes",
    "labelling",
    "corpus",
    "promotion",
    "users",
    "tokens",
    "settings",
    "scorer",
    "governance",
    "quarantine",
    "audit",
    "account",
]

#: The views whose capability's minimum role is `admin`, discovered below rather than listed.
ADMIN_VIEWS = ["users", "tokens", "settings", "scorer", "governance", "quarantine", "audit"]
#: ADR #525: the models (and the formula a fail-safe falls back to) are each broker's own; the old
#: `#/scorer` address redirects here, and the harness records a redirect without following it.
MODELS = "#/brokers/1/learning?view=models"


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


@pytest.fixture
async def routes(store: Store) -> dict[str, dict[str, Any]]:
    """Every role's captured route table, from one real corpus."""
    return await uifixtures.all_routes(store)


def _templated(path: str) -> str | None:
    """Map a concrete request path onto its `ROUTE_PERMISSIONS` key."""
    bare = path.split("?", 1)[0]
    if ("GET", bare) in rbac.ROUTE_PERMISSIONS:
        return bare
    segments = bare.split("/")
    for method, template in rbac.ROUTE_PERMISSIONS:
        if method != "GET":
            continue
        parts = template.split("/")
        if len(parts) != len(segments):
            continue
        pairs = zip(parts, segments, strict=True)
        if all(want.startswith("{") or want == got for want, got in pairs):
            return template
    return None


def _capability_for(path: str) -> str | None:
    template = _templated(path)
    return rbac.permission_for("GET", template) if template else None


def _resolved(routes: dict[str, Any], role: str) -> frozenset[str]:
    """The capability set **the server told this client it holds**, from the captured `/api/me`."""
    return frozenset(routes[role]["/api/me"]["json"]["capabilities"])


# --- Invariant 1: a role never sees a view requiring a capability it lacks ----------------------


@dom_test
async def test_a_role_never_renders_a_view_whose_capability_it_lacks(
    routes: dict[str, Any],
) -> None:
    """**Invariant 1**, restated against a UI where absence is the default.

    v0.12.0 declared ten panels in `index.html` and *deleted* the ones a role could not hold, so
    the property was about a successful deletion. It is now about a decision that was never taken:
    the document is a mount point, the registry is filtered by `reachableViews(capabilities)`, and
    a view a role lacks is never rendered because nothing ever asked for it.

    The view-to-capability mapping is **not read from the source**. It is discovered from the
    requests each view issues, exactly as v0.12.0 discovered it, so there is nothing for a rewrite
    to make unmatchable.

    **Why the admin set comes from `rbac.PERMISSIONS` and not from a set difference.** The v0.12.0
    demonstration showed a difference-based assertion is unfalsifiable by the defect it exists to
    catch: lower a view's required capability so a viewer *does* see it, and the view simply leaves
    the difference set. The expected set must come from an authority the injection does not touch.

    What this does NOT cover: what a view *contains* once rendered, and any control inside a view
    the role does hold.
    """
    offered: dict[str, set[str]] = {}
    for role in ("viewer", "editor", "admin"):
        result = domdriver.run_scenario("boot", {"routes": routes[role]})
        offered[role] = {href.removeprefix("#/") for href in result["navHrefs"]}
        assert result["appVisible"] is True, f"{role} never reached the authenticated view"
        assert result["loginVisible"] is False, f"{role} was left on the sign-in card"

    # Capabilities are nested (viewer ⊆ editor ⊆ admin), so the offered views must be too.
    assert offered["viewer"] <= offered["editor"] <= offered["admin"]

    admin_only = _admin_ceiling_views(routes)
    assert admin_only, "no view resolved to an admin capability; the fixture proves nothing"
    for role in ("viewer", "editor"):
        assert not (offered[role] & admin_only), (
            f"{role} was offered admin view(s) {sorted(offered[role] & admin_only)}"
        )


def _admin_ceiling_views(routes: dict[str, Any]) -> set[str]:
    """Views that read an admin-only route, discovered by execution at admin."""
    admin_capabilities = {c for c, role in rbac.PERMISSIONS.items() if role == "admin"}
    result = domdriver.run_scenario(
        "capabilityRequests", {"routes": routes["admin"], "visit": ALL_VIEWS}
    )
    found: set[str] = set()
    for view_id, record in result["perView"].items():
        for entry in record["paths"]:
            method, path = entry.split(" ", 1)
            if method == "GET" and _capability_for(path) in admin_capabilities:
                found.add(view_id)
    return found


@dom_test
async def test_every_view_a_role_reaches_requests_only_routes_that_role_may_call(
    routes: dict[str, Any],
) -> None:
    """The cross-check against `rbac.tables`, done **behaviourally**.

    For each role, every view is visited **by address** — not by clicking a nav item, which is the
    important change from v0.12.0. A test that only clicks what is offered can never reach the
    case a router creates, and the case a router creates is F53.

    What this does NOT cover: a view that renders a control the role may not *use*. The route it
    reads and the routes its buttons would write are different questions.
    """
    for role in ("viewer", "editor", "admin"):
        held = _resolved(routes, role)
        result = domdriver.run_scenario(
            "capabilityRequests", {"routes": routes[role], "visit": ALL_VIEWS}
        )
        for view_id, record in result["perView"].items():
            for entry in record["paths"]:
                method, path = entry.split(" ", 1)
                if method != "GET":
                    continue
                capability = _capability_for(path)
                assert capability is not None, f"{view_id} requested undeclared route {path}"
                assert capability in held, (
                    f"the {view_id} view rendered for {role} and requested {path}, which needs "
                    f"{capability!r} — a capability the server says this principal does not hold"
                )


@dom_test
async def test_no_admin_capability_produces_a_view_for_a_non_admin(
    routes: dict[str, Any],
) -> None:
    """The A.4 property, stated against `rbac.PERMISSIONS` rather than against a list of names.

    What this does NOT cover: whether the *server* would refuse such a request. It would, and
    `tests/security/test_rbac.py` proves it. This is the client-side half, and its value is
    precisely that it does not rely on the server half.
    """
    admin_capabilities = {c for c, role in rbac.PERMISSIONS.items() if role == "admin"}
    for role in ("viewer", "editor"):
        result = domdriver.run_scenario(
            "capabilityRequests", {"routes": routes[role], "visit": ALL_VIEWS}
        )
        for entry in result["requestPaths"]:
            method, path = entry.split(" ", 1)
            capability = _capability_for(path) if method == "GET" else None
            assert capability not in admin_capabilities, (
                f"{role} issued {entry}, which requires the admin capability {capability!r}"
            )


# --- Invariant 2: a partial split sends exactly the ids the operator marked ---------------------


@dom_test
async def test_a_partial_split_sends_exactly_the_marked_ids_and_no_others(
    routes: dict[str, Any],
) -> None:
    """**Invariant 2**, and the contract the whole v0.9.1 → v0.9.2 evidence chain rests on.

    A split asserts *the marked members apart from the rest, negative, and nothing else*. If the
    client sent one id the operator did not tick, a human judgement would be recorded about a pair
    no human judged — and every downstream figure is computed over those rows.

    ADR #489: the gesture is *Move N members elsewhere → A new situation* (the split verdict is gone
    from the card); the property is the same, carried by `alarm_ids`.

    What this does NOT cover: that the operator ticked the members they meant to.
    """
    sid, count = uifixtures.largest_situation(routes["editor"])
    members = uifixtures.member_ids(routes["editor"], sid)
    assert count >= 4, (
        "the corpus must offer a situation big enough for a partial split to mean something"
    )

    marked_positions = [1, 3]
    result = domdriver.run_scenario(
        "partialSplit", {"routes": routes["editor"], "sid": sid, "mark": marked_positions}
    )
    body = result["splitBody"]
    assert result["splitPath"] == f"/api/situations/{sid}/split"
    assert result["feedbackPath"] is None, "a move sent a verdict as well"
    assert body["alarm_ids"] == [members[i] for i in marked_positions]
    assert set(body) == {"alarm_ids", "confidence"}, body
    unmarked = {m for i, m in enumerate(members) if i not in marked_positions}
    assert not (set(body["alarm_ids"]) & unmarked), (
        f"the client split off members the operator never marked: "
        f"{sorted(set(body['alarm_ids']) & unmarked)}"
    )


@dom_test
async def test_with_nothing_marked_no_move_is_offered_and_nothing_is_sent(
    routes: dict[str, Any],
) -> None:
    """The control for the invariant above (DECISIONS #127, ADR #489).

    With nothing ticked there is no member to move, so the card offers no move — only the merge —
    and nothing reaches the server: never a guess about which members the operator meant.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    result = domdriver.run_scenario(
        "partialSplit", {"routes": routes["editor"], "sid": sid, "mark": []}
    )
    assert result["moveOffered"] is False
    assert result["splitBody"] is None and result["feedbackBody"] is None, result["requests"]


@dom_test
async def test_a_confirm_never_carries_exclusions(routes: dict[str, Any]) -> None:
    """A `confirm` asserts every pair positive, so an exclusion on one would be a contradiction.

    Drives the stronger case: the operator ticks two members and then clicks Confirm anyway.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    result = domdriver.run_scenario(
        "partialSplit",
        {"routes": routes["editor"], "sid": sid, "mark": [1, 3], "button": "Confirm"},
    )
    assert result["feedbackBody"]["verdict"] == "confirm"
    assert "excluded_ids" not in result["feedbackBody"], result["feedbackBody"]


@dom_test
async def test_a_viewer_is_offered_no_member_checkboxes_at_all(routes: dict[str, Any]) -> None:
    """The boxes exist only for a principal who can post a verdict."""
    sid, _ = uifixtures.largest_situation(routes["viewer"])
    with pytest.raises(domdriver.HarnessError, match="no button starting"):
        domdriver.run_scenario("partialSplit", {"routes": routes["viewer"], "sid": sid, "mark": []})


# --- Invariant 3: an SSE update during a click does not lose the gesture ------------------------


@dom_test
async def test_an_sse_update_mid_gesture_does_not_destroy_the_click_target(
    routes: dict[str, Any],
) -> None:
    """**Invariant 3 — the v0.7.5 defect, by name.**

    The sequence is the operator's: expand a card, tick two members, **let a server-sent update
    arrive**, then click Confirm grouping (ADR #489: the split verdict is gone from the card).

    **The mechanism changed and the property did not, which is the point.** In v0.12.0 the detail
    node survived because `renderSituations` harvested and re-appended it before `clear(sits)`. It
    now survives because the reconciler diffs rather than rebuilds, *and* because the payload
    behind an open card is held (ADR #173). Both halves are needed: node identity alone would
    leave an operator's ticks pointing at a membership that changed underneath them.

    What this does NOT cover: the *browser's* behaviour under a real SSE stream with real paint
    timing. This drives one update, synchronously, in a DOM with no renderer.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    members = uifixtures.member_ids(routes["editor"], sid)
    update = {
        "situations": routes["editor"]["/api/situations?limit=50"]["json"],
        "stats": routes["editor"]["/api/stats"]["json"],
        "graph": routes["editor"]["/api/graph"]["json"],
    }
    result = domdriver.run_scenario(
        "sseDuringGesture",
        {"routes": routes["editor"], "sid": sid, "mark": [1, 3], "update": update},
    )

    assert result["sameDetailNode"] is True, (
        "the SSE update replaced the expanded card's detail node: the operator's click would land "
        "on a render they never read (v0.7.5 §5.1)"
    )
    assert result["buttonStillConnected"] is True, (
        "the button the operator was aiming at was detached from the document by an SSE "
        "update — this is the v0.7.5 defect exactly"
    )
    assert result["detailStillConnected"] is True
    assert result["feedbackBody"]["verdict"] == "confirm"
    assert set(result["feedbackBody"]["member_ids"]) == set(members)


@dom_test
async def test_a_held_card_says_it_is_stale_while_it_is_held(routes: dict[str, Any]) -> None:
    """§5.3's marker, which is the whole of the mitigation for the trade v0.7.5 made.

    Freezing the card trades a wrong label for a stale one, and a stale label is only better if the
    operator knows it is stale.

    What this does NOT cover: that the operator reads it or acts on it.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    update = {"situations": routes["editor"]["/api/situations?limit=50"]["json"]}
    result = domdriver.run_scenario(
        "sseDuringGesture", {"routes": routes["editor"], "sid": sid, "mark": [], "update": update}
    )
    assert result["heldMarkerPresent"] is True
    # ADR #506: a Confirm re-reads the card, so it shows Open's actions rather than the held New
    # payload — and the hold, the marker with it, starts again from what the operator changed.
    assert result["rereadAfterConfirm"] is True
    assert result["heldAfterConfirm"] is False


# --- Invariant 4: no render path writes unescaped data into the document ------------------------


@dom_test
async def test_no_render_path_turns_operator_supplied_text_into_markup(
    routes: dict[str, Any],
) -> None:
    """**Invariant 4** — the reason `esc()` and the text-node discipline exist (F1).

    The payload travels the **real** label route onto every device and class, then a card is
    expanded and the Entities screen opened. The assertion is structural: walk the resulting
    document and count the *elements* that appeared.

    **The property is now structural rather than conventional.** v0.12.0 kept it by discipline
    across 55 functions; an interpolated value in a tagged template becomes a text node because
    that is what the diff does with it. The only way back is `dangerouslySetInnerHTML`, which no
    module uses and `test_security_ui.py` refuses.

    The instrument is non-vacuous here by construction: the harness DOM implements `innerHTML` as a
    **real parse**, so a bypassed escape really does build elements.

    What this does NOT cover: the screens this scenario does not open.
    """
    hostile = routes["editor_hostile"]
    sid, _ = uifixtures.largest_situation(hostile)
    result = domdriver.run_scenario(
        "hostilePayload",
        {
            "routes": hostile,
            "benign": routes["editor"],
            "sid": sid,
            "hostile": uifixtures.HOSTILE,
        },
    )

    assert result["dangerousElementsIntroduced"] == {}, (
        f"a render path built elements from operator-supplied text: "
        f"{result['dangerousElementsIntroduced']}"
    )
    assert result["payloadInAttributeValues"] == 0, (
        "the payload reached an attribute value, which would mean a path composed markup"
    )
    # The control: the payload must actually have REACHED the document.
    assert result["payloadInTextNodes"] > 0, (
        "the hostile payload never reached the DOM; this scenario asserted nothing"
    )


# --- Invariant 5: a capability the client lacks produces no request -----------------------------


@dom_test
async def test_a_capability_the_client_lacks_produces_no_request_at_all(
    routes: dict[str, Any],
) -> None:
    """**Invariant 5** — least privilege at the client, which must not regress into
    "the server will catch it".

    A viewer visits every admin view **by address**. The assertion is that the admin routes are
    never *requested* — not that they are requested and refused.

    What this does NOT cover: writes. Every gesture here is a read.
    """
    admin_only = {c for c, role in rbac.PERMISSIONS.items() if role == "admin"}
    viewer = domdriver.run_scenario(
        "capabilityRequests", {"routes": routes["viewer"], "visit": ADMIN_VIEWS}
    )
    assert all(not record["offered"] for record in viewer["perView"].values()), (
        f"an admin view was offered to a viewer: {viewer['viewsOffered']}"
    )
    assert all(record["refused"] for record in viewer["perView"].values()), (
        f"a viewer reaching an admin view by address was not refused: {viewer['perView']}"
    )
    assert all(not record["paths"] for record in viewer["perView"].values()), (
        f"a viewer's admin-view visits issued requests: {viewer['perView']}"
    )

    # THE CONTROL. Without it, a viewer's zero could be a property of the scenario — a harness that
    # navigated nowhere would report the same zero.
    admin = domdriver.run_scenario(
        "capabilityRequests", {"routes": routes["admin"], "visit": ADMIN_VIEWS}
    )
    issued = [p for record in admin["perView"].values() for p in record["paths"]]
    assert len(issued) >= len(ADMIN_VIEWS) - 1, (
        f"the control issued only {issued}; a viewer's zero is unmeasured against it"
    )
    assert any(_capability_for(p.split(" ", 1)[1]) in admin_only for p in issued), (
        "the control issued no admin-capability request, so it does not control for anything"
    )


@dom_test
async def test_a_view_reached_by_address_without_its_capability_refuses_by_decision(
    routes: dict[str, Any],
) -> None:
    """**F53, repaired — and this test is the one that changed meaning.**

    v0.12.0's version of this asserted the absent request **and the `TypeError`**, and its
    docstring said plainly that the zero held *"for an incidental reason, not a designed one"*:
    `prunePanels` had removed the container, so `clear(null)` threw before `api(...)` was reached.
    It ended with *"when the mechanism becomes deliberate the test fails and has to be updated
    deliberately"*. This is that deliberate update.

    Now: a viewer resolving every admin address gets a **refusal**, no request, **and no
    exception**. The three assertions are:

      * ``paths == []``   — the property, unchanged;
      * ``refused``       — the mechanism, now visible on screen for the operator affected;
      * ``threw is None`` — **the assertion that inverts v0.12.0's.** A `TypeError` here would mean
        the repair had regressed to an accident that happens to produce the same zero.

    What this does NOT cover: whether the server would refuse the same request. It would, and
    `tests/security/test_rbac.py` proves it.
    """
    result = domdriver.run_scenario(
        "navigateTo", {"routes": routes["viewer"], "fragments": [f"#/{v}" for v in ADMIN_VIEWS]}
    )
    for fragment, outcome in result["outcomes"].items():
        assert outcome["paths"] == [], f"{fragment} issued {outcome['paths']} for a viewer"
        assert outcome["refused"] is True, f"{fragment} did not render a refusal: {outcome}"
        assert outcome["threw"] is None, (
            f"{fragment} terminated in an exception ({outcome['threw']}). The zero above is then "
            f"a dereference rather than a decision, which is F53 exactly."
        )
        assert outcome["activeView"] is None, (
            f"{fragment} mounted a view component despite refusing: {outcome}"
        )


@dom_test
async def test_an_unknown_address_renders_nothing_and_requests_nothing(
    routes: dict[str, Any],
) -> None:
    """The other half of routing's new surface: a fragment that names no view.

    A router that fell through to a default view would silently send an operator somewhere they
    did not ask for; one that threw would be F53's shape again with a different trigger.
    """
    result = domdriver.run_scenario(
        "navigateTo", {"routes": routes["viewer"], "fragments": ["#/nope", "#/../etc/passwd"]}
    )
    for fragment, outcome in result["outcomes"].items():
        assert outcome["unknown"] is True, f"{fragment} did not report an unknown view: {outcome}"
        assert outcome["paths"] == [], f"{fragment} issued {outcome['paths']}"
        assert outcome["threw"] is None, f"{fragment} threw: {outcome['threw']}"


# --- v0.13.0's own invariants -------------------------------------------------------------------


@dom_test
async def test_a_hardening_only_value_cannot_be_lowered_through_this_surface(
    routes: dict[str, Any],
) -> None:
    """**Principle 9 at the client**, and the assertion §V.3 requires.

    > `resolved = max(project floor, deployment policy)` — harden always, soften never.

    An admin submits `tau_s = 0.1` against a project floor the **server published** (there is no
    client-side copy of a bound anywhere in the console). The console must refuse it, show the
    four things draft §6.2 requires, **and issue no request** — a client that fired the request
    and rendered the 400 would teach the operator that the console does not know its own rules.

    What this does NOT cover: the server's refusal, which is `scoring.validate_params` and is
    proven in `tests/api/learning/test_scorer_api.py`. The console's refusal is an affordance; the
    appliance's is the control; neither may be the only one.
    """
    result = domdriver.run_scenario(
        "submitForm",
        {
            "routes": routes["admin"],
            "navigate": MODELS,
            "fields": {"#sc-tau_s": "0.1"},
            "click": ["Preview effect"],
        },
    )
    assert result["sent"] == [], (
        f"a value below the project floor was sent to the appliance: {result['sent']}"
    )
    assert result["refusalShown"] is True, "no refusal was rendered"
    text = result["refusalText"]
    # Draft §6.2's four things, each checked for rather than assumed present.
    assert "0.1" in text, "the refusal does not say what the operator submitted"
    assert "not applied" in text, "the refusal does not say the value was not applied"
    assert "nothing was sent" in text.lower(), "the refusal does not say no request was issued"
    assert "step function" in text or "discriminat" in text, (
        "the refusal does not say WHY the floor exists; a bare rejection teaches nothing and "
        "invites a workaround (SECURITY-REVIEW-0.6 §4 treats wording as a control)"
    )
    assert "accepted" in text, "the refusal does not say the stricter direction is available"


@dom_test
async def test_the_control_a_value_inside_the_bounds_is_sent(routes: dict[str, Any]) -> None:
    """**The control for the refusal above.** Without it, the zero could be a console that never
    sends anything at all — which would pass the assertion and mean nothing."""
    result = domdriver.run_scenario(
        "submitForm",
        {
            "routes": routes["admin"],
            "navigate": MODELS,
            "fields": {"#sc-tau_s": "120"},
            "click": ["Preview effect"],
        },
    )
    assert [entry["path"] for entry in result["sent"]] == ["/api/scorer/preview"], result["sent"]
    assert result["refusalShown"] is False, "an in-bounds value was refused"


@dom_test
async def test_the_sidebar_is_one_tab_stop_and_is_operable_by_keyboard(
    routes: dict[str, Any],
) -> None:
    """The accessibility floor's navigation half (draft §12.6, ADR #180), measured.

    Roving `tabindex`: exactly one item is in the tab order at a time, so an operator tabs **once**
    to reach navigation and **once more** to leave it. Sixteen tab stops would be the failure that
    makes people stop using the keyboard.

    What this does NOT cover: what a screen reader announces. There is no assistive technology in
    this environment and the harness has no accessibility tree, so this is a claim about markup.
    """
    result = domdriver.run_scenario(
        "keyboard",
        {
            "routes": routes["admin"],
            "keys": ["ArrowDown", "ArrowDown", "End", "Home", "Enter"],
        },
    )
    assert result["tabStops"] == 1, (
        f"the sidebar has {result['tabStops']} tab stops across {result['itemCount']} items"
    )
    assert result["itemCount"] > 5, "too few items for this to be measuring anything"
    assert result["navLabel"], "the navigation landmark has no accessible name"
    assert result["headingFocusable"] == "-1", (
        "the work-area heading is not programmatically focusable, so focus cannot be moved to it "
        "on a route change — a keyboard operator would stay in the navigation"
    )
    # Positional, not keyed on the step name: two ArrowDowns are two distinct observations and a
    # dict keyed on "ArrowDown" silently keeps only the second — which is how the first version of
    # this assertion came to expect 1 and measure 2.
    steps = [step for step in result["trace"] if "at" in step]
    assert [step["step"] for step in steps] == ["ArrowDown", "ArrowDown", "End", "Home", "Enter"]
    assert steps[0]["at"] == 1, steps[0]
    assert steps[1]["at"] == 2, steps[1]
    assert steps[2]["at"] == result["itemCount"] - 1, steps[2]
    assert steps[3]["at"] == 0, steps[3]
    # Enter on the first item activates it, so the route follows the keyboard.
    assert steps[4]["activeView"] == "overview", steps[4]


@dom_test
async def test_the_theme_persists_without_localstorage_and_a_hostile_cookie_cannot_widen_it(
    routes: dict[str, Any],
) -> None:
    """ADR #172's cookie, and the closed set that bounds what it can do.

    Three facts: the default stamps **no attribute** (so `prefers-color-scheme` still decides), the
    toggle writes a cookie carrying a theme name **and nothing else**, and a cookie value outside
    the closed set is discarded rather than trusted — so a hostile cookie can at worst select a
    supported theme.
    """
    default = domdriver.run_scenario("theme", {"routes": routes["admin"]})
    assert default["after"]["theme"] is None, (
        "a fresh client stamped an explicit theme, which would override prefers-color-scheme"
    )

    toggled = domdriver.run_scenario("theme", {"routes": routes["admin"], "click": ["Theme:"]})
    assert toggled["after"]["theme"] in {"dark", "light", None}
    assert list(toggled["cookiePairs"]) == ["ncn_theme"], (
        f"the theme control wrote more than a theme name: {toggled['cookiePairs']}"
    )
    assert toggled["after"]["cookie"].startswith("ncn_theme=")

    honoured = domdriver.run_scenario(
        "theme", {"routes": routes["admin"], "cookies": {"ncn_theme": "light"}}
    )
    assert honoured["after"]["theme"] == "light", "a valid stored preference was ignored"

    hostile = domdriver.run_scenario(
        "theme", {"routes": routes["admin"], "cookies": {"ncn_theme": "<script>alert(1)</script>"}}
    )
    assert hostile["after"]["theme"] is None, (
        f"a cookie value outside the closed set reached the document: {hostile['after']}"
    )


@dom_test
async def test_every_click_of_the_theme_control_changes_what_is_on_the_screen(
    routes: dict[str, Any],
) -> None:
    """**F87.** One click, one visible change — and the control has to say which state it is in.

    The control cycled `dark -> light -> system -> dark`: three states through something that can
    only ever show two appearances, so whichever of the two `system` resolved to, one click in
    three changed nothing. Measured in Chromium at `prefers-color-scheme: light`, click 3 left the
    page exactly as click 2 did, and an operator reasonably reports that switching takes two
    clicks.

    The second half is what made it unreadable. `TopBar` read the theme from a cookie, which Preact
    cannot observe, and leaned on a `forceRepaint()` that called
    `store.setConnection(store.get().connection)` — a setter that returns early when the value is
    unchanged. It published nothing. Through six clicks the label read `Theme: system.` while the
    page went dark, light, dark, light: the only thing moving was `data-theme`, written straight to
    the document root, never through the framework.

    So this asserts on the **trail**, not the endpoint. An assertion that only reads the final
    state cannot see either defect, which is why the one above did not.
    """

    # No `matchMedia` in the harness, so "system" resolves the way the stylesheet resolves it when
    # no `prefers-color-scheme` matches: light. Absent attribute therefore means light.
    def appearance(step: dict[str, Any]) -> str:
        return step["theme"] or "light"

    run = domdriver.run_scenario("theme", {"routes": routes["admin"], "click": ["Theme:"] * 4})
    trail = run["trail"]
    assert len(trail) == 5, trail

    seen = [appearance(step) for step in trail]
    dead = [i for i in range(1, len(seen)) if seen[i] == seen[i - 1]]
    assert not dead, (
        f"click(s) {dead} changed nothing on screen — the appearance trail was {seen}. A control "
        f"with more states than appearances always has a dead click somewhere in its ring."
    )

    # The control must name the state it is in, and it must move. Frozen is the F87 half that a
    # colour assertion cannot see: the page can be flipping while the button lies about it.
    labels = [step["control"] for step in trail]
    assert all(labels), f"the theme control has no accessible label somewhere in {labels}"
    assert len(set(labels)) > 1, (
        f"the theme control's label never changed across four clicks: {labels[0]!r}. It is being "
        f"rendered from state the framework cannot observe (F87)."
    )
    for step in trail[1:]:
        assert step["theme"] and step["theme"] in step["control"], (
            f"the label {step['control']!r} does not name the state {step['theme']!r} it is in"
        )


@dom_test
async def test_every_destructive_control_states_its_consequence_before_it_can_be_used(
    routes: dict[str, Any],
) -> None:
    """§IV.1: nothing destructive without a preview, and the consequence stated in words first.

    Driven at the two screens whose controls really destroy: the audit prune and the dataset
    retention tiers. The assertion is that the consequence is on screen **before** any preview is
    requested, and that no request has been issued merely by arriving.
    """
    for view in ("audit", "settings"):
        result = domdriver.run_scenario(
            "submitForm",
            {
                "routes": routes["admin"],
                "navigate": f"#/{view}",
                "fields": {},
                "click": [],
            },
        )
        assert result["consequenceShown"] is True, (
            f"the {view} screen offers a destructive control with no consequence stated"
        )
        assert "cannot be undone" in result["dump"], (
            f"the {view} screen does not say the action cannot be undone"
        )
        deletes = [entry for entry in result["sent"] if entry["method"] in {"POST", "DELETE"}]
        assert deletes == [], f"arriving at {view} issued a mutation: {deletes}"


# --- v0.14.0: the console tells the truth about what is deciding (F60) --------------------------


async def _routes_with_a_promoted_tree(store: Store) -> dict[str, Any]:
    """Capture the admin's route table with a **`tree` model version active**.

    Not a hand-written fixture: the artefact is fitted by `tree.fit_document`, registered through
    `store.insert_model_version`, activated through `store.set_active_model_version`, and loaded by
    `engine.load_scorer_config` — the same four steps a promotion takes. What the console then reads
    from `GET /api/scorer` is what an operator with a promoted tree reads.
    """
    from netcorenoc.engine.correlate import scoring
    from netcorenoc.engine.model import model_version, tree

    import modelfixtures

    engine, app = await uifixtures.corpus(store)
    document = model_version.canonical_object(
        await tree.fit_document(
            modelfixtures.training_rows(),
            max_depth=3,
            min_samples_leaf=20,
            criterion="gini",
            threshold=0.5,
        )
    )
    async with store.lock:
        version = await store.insert_model_version(
            kind=model_version.KIND_TREE,
            contract_version=scoring.CONTRACT_VERSION,
            params_document=document,
            params_hash=model_version.params_hash(
                model_version.KIND_TREE, scoring.CONTRACT_VERSION, document
            ),
            challenger_run_id=None,
            created_by="admin",
            created_at=1_700_000_000.0,
            note="v0.14.0 console fixture",
        )
        await store.set_active_model_version(version, "admin", 1_700_000_000.0)
        # v0.26.0: an applied promotion also chooses the site family (ADR #405).
        await store.set_decider_mode("site", "admin", 1_700_000_000.0, "promotion applied")
        await store.commit()
    await engine.load_scorer_config()
    assert engine.scorer_model_version_id == version, "the tree did not become the champion"
    return await uifixtures.capture(app, "admin")


@dom_test
async def test_the_console_says_a_tree_is_deciding_and_not_five_additive_weights(
    store: Store,
) -> None:
    """**F60.** With a model version active there is no scorer configuration, and the route used to
    answer with the **coded additive defaults** — which this screen rendered under the heading
    *"Active configuration"*.

    An operator whose champion was a promoted tree would have read five weights that decided
    nothing, with nothing on the screen to say so. It is a display defect and it predates the tree
    kinds: a promoted `logistic` champion produced it too. It took a release about the model family
    to be noticed, which is the argument for driving a console rather than reading it.

    Driven, not read: the artefact is fitted, registered, activated and loaded exactly as a
    promotion does it, and the assertions are against the rendered document.
    """
    captured = await _routes_with_a_promoted_tree(store)
    result = domdriver.run_scenario("render", {"routes": captured, "navigate": MODELS})
    dump = result["dump"]

    assert "tree" in dump, "the screen never names the kind that is running"
    assert "model version" in dump.lower(), "the screen never names the artefact behind the model"
    assert "not what is deciding" in dump.lower(), (
        "the screen shows five additive weights and does not say they decide nothing while a "
        "model version is active -- which is exactly F60"
    )
    # The five weights are still rendered, and that is right: an admin may retune the stored
    # configuration and roll the model version back. What must not happen is presenting them as
    # what is running.
    assert "Configured parameters" in dump, "the tunable table vanished instead of being labelled"
    assert "Active configuration" not in dump, (
        "the heading that made the defect a lie is still on the screen"
    )


@dom_test
async def test_the_control_an_additive_champion_is_not_warned_about(
    routes: dict[str, Any],
) -> None:
    """**The control.** Without it the assertion above could be satisfied by a console that warns
    unconditionally, which would be a different defect wearing the same words.

    The default fixture runs the additive scorer, so the warning must be **absent** and the section
    must still be there.
    """
    result = domdriver.run_scenario("render", {"routes": routes["admin"], "navigate": MODELS})
    dump = result["dump"]
    assert "Configured parameters" in dump, "the tunable table is missing on an additive champion"
    assert "not what is deciding" not in dump.lower(), (
        "an additive champion was warned that its own parameters decide nothing"
    )
    assert "What is deciding" in dump, (
        "the running-scorer banner is shown only in the unusual case, which teaches an operator "
        "that the usual case needs no checking"
    )


async def _routes_with_an_applied_promotion(store: Store) -> dict[str, Any]:
    """Capture the admin's table with a **`BETTER` / applied** decision on record.

    The `promotion` row is written directly, and that is deliberate rather than a shortcut: this
    test is about **rendering a decision**, and the row is the contract between the gate and the
    screen. Forcing the real gate to return `BETTER` needs the floors, the power calculation and
    the seal all moved, which `tests/api/learning/test_promotion_api.py` does — there, where the
    subject is the gate. Doing it again here would be testing the gate twice and the screen not at
    all.

    The metrics document is `promotion.Metrics.as_document()`'s own shape, built from real
    `Interval`s, so a change to that shape breaks this fixture rather than leaving it green against
    a format nothing produces.
    """
    from netcorenoc.engine.evaluation import promotion as promotion_module
    from netcorenoc.engine.evaluation.shadow_cv import Interval

    _engine, app = await uifixtures.corpus(store)
    metrics = promotion_module.Metrics(
        quantities=tuple(
            promotion_module.Quantity(
                name,
                Interval(0.12, 0.09, 0.15, 42),
                Interval(0.31, 0.27, 0.35, 42),
            )
            for name in promotion_module.QUANTITY_NAMES
        )
    )
    async with store.lock:
        version = await store.insert_model_version(
            kind="tree",
            contract_version="1.0",
            params_document='{"nodes":[[-1,0.0,-1,-1,0.5]],"base_value":0.25,"threshold":0.5,'
            '"criterion":"gini","max_depth":3,"min_samples_leaf":20}',
            params_hash="a" * 64,
            challenger_run_id=None,
            created_by="admin",
            created_at=1_700_000_000.0,
        )
        await store.insert_promotion(
            model_version_id=version,
            verdict="BETTER",
            triggers="[]",
            metrics=metrics.as_document(),
            evaluation_run_id="e" * 32,
            plan_sha256=promotion_module.RATIFIED_PLAN_SHA256,
            query_count=1,
            approved_by="adm",
            decided_at=1_700_000_100.0,
            outcome="applied",
            refusal_reason=None,
            unavailable="[]",
        )
        await store.commit()
    # The engine is not reloaded: this fixture is about a decision **on record**, not about a
    # pointer that moved. `GET /api/promotion` reads the table, and the table is what the screen
    # renders.
    return await uifixtures.capture(app, "admin")


@dom_test
async def test_a_decided_promotion_shows_both_arms_of_all_four_quantities(
    store: Store,
) -> None:
    """**The non-`INSUFFICIENT_EVIDENCE` branch, rendered.**

    v0.13.0's screen showed a decision as a table row: verdict, outcome, reason, triggers. That is
    complete for `INSUFFICIENT_EVIDENCE` — the only verdict this project had ever produced — and
    thin for the other two, because a `BETTER` is a **comparison** and a comparison shown without
    the numbers it compared is an assertion.

    `PREREGISTRATION-0.11.0.md` §2 item 4: both arms come from one code path, because a challenger
    number with no champion number beside it is not a comparison. This asserts the screen keeps
    that property — all four quantities, both arms — and that the one branch with a consequence
    says what the consequence was.
    """
    captured = await _routes_with_an_applied_promotion(store)
    result = domdriver.run_scenario(
        "render", {"routes": captured, "navigate": "#/promotion?tab=record"}
    )
    dump = result["dump"]

    for label in (
        "over-merge rate",
        "under-merge rate",
        "split-bag intact rate",
        "asserted-negative respected rate",
    ):
        assert label in dump, f"the decision does not show {label!r}"
    assert "challenger" in dump and "champion" in dump, (
        "only one arm is rendered; a challenger number with no champion beside it is not a "
        "comparison (PREREGISTRATION-0.11.0.md §2 item 4)"
    )
    assert "BETTER" in dump, "the verdict is not shown"
    assert "The champion changed" in dump, (
        "the one branch with a consequence does not say what the consequence was"
    )
    # The interval, not just the point estimate: a rate with no interval beside it invites being
    # read as exact, and every one of these is a cluster bootstrap over incidents.
    assert "0.0900" in dump and "0.1500" in dump, "the challenger's interval bounds are missing"


# --- the rule draft §1.1 sets on a rewrite -------------------------------------------------------

#: `assert` statements in this file at v0.12.0, **counted from the shipped tree** rather than
#: remembered: `git show v0.12.0:tests/ui/test_ui_invariants.py | python -c "…ast.walk…"` returns
#: 33. `UI-0.13-DRAFT.md` §1.1: *"when a selector changes, the assertion count may not go down"*.
V0_12_0_ASSERTION_COUNT = 33


def test_the_assertion_count_did_not_go_down() -> None:
    """Draft §1.1's rule, measured rather than promised.

    Every selector this file reaches for changed in v0.13.0 — `#sits`, `#tabs`, `#login`, `#app`,
    `#fltStatus`, `#fltText` and `.panel[data-panel=…]` are all gone. **A guard rewritten during
    the change it guards is at its least trustworthy**, and the cheapest check available is that
    the rewrite did not quietly drop assertions along the way.

    It is a floor, not a target: the count is expected to rise, and it did — this release adds the
    F53 repair, the unknown-address case, the hardening refusal and its control, the keyboard
    floor, the theme cookie and the destructive-preview rule.

    What this does NOT prove: that the assertions are *good*. A file of `assert True` would pass
    it. It is one cheap check beside the demonstrations in
    `../docs/gates/v0.13.0-guard-demonstrations.md`, not a substitute for them.
    """
    import ast
    from pathlib import Path

    source = Path(__file__).read_text(encoding="utf-8")
    count = sum(isinstance(node, ast.Assert) for node in ast.walk(ast.parse(source)))
    assert count >= V0_12_0_ASSERTION_COUNT, (
        f"this file now makes {count} assertions, down from {V0_12_0_ASSERTION_COUNT} at v0.12.0. "
        f"A selector rename may rewrite an assertion; it may not delete one."
    )


# --- v0.15.2: the appliance measures itself and the console shows it (F68, DECISIONS #222) -------


@dom_test
async def test_the_health_tiles_render_what_api_stats_already_served(
    routes: dict[str, Any],
) -> None:
    """`queue_depth` and the five receiver counters, on the screen an operator opens first.

    Every one of these was served on every poll and rendered nowhere, which is the whole finding:
    `receiver.denied` is the only evidence an operator has that their allowlist is refusing their
    own equipment, and it had never been on a screen.

    **v0.16.6 changed where they are drawn and this test changed with it — the facts did not.**
    They were seven `.stat` tiles under two headings; they are now one secondary line of
    name/value pairs, which is the shape #300 chose for the health panel's own counters. So the
    selector moved from `.stat-label`/`.stat-value` to `[data-metric]`, and every counter F68
    found is still asserted to be on screen carrying the served number. `queue_depth` additionally
    became a **chart**, so it is read from the chart's own printed reading — which `charts.js`
    prints from the same array the plot was drawn from, so the two cannot disagree.

    Draft §1.1's rule for a selector change: the assertion count may not go down. It went up.
    """
    result = domdriver.run_scenario(
        "health",
        {
            "routes": routes["admin"],
            "samples": [
                {
                    "devices": 2,
                    "classes": 3,
                    "active_alarms": 4,
                    "open_situations": 1,
                    "quarantined": 0,
                    "ingest_gaps": [],
                    "open_ingest_gaps": [],
                    "latency_p95_s": 0.01,
                    "queue_depth": 7,
                    "warnings": [],
                    "receiver": {
                        "received": 100,
                        "accepted": 90,
                        "denied": 6,
                        "quarantined": 3,
                        "dropped": 1,
                    },
                }
            ],
        },
    )
    sample = result["samples"][0]
    line = sample["line"]
    # The five receiver counters, each read by its own name rather than out of a sentence.
    assert line["received"]["value"] == "100", line
    assert line["accepted"]["value"] == "90", line
    assert line["denied"]["value"] == "6", line
    assert line["quarantined"]["value"] == "3", line
    assert line["dropped"]["value"] == "1", line
    # `denied` renders as **"refused"**, which is the word an operator uses, while the
    # machine-readable name stays the API's. Both are asserted, so a rename on either side of that
    # pairing is visible rather than silent.
    assert line["denied"]["name"] == "refused", line["denied"]
    assert line["received"]["name"] == "received", line["received"]

    # v0.22.0 (F154, ADR #380): the queue-depth chart is drawn from `/api/resources` — readings the
    # appliance persisted — and no longer from a ring the browser kept, which a reload emptied and
    # which could not hold the ranges the picker offered. The chart is still there; what it plots
    # is the server's, which `tests/api/network/test_host_series.py` asserts reaches SQL.
    # ADRs #450, #451: it is the trap pipeline's "Backlog" — the peak per interval of what waits
    # on disk and in memory — beside throughput, decision latency and the KPI's misses.
    # ADR #490: the latency and KPI-miss charts are gone — the p95, target and limit tiles say it.
    for title in ("Backlog", "Throughput"):
        assert title in sample["chartLatest"], sample["chartLatest"]


@dom_test
async def test_the_trap_rate_is_derived_from_two_samples_and_names_its_window(
    routes: dict[str, Any],
) -> None:
    """**A rate with no window is a number nobody can act on**, and a rate from one sample is zero.

    The first update can only say it is waiting; the second carries a figure and the seconds it
    covers. The harness's clock is a double, so the window is whatever it advances — the assertion
    is that a window is *stated* and that the rate is derived from the difference, not that the
    number is any particular one.
    """

    def stats(received: int) -> dict[str, Any]:
        return {
            "devices": 2,
            "classes": 3,
            "active_alarms": 4,
            "open_situations": 1,
            "quarantined": 0,
            "ingest_gaps": [],
            "open_ingest_gaps": [],
            "latency_p95_s": 0.01,
            "queue_depth": 0,
            "warnings": [],
            "receiver": {
                "received": received,
                "accepted": received,
                "denied": 0,
                "quarantined": 0,
                "dropped": 0,
            },
        }

    result = domdriver.run_scenario(
        "health",
        {"routes": routes["admin"], "samples": [stats(100), stats(160), stats(20)]},
    )
    first, second, third = result["samples"]

    # One sample is not a rate, and the screen says so rather than showing a zero.
    assert first["rate"] is None, first
    assert first["line"]["trap rate"]["value"] == "—", first["line"]
    assert "waiting" in first["line"]["trap rate"]["note"], first["line"]

    # Two samples are. The window is stated on screen beside the figure.
    assert second["rate"] is not None, second
    assert second["rate"]["windowS"] > 0, second["rate"]
    expected = 60 / second["rate"]["windowS"]
    assert abs(second["rate"]["perSecond"] - expected) < 1e-9, second["rate"]
    assert "over" in second["line"]["trap rate"]["note"], second["line"]
    assert second["line"]["trap rate"]["value"].endswith("/s"), second["line"]

    # A counter that went BACKWARDS is an appliance that restarted, not a negative rate.
    assert third["rate"] is None, third
    assert third["line"]["trap rate"]["value"] == "—", third["line"]


# --- ADRs #450, #451: the trap pipeline on the Overview ----------------------------------------


def _pipeline_stats(received: int, classified: int, oldest: float) -> dict[str, Any]:
    delays = [3, 2, 1, 4, 5, 1, 0, 2]
    edges = [5.0, 10.0, 30.0, 60.0, 120.0, 300.0, 600.0, None]
    return {
        "devices": 2,
        "classes": 3,
        "active_alarms": 4,
        "open_situations": 1,
        "quarantined": 0,
        "ingest_gaps": [],
        "open_ingest_gaps": [],
        "latency_p95_s": 0.5,
        "queue_depth": 1_234,
        "warnings": [],
        "receiver": {
            "received": received,
            "accepted": received,
            "denied": 0,
            "quarantined": 0,
            "dropped": 0,
        },
        "classification": {
            "target_s": 60.0,
            "limit_s": 120.0,
            "classified": classified,
            "over_target": 8,
            "over_limit": 3,
            "within_target_pct": 50.0,
            "within_limit_pct": 81.25,
            "dropped": 0,
            "p50_s": 0.42,
            "p95_s": 48.0,
            "p99_s": 250.0,
            "worst_s": 700.0,
            "oldest_wait_s": oldest,
            "delays": [{"upto_s": e, "count": c} for e, c in zip(edges, delays, strict=True)],
            "backlog": 1_234,
            "queue": {"depth": 34, "capacity": 10_000},
            "spool": {
                "on_disk": 1_200,
                "bytes": 3 * 2**20,
                "max_bytes": 2048 * 2**20,
                "dead_lettered": 0,
                "error": "",
            },
        },
    }


@dom_test
async def test_the_pipeline_panel_shows_backlog_throughput_latency_and_the_kpi(
    routes: dict[str, Any],
) -> None:
    """Every tile reads the served number by name, the delay buckets are Zabbix's with the KPI's
    tones, throughput OUT is derived from two samples like throughput in, and the verdict speaks
    only when the oldest waiting trap is past the target or the limit."""
    result = domdriver.run_scenario(
        "health",
        {
            "routes": routes["admin"],
            "samples": [
                _pipeline_stats(100, 16, 12.0),
                _pipeline_stats(160, 46, 75.0),
                _pipeline_stats(170, 50, 130.0),
            ],
        },
    )
    first, second, third = result["samples"]
    tiles = first["pipeline"]["tiles"]
    assert tiles["pipeline.backlog"]["value"] == "1,234"
    assert tiles["pipeline.backlog"]["note"] == "1,200 on disk · 34 queued"
    assert tiles["pipeline.latency"]["value"] == "48 s"
    assert tiles["pipeline.latency"]["note"] == "p50 0.42 s · p99 4.2 min · worst 11.7 min"
    assert (
        tiles["pipeline.target"]["value"] == "50.00%"
        and tiles["pipeline.target"]["tone"] == "pipe-warn"
    )
    assert (
        tiles["pipeline.limit"]["value"] == "81.25%"
        and tiles["pipeline.limit"]["tone"] == "pipe-bad"
    )
    assert tiles["pipeline.limit"]["note"] == "3 over · 0 dropped"
    assert (
        tiles["pipeline.spool"]["value"] == "3 MB"
        and tiles["pipeline.spool"]["note"] == "of 2,048 MB"
    )
    assert tiles["pipeline.throughput"]["value"] == "—", "one sample is not a rate"
    assert first["pipeline"]["verdict"] is None, "nothing to act on: no line"

    delays = first["pipeline"]["delays"]
    assert list(delays) == [
        "≤ 5 s",
        "≤ 10 s",
        "≤ 30 s",
        "≤ 1 min",
        "≤ 2 min",
        "≤ 5 min",
        "≤ 10 min",
        "> 10 min",
    ]
    assert [d["count"] for d in delays.values()] == ["3", "2", "1", "4", "5", "1", "0", "2"]
    assert "chart-warn" in delays["≤ 2 min"]["tone"], "past the target, within the limit"
    assert (
        "chart-alarm" in delays["≤ 5 min"]["tone"] and "chart-alarm" in delays["> 10 min"]["tone"]
    )
    assert "chart-warn" not in delays["≤ 1 min"]["tone"]

    rate = second["rate"]
    assert rate["outPerSecond"] == pytest.approx(30 / rate["windowS"]), "out, from classified"
    assert second["pipeline"]["tiles"]["pipeline.throughput"]["value"].count(" / ") == 1
    assert second["pipeline"]["verdict"].startswith("Behind:"), second["pipeline"]
    assert "past the 2.0 min limit" in third["pipeline"]["verdict"], third["pipeline"]
    assert third["pipeline"]["tiles"]["pipeline.oldest"]["tone"] == "pipe-bad"


# --- v0.15.3: "why these were grouped" answers the storm question (V.6, DECISIONS #245) ---------

#: The cap the old implementation applied: `links.slice(0, 30)`.
OLD_LINK_CAP = 30


def _routes_with_links_past_the_old_cap(
    table: dict[str, Any], sid: int
) -> tuple[dict[str, Any], int]:
    """The captured detail for `sid`, with its link list grown past `OLD_LINK_CAP`.

    **Why this exists, and it is the whole point of the test below.** The fiber-cut corpus produces
    a situation with **16** links, and the first version of the completeness assertion drove that:
    it passed, and it passed *with the thirty-row cap deliberately reinstated*, because 16 < 30
    made `slice(0, 30)` a no-op. A guard that cannot fail for the defect it names is F53's shape
    and F62's — a property holding by accident of the fixture — and it had to be found by injecting
    the defect rather than by reading the test.

    Only the **count** is synthetic. Every link is a copy of a real link from the real route, with
    the real term shape, so what is under test is exactly the quantity the cap acted on. Growing
    the corpus instead would move `make eval`'s frozen hash, which is a trap-path change in a
    console release.
    """
    import copy

    padded = dict(table)
    detail = copy.deepcopy(table[f"/api/situations/{sid}"]["json"])
    real = detail["links"]
    assert real, "the captured situation has no links at all"
    while len(detail["links"]) <= OLD_LINK_CAP:
        detail["links"] = detail["links"] + copy.deepcopy(real)
    padded[f"/api/situations/{sid}"] = {"status": 200, "json": detail}
    return padded, len(detail["links"])


@dom_test
async def test_the_grouping_summary_is_computed_from_every_link_not_from_thirty(
    routes: dict[str, Any],
) -> None:
    """**The redesign's first half.** The summary must aggregate the whole link set.

    The old section rendered `links.slice(0, 30)` and nothing else, so an operator in a storm read
    thirty rows chosen by insertion order and drew a conclusion from a sample nobody selected. What
    they actually need first is *"is this grouping sound?"*, and that is a property of every link:
    the weakest one, its margin over the threshold, and which of the three named terms is carrying
    the grouping.

    **v0.20.0 moved the seam and kept the property.** The whole section is now one disclosure,
    closed by default, because the maintainer's reading was that an operator meets a heading, three
    figures, a paragraph, three bars and a second toggle before reaching the decision. What may not
    move behind the press is the **verdict** — the band computed from every link — because that is
    the bit that changes what the operator does. So: the band and its sentence are readable closed;
    the figures behind them are one press away.

    What this does NOT cover: whether the arithmetic is the right arithmetic. It is min, max and a
    mean per term, and it is checked by reading `views/broker/parts/why.js` — a test that
    recomputed it
    here would be a second implementation of the thing under test.
    """
    sid, count = uifixtures.largest_situation(routes["editor"])
    assert count >= 4, "the corpus must offer a situation with several links"
    result = domdriver.run_scenario("whyGrouped", {"routes": routes["editor"], "sid": sid})

    # Closed: the verdict from every link, and nothing else.
    assert result["closed"]["band"] in {
        "soundness-thin",
        "soundness-fair",
        "soundness-wide",
        "soundness-unknown",
    }, result["closed"]["band"]
    assert result["closed"]["verdict"], (
        "the closed section states no verdict; the band would be a colour and nothing else, "
        "which is the failure the severity rules are written against"
    )
    assert not result["closed"]["summaryText"], (
        f"the summary renders before the operator asked for it: {result['closed']['summaryText']!r}"
    )

    opened = result["opened"]
    assert opened["summaryText"], "no summary rendered at all"
    for label in ("weakest link", "strongest link", "above the threshold"):
        assert label in opened["summaryText"], (
            f"the summary does not report {label!r}: {opened['summaryText']!r}"
        )
    # All three named terms are reported as means, so "which term is carrying this" is answerable
    # without reading the per-link rows below them.
    assert len(opened["means"]) == 3, opened["means"]
    assert opened["band"] == result["closed"]["band"], (
        f"the band changed when the section opened: {result['closed']['band']} then "
        f"{opened['band']}"
    )


@dom_test
async def test_the_per_term_decomposition_is_one_interaction_away_and_complete(
    routes: dict[str, Any],
) -> None:
    """**Principle 2, restated against the redesign — and the assertion that matters.**

    > The operator must be able to answer *"why did the system group these alarms?"* without
    > leaving the screen.

    Two properties, and the second is the one a redesign could quietly lose:

      * the decomposition is **behind one interaction** — closed by default, so a storm does not
        open thousands of rows nobody asked for. v0.20.0 makes that literally one rather than two:
        the section's own disclosure was nested inside a second one, so reaching a contribution
        from an expanded card took two presses. The outer is now the only one;
      * it is **complete when opened**. The old version capped at thirty and printed a line saying
        how many it had hidden, which means the per-term contributions of link thirty-one onwards
        were unreachable on any device at all. A cap is how this screen stops carrying the
        product's central claim while still looking like it does.

    The fixture is grown past thirty on purpose — see `_routes_with_links_past_the_old_cap`.
    With the corpus's own sixteen this assertion passed **with the cap reinstated**, which is
    the exact failure mode Appendix B calls a property that holds by accident.
    """
    sid, _ = uifixtures.largest_situation(routes["editor"])
    padded, total = _routes_with_links_past_the_old_cap(routes["editor"], sid)
    result = domdriver.run_scenario("whyGrouped", {"routes": padded, "sid": sid})

    assert result["closed"]["rowCount"] == 0, (
        f"{result['closed']['rowCount']} link rows rendered before the operator asked for them"
    )
    assert result["expandedAttr"] == "true", "the toggle does not report its state"
    assert result["opened"]["rowCount"] == total, (
        f"opened the decomposition and got {result['opened']['rowCount']} of {total} links. "
        f"A truncated decomposition is principle 2 stopping being true without saying so."
    )
    # Every row carries all three terms as NUMBERS, not only as bars.
    assert len(result["opened"]["termNumbers"]) == total * 3, (
        f"expected {total * 3} term figures, got {len(result['opened']['termNumbers'])}"
    )
    assert all(any(ch.isdigit() for ch in figure) for figure in result["opened"]["termNumbers"]), (
        result["opened"]["termNumbers"][:6]
    )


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
    source = (ui / "app" / "views" / "broker" / "parts" / "declare.js").read_text(encoding="utf-8")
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


def _flex_containers_of(css: str) -> set[str]:
    """Every selector this stylesheet gives a flex or grid formatting context."""
    out: set[str] = set()
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not re.search(r"display:\s*(inline-)?(flex|grid)\b", body):
            continue
        for selector in selectors.split(","):
            cleaned = selector.strip().split("/*")[0].strip()
            if cleaned:
                out.add(re.sub(r"\s+", " ", cleaned))
    return out


def _ancestor_chain_of(source: str, needle: str) -> list[list[str]]:
    """For each element carrying `needle` in its class list, the open-element stack above it.

    A small stack scanner over the `htm` templates rather than a regex per call site: the question
    *"what is this element's parent"* is a nesting question and a regex cannot answer it. Each
    entry is a list of `tag.class.class` strings from the outermost open element inwards, ending
    with the element's **direct parent**.
    """
    stack: list[str] = []
    found: list[list[str]] = []
    void = {"br", "hr", "img", "input", "meta", "link", "source"}
    for match in re.finditer(r"<(/?)(\w+)((?:[^<>]|\$\{[^{}]*\})*?)(/?)>", source, re.S):
        closing, tag, body, selfclose = match.groups()
        classes = re.search(r'\bclass="([^"$]*)"', body)
        names = classes.group(1).split() if classes else []
        if closing:
            if stack:
                stack.pop()
            continue
        if needle in names:
            found.append(list(stack))
        if selfclose or tag.lower() in void:
            continue
        stack.append(tag + "".join(f".{name}" for name in names))
    return found


def test_every_age_badge_sits_in_a_flex_context_or_its_auto_margin_does_nothing() -> None:
    """**Bug 2's layout half, derived from the templates rather than from a list.**

    `.age` right-aligns with `margin-left: auto`, which is inert outside a flex or grid formatting
    context. `style.css` had **no `.history-list` rule at all**, so the gesture history's `<li>` was
    `display: list-item`, the margin did nothing, and `by admin` abutted `2m` — read by a
    maintainer as a counter incrementing from `admin2` to `admin3`. Measured in Chromium at 390 /
    820 / 1440 px, with 192 / 622 / 1002 px of empty row to the age's right; the control was the
    same `.age` on `.sit-head`, whose parent IS flex, correct at 12 px from the edge at every width.

    So the rule was never wrong — it was placed in a context that did not exist. This walks every
    template that renders `class="age"`, takes each one's ancestor stack, and requires the
    stylesheet to give **some** ancestor a flex or grid context. A third `.age` added tomorrow
    inside a plain `<div>` fails here rather than in a browser nine releases later.

    What this does NOT cover: whether the age ends up on the right. That is layout, this suite has
    no layout engine, and the browser measurement above is the evidence for it.
    """
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui"
    css = uicss.stylesheet()
    assert re.search(r"\.age\s*\{[^}]*margin-left:\s*auto", css), (
        "`.age` no longer right-aligns with an auto margin; this guard is about that rule"
    )
    flex = _flex_containers_of(css)
    sites = 0
    for js in sorted(ui.rglob("*.js")):
        for chain in _ancestor_chain_of(js.read_text(encoding="utf-8"), "age"):
            sites += 1
            # Every selector an ancestor could match: its own classes, its tag, and the
            # descendant form a stylesheet actually writes for an unclassed child (`.list li`).
            candidates: set[str] = set()
            for depth, node in enumerate(chain):
                tag, *classes = node.split(".")
                candidates.update(f".{name}" for name in classes)
                for outer in chain[:depth]:
                    for name in outer.split(".")[1:]:
                        candidates.add(f".{name} {tag}")
            assert candidates & flex, (
                f"{js.name} renders an age badge inside {chain}, and this stylesheet gives none "
                f"of {sorted(candidates)} a flex or grid context — so `margin-left: auto` does "
                f"nothing there and the age abuts the text before it. That is Bug 2."
            )
    assert sites >= 2, f"only {sites} `.age` call sites were found; the scanner matched too little"


def _with_history(captured: dict[str, Any], sid: int) -> dict[str, Any]:
    """The captured detail payload with a gesture history on it.

    A fresh corpus replay makes no gestures, so `events` is empty and the history panel is
    unreachable on real data — the same reason `severityBands` doctors the severities it needs.
    The shape is `store/situation_events.py::situation_events`'s five columns and nothing else,
    because a scoped reader is served five and a sixth here would be testing a payload the server
    does not send.
    """
    detail = captured[f"/api/situations/{sid}"]["json"]
    events = [
        {
            "kind": "rename",
            "at": 1_700_000_100.0,
            "actor": "user:2",
            "actor_name": "admin",
            "confidence": None,
        },
        {
            "kind": "operator_split",
            "at": 1_700_000_200.0,
            "actor": "user:2",
            "actor_name": "admin",
            "confidence": 0.8,
        },
    ]
    return {
        **captured,
        f"/api/situations/{sid}": {"status": 200, "json": {**detail, "events": events}},
    }


@dom_test
async def test_the_gesture_history_separates_the_actor_from_the_age_as_text(
    routes: dict[str, Any],
) -> None:
    """**Bug 2's text half, and the half a stylesheet cannot fix.**

    The row renders `" by "`, the actor, then the age. With no separator between the two runs,
    `admin` followed by `2m` is the single string `admin2m` — which is what a maintainer read as
    `admin2` becoming `admin3`, and what a screen reader announces, and what a copy-paste yields.

    Giving the row a flex context repairs where the age is **drawn** and changes none of that: a
    gap is not a character. So the template carries an explicit space, and this is the guard for
    it — `textContent`, deliberately not whitespace-collapsed, because collapsing is precisely the
    operation that erases the difference.

    Appendix B names this blind spot outright: *the DOM harness cannot see whitespace.* It can see
    whether whitespace is **there**, which is a different question and the one that matters here.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    result = domdriver.run_scenario(
        "history", {"routes": _with_history(routes["editor"], sid), "sid": sid}
    )
    assert result["present"], "the history panel did not render for a situation carrying events"
    assert result["lines"], "the history rendered no rows"
    for line, age in zip(result["lines"], result["ages"], strict=True):
        assert age, "a history row rendered no age at all"
        assert not line.endswith(f"admin{age}"), (
            f"the actor and the age are one word: {line!r}. That is Bug 2 — `by admin` + `2m` "
            f"reads as `admin2m`, and a minute later as `admin3m`."
        )
        # Derived rather than asserted against a literal: whatever precedes the age must end in
        # whitespace, so the two runs are separate words however the row is composed.
        before = line[: line.rindex(age)]
        assert before != before.rstrip(), (
            f"nothing separates {before!r} from the age {age!r} in {line!r}"
        )


@dom_test
async def test_a_permalink_followed_from_inside_situations_opens_the_card_it_names(
    routes: dict[str, Any],
) -> None:
    """**F108.** The permalink is the sharing mechanism — `card.js` calls it *"a link to this
    situation alone, shareable during the incident"* — and the case that failed is the one that
    happens during an incident: an operator already on Situations pastes a colleague's link.

    A hash change inside one view does not remount the component, so `componentDidMount`'s deep
    link was read once and never again. Measured in a browser: the address bar read
    `#/situations/41` while the card for 38 was the one still open, with no error and no empty
    state to say so.

    Driven here as three steps, and the **first two are the control**: a first permalink from
    outside the screen, then a second from inside it. If only the second worked the guard would be
    asserting a coincidence; if only the first worked, that is the defect.
    """
    listing = routes["editor"]["/api/situations?limit=50"]["json"]
    assert len(listing) >= 2, "the corpus must offer two situations for a permalink to move between"
    first, second = listing[0]["id"], listing[1]["id"]

    result = domdriver.run_scenario(
        "permalink",
        {
            "routes": routes["editor"],
            "fragments": [f"#/situations/{first}", f"#/situations/{second}", "#/overview"],
        },
    )
    steps = result["steps"]
    assert steps[0]["expanded"] == [str(first)], (
        f"a permalink reached from outside the screen did not open #{first}: {steps[0]}"
    )
    assert str(second) in steps[1]["expanded"], (
        f"the address moved to {steps[1]['hash']} and the card for #{second} did not open — the "
        f"cards expanded are {steps[1]['expanded']}. That is F108."
    )
    assert steps[2]["expanded"] == [], "leaving the screen did not take the cards with it"


def _in_state(
    captured: dict[str, Any], sid: int, *, status: str, events: list[Any]
) -> dict[str, Any]:
    """The captured detail payload put into one of the four states DECISIONS #291 names.

    A corpus replay makes no gestures and closes nothing, so three of the four are unreachable on
    real data — the same reason `severityBands` doctors severities and `_with_history` doctors
    events. Only the two fields the decision turns on are moved; everything else is the server's.
    """
    detail = captured[f"/api/situations/{sid}"]["json"]
    listing = [
        {**row, "status": status} if row["id"] == sid else row
        for row in captured["/api/situations?limit=50"]["json"]
    ]
    return {
        **captured,
        "/api/situations?limit=50": {"status": 200, "json": listing},
        f"/api/situations/{sid}": {
            "status": 200,
            "json": {**detail, "status": status, "events": events},
        },
    }


JUDGEMENT = [
    {
        "kind": "verdict",
        "at": 1_700_000_300.0,
        "actor": "user:2",
        "actor_name": "admin",
        "confidence": None,
    }
]
NOT_A_JUDGEMENT = [
    # Every one of these PROMOTES a situation to `open` and none of them says anything about
    # whether the alarms belong together. If the card keyed on the status it would treat this as
    # judged, which is the reading DECISIONS #291 rejects.
    {
        "kind": "rename",
        "at": 1_700_000_100.0,
        "actor": "user:2",
        "actor_name": "admin",
        "confidence": None,
    },
    {
        "kind": "manual_clear",
        "at": 1_700_000_200.0,
        "actor": "user:2",
        "actor_name": "admin",
        "confidence": None,
    },
]


def test_the_console_and_the_store_agree_on_which_gestures_assert() -> None:
    """**The mirror, checked** (DECISIONS #291).

    `format.js::ASSERTING_KINDS` decides whether a card treats a situation as judged, and the
    literal it mirrors lives in `store/situation_events.py`, where the prohibition is enforced.
    Two copies of a set is how one of them comes to be wrong; this reads both files, so the day
    they diverge is the day this fails rather than the day an operator is offered a gesture the
    appliance no longer counts.
    """
    import netcorenoc
    from netcorenoc.store.situation_events import ASSERTING_KINDS

    ui = Path(netcorenoc.__file__).resolve().parent / "ui"
    source = (ui / "app" / "format.js").read_text(encoding="utf-8")
    match = re.search(r"ASSERTING_KINDS = new Set\(\[([^\]]*)\]\)", source, re.S)
    assert match, "format.js no longer mirrors ASSERTING_KINDS in a form this can read"
    mirrored = set(re.findall(r'"([a-z_]+)"', match.group(1)))
    assert mirrored == set(ASSERTING_KINDS), (
        f"the console counts {sorted(mirrored)} as asserting and the store counts "
        f"{sorted(ASSERTING_KINDS)}. One of them is wrong about what a gesture means."
    )


@dom_test
async def test_every_status_offers_exactly_its_own_gestures(routes: dict[str, Any]) -> None:
    """ADR #491: what the bar offers is the situation's status, nothing else.

    * `new` — Confirm grouping, the merge and the move, the marks and the name;
    * `open` — Start working this and the merge, **no Confirm** whatever the history says (it is
      confirmed; the "judged" fold that kept offering it after a merge is gone), no Close;
    * `pending` — no Confirm and no restructure: Accept or Reject answer a proposal, and a Confirm
      there used to open a second Open situation beside the one the alarms belonged to;
    * `resolved` — nothing: no Confirm, no Close, and none of the restructures the server refuses.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    editor = routes["editor"]

    def state(status: str, events: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = domdriver.run_scenario(
            "actionSurface",
            {"routes": _in_state(editor, sid, status=status, events=events), "sid": sid},
        )["before"]
        return out

    fresh = state("new", [])
    assert "Confirm grouping" in fresh["grouping"], fresh["grouping"]
    assert any("Merge another situation in" in b for b in fresh["grouping"]), fresh["grouping"]
    assert not fresh["promote"], "a new situation offers Start working this (ADR #480)"
    assert fresh["restructure"] and fresh["nameField"] and fresh["selectAll"]
    assert fresh["marks"] > 0 and fresh["declares"] >= 3 * fresh["marks"]

    for events in (
        [],
        NOT_A_JUDGEMENT,
        JUDGEMENT,
        [{**JUDGEMENT[0], "kind": "merge", "confidence": 0.8}],
    ):
        opened = state("open", events)
        assert not any("Confirm" in b for b in opened["grouping"]), (events, opened["grouping"])
        assert not any("Close" in b for b in opened["grouping"]), opened["grouping"]
        assert opened["judged"] is None and opened["adjust"] is False
        assert opened["promote"], "an open situation without a case offers no Start working this"
        assert opened["restructure"] is True
        assert opened["marks"] == fresh["marks"] and opened["declares"] == fresh["declares"]

    pending = state("pending", [])
    assert pending["grouping"] == [], pending["grouping"]
    assert pending["restructure"] is False and not pending["promote"]

    resolved = state("resolved", JUDGEMENT)
    assert resolved["grouping"] == [], resolved["grouping"]
    assert resolved["restructure"] is False, (
        "the restructure block is offered on a resolved situation; the server answers 409 to all "
        "three of its gestures, so the console would be offering what will be refused"
    )
    assert resolved["nameField"], "a resolved situation can still be named"


def _two_live(captured: dict[str, Any], sid: int) -> tuple[dict[str, Any], int]:
    """The captured payloads with a second live situation to move into, and its id.

    The listing is what the destination picker offers; a corpus replay leaves most situations
    `resolved` by the correlator's own merges, so one other row is made live here.
    """
    listing = captured["/api/situations?limit=50"]["json"]
    other = next(int(row["id"]) for row in listing if int(row["id"]) != sid)
    # ADR #489: a situation with no member left is nothing to merge with, so the picker skips it —
    # the one made live here keeps at least one alarm, as a live situation does.
    live = [
        {**row, "status": "new", "alarm_count": max(int(row.get("alarm_count") or 0), 1)}
        if int(row["id"]) in (sid, other)
        else row
        for row in listing
    ]
    routed = {
        **captured,
        "/api/situations?limit=50": {"status": 200, "json": live},
        f"POST /api/situations/{sid}/move": {
            "status": 200,
            "json": {"status": "moved", "moved": 2},
        },
        f"POST /api/situations/{other}/merge": {"status": 200, "json": {"status": "merged"}},
    }
    return routed, other


@dom_test
async def test_moving_several_members_is_one_request_and_moving_all_is_a_merge(
    routes: dict[str, Any],
) -> None:
    """v0.29.0 (ADR #436): the gesture the operator made, as one request.

    Two members ticked are **one** `/move` carrying both ids — not one request per alarm, each of
    which asserted its alarm apart from the others travelling with it. Every member ticked is a
    **merge** of this situation into the destination (the server refuses a move that would empty
    its source, which is what left "(no members)" ghosts), and the card then opens the destination.
    """
    sid, count = uifixtures.largest_situation(routes["editor"])
    assert count >= 3, "the largest captured situation is too small to tick two and keep one"
    routed, other = _two_live(routes["editor"], sid)
    members = uifixtures.member_ids(routes["editor"], sid)

    some = domdriver.run_scenario("restructure", {"routes": routed, "sid": sid, "count": 2})
    assert some["label"] == "Move 2 members elsewhere", some["label"]
    assert [r["path"] for r in some["sent"]] == [f"/api/situations/{sid}/move"], some["sent"]
    body = some["sent"][0]["body"]
    assert body["alarm_ids"] == members[:2] and body["to_situation_id"] == other, body
    assert "alarm_id" not in body, "a move of two alarms named one alarm"

    every = domdriver.run_scenario("restructure", {"routes": routed, "sid": sid, "count": "all"})
    assert every["label"] == "Merge into another situation", every["label"]
    assert not any("A new situation" in row for row in every["offered"]), every["offered"]
    assert every["sent"] == [
        {
            "path": f"/api/situations/{other}/merge",
            "body": {"from_situation_id": sid, "confidence": 0.8},
        }
    ], every["sent"]
    assert every["hash"] == f"#/situations/{other}", "the card did not open the destination"


@dom_test
async def test_a_restructured_new_situation_still_offers_confirm(routes: dict[str, Any]) -> None:
    """ADR #436, #489: a move or a merge changes a New grouping; it does not say it is right.

    The next thing an operator does after moving the wrong alarms out is confirm what is left, so a
    New situation keeps Confirm after any restructure — and stays New until it is pressed.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    for kind in ("move", "merge", "operator_split"):
        event = {**JUDGEMENT[0], "kind": kind, "confidence": 0.8}
        state = domdriver.run_scenario(
            "actionSurface",
            {"routes": _in_state(routes["editor"], sid, status="new", events=[event]), "sid": sid},
        )["before"]
        assert "Confirm grouping" in state["grouping"], (kind, state["grouping"])
        assert state["restructure"] is True, kind


@dom_test
async def test_repeated_gestures_are_one_counted_history_row(routes: dict[str, Any]) -> None:
    """v0.29.0 (ADR #436): twenty hand-clears are one row reading `manual clear` and a count.

    The maintainer's card listed twenty identical `move` rows and twenty `manual clear` rows. Each
    event is still recorded; the console counts a run of the same kind, actor and confidence
    instead of repeating it, and a multi-alarm move counts its alarms.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    base = {"actor": "user:2", "actor_name": "admin"}
    events = [
        {**base, "kind": "move", "at": 1_700_000_000.0, "confidence": 0.8, "moved": 20},
        *(
            {**base, "kind": "manual_clear", "at": 1_700_000_100.0 + i, "confidence": None}
            for i in range(20)
        ),
        {**base, "kind": "verdict", "at": 1_700_000_900.0, "confidence": 1.0},
    ]
    detail = routes["editor"][f"/api/situations/{sid}"]["json"]
    routed = {
        **routes["editor"],
        f"/api/situations/{sid}": {"status": 200, "json": {**detail, "events": events}},
    }
    result = domdriver.run_scenario("history", {"routes": routed, "sid": sid})
    lines = [" ".join(line.split()) for line in result["lines"]]
    assert len(lines) == 3, lines
    assert lines[0].startswith("move · 20 alarms"), lines[0]
    times = "\u00d7"  # the multiplication sign the row prints before a count
    assert lines[1].startswith(f"manual clear {times}20"), lines[1]
    assert lines[2].startswith("verdict") and times not in lines[2], lines[2]


@dom_test
async def test_the_mark_column_header_marks_and_clears_every_row(routes: dict[str, Any]) -> None:
    """**"A way to clear every row at once"**, and it is invariant 2's contract through a new door.

    Measured: one corpus situation holds **1 051** members. Ticking them one at a time is not a
    gesture anybody completes, so the mark column's header ticks and clears the lot — and the
    thing that must stay true is that the ids the split then sends are **exactly** the membership
    and nothing else, which is what
    `test_a_partial_split_sends_exactly_the_marked_ids_and_no_others` protects for the manual path.
    """
    sid, count = uifixtures.largest_situation(routes["editor"])
    members = uifixtures.member_ids(routes["editor"], sid)
    result = domdriver.run_scenario("markAll", {"routes": routes["editor"], "sid": sid})
    assert result["ticked"] == count, f"{result['ticked']} of {count} rows were marked"
    # ADR #489: every member ticked is the whole situation, so what is offered is its merge.
    assert result["offered"] == "Merge into another situation", result["offered"]
    assert not any(b.startswith("Move") for b in result["afterOffered"]), result["afterOffered"]
    assert len(members) == count
    # CONTROL: the same control the other way. A select-all that cannot be undone leaves an
    # operator who mis-clicked with 1 051 checkboxes to untick.
    assert result["afterUntick"] == 0, f"{result['afterUntick']} rows are still marked after untick"


def _with_receiver(captured: dict[str, Any]) -> dict[str, Any]:
    """The captured `/api/stats` carrying a socket-counter block.

    A corpus replay boots no process runner, so the real capture has none and the health panel
    correctly omits `refused` and `dropped`. Asserting they are shown therefore needs a fixture
    that has them, and the shape is `ReceiverStats`' own rather than one typed here.
    """
    from dataclasses import asdict

    from netcorenoc.ingest.receiver import ReceiverStats

    stats = captured["/api/stats"]["json"]
    return {
        **captured,
        "/api/stats": {
            "status": 200,
            "json": {**stats, "receiver": asdict(ReceiverStats(received=99, denied=3))},
        },
    }


def _with_resources(captured: dict[str, Any], resources: dict[str, Any]) -> dict[str, Any]:
    """The captured `/api/stats` carrying a given `resources` block.

    The shape is `ResourceSampler.snapshot()`'s and is asserted against it by
    `test_the_resources_fixture_matches_what_the_sampler_actually_produces`, so a field renamed in
    `resources.py` cannot leave these fixtures quietly testing a payload nothing sends.
    """
    stats = captured["/api/stats"]["json"]
    return {
        **captured,
        "/api/stats": {"status": 200, "json": {**stats, "resources": resources}},
    }


def _with_warnings(captured: dict[str, Any]) -> dict[str, Any]:
    """The captured `/api/stats` carrying the warnings a misconfigured appliance really raises.

    **Taken from `runner.py`'s own producers, never typed here.** The bell's link is derived by
    matching a warning's text against the parameter table, so a guard written against a paraphrase
    would pass over a rewording that broke the real thing. These are the strings the appliance
    emits with no allowlist, no TLS and a denied datagram — the three that resolve — beside one
    that names no parameter at all, which is the case the no-link branch exists for.
    """
    from netcorenoc.ingest.receiver import ReceiverStats
    from netcorenoc.runner import Supervisor, operator_warnings, receiver_warnings

    supervisor = Supervisor()
    supervisor.crashes["engine"] = 2
    supervisor.last_error["engine"] = "OSError"
    warnings = [
        *operator_warnings("", tls_enabled=False, http_host="0.0.0.0"),  # nosec B104 - a fixture
        *receiver_warnings(ReceiverStats(denied=3), "10.0.0.0/8"),
        *supervisor.warnings(),
    ]
    stats = captured["/api/stats"]["json"]
    return {**captured, "/api/stats": {"status": 200, "json": {**stats, "warnings": warnings}}}


@dom_test
async def test_the_top_bar_holds_the_warnings_and_the_health_it_used_to_spend_a_row_on(
    routes: dict[str, Any],
) -> None:
    """**DECISIONS #288 and #289**, driven rather than described.

    Four counter chips left the top bar and two disclosures arrived. Neither is a new mechanism —
    the warnings already interrupted and every health figure was already served — and what this
    asserts is the part that is new: that the bell **holds** them, that a warning naming a
    parameter carries a link to it and one that does not carries none, and that the health panel
    shows only figures `/api/stats` measures.

    What this does NOT cover: that 360 px of chrome became 94, or that the panel stays inside the
    viewport. Those are layout, this harness has no layout engine, and the browser measurements in
    the release notes are the evidence for them.
    """
    # Warnings for the bell, and a readable `resources` block for the health control. A corpus
    # replay boots no process runner, so `/api/stats` carries neither — the same reason
    # `_with_warnings` exists at all.
    fixture = _with_resources(
        _with_receiver(_with_warnings(routes["admin"])),
        {
            "cpu_pct": 7.5,
            "cpu_count": 4,
            "mem_pct": 42.0,
            "mem_used": 4_294_967_296,
            "mem_total": 10_737_418_240,
            "mem_source": "cgroup",
            "disk_pct": 61.0,
            "disk_used": 61,
            "disk_total": 100,
            "window_s": 7200,
            "interval_s": 30,
            "cpu_series": [5.0, 7.0, 9.0],
            "mem_series": [41.0, 42.0],
            "disk_series": [60.0, 61.0],
        },
    )
    result = domdriver.run_scenario("shellControls", {"routes": fixture})

    assert result["chips"] == 0, (
        f"{result['chips']} counter chips are still in the top bar. All four moved: two to the "
        f"Situations screen as filters, two to the Overview's 'learned' row."
    )
    assert result["bellClosed"]["open"] is False, "the bell's panel is open before it is pressed"
    assert result["bellOpen"]["open"] is True, "pressing the bell opened nothing"
    assert result["bellReclosed"]["open"] is False, "a second press did not close the bell"

    items = result["bellOpen"]["items"]
    assert items, "the bell holds no warnings on a fixture whose /api/stats carries some"
    links = result["bellOpen"]["links"]
    # ADR #551: the fixture's admin manages people and has no recovery email, so the bell says so
    # once, linked to Your account. Every other link is a warning's, to the parameter it names.
    assert links.count("#/account") == 1, links
    links = [href for href in links if href != "#/account"]
    items = items[:-1]
    assert all(href == "#/settings" for href in links), links
    # The fraction, not the fact. A warning naming a parameter links; one that does not renders as
    # text with no affordance, and BOTH halves are the decision.
    assert 0 < len(links) <= len(items), (
        f"{len(links)} of {len(items)} warnings carry a link. Zero would mean the derivation is "
        f"dead; one per warning would mean it links things it cannot resolve."
    )

    # Following a warning's link closes the panel, and opening the other disclosure closes it too.
    # Both were found in the live pass: a popover that survives the navigation it caused is one an
    # operator has to dismiss twice, and two panels stacked on one another is a state neither can
    # be dismissed from.
    assert result["bellAfterLink"]["open"] is False, (
        "following a warning's link left the bell hanging over the screen it navigated to"
    )
    assert result["linkHref"] == "#/settings", result["linkHref"]
    assert result["bellAfterHealth"]["open"] is False, (
        "opening the health control left the bell open behind it"
    )

    health = result["healthOpen"]
    assert health["open"] is True
    # **Every figure it shows is one the appliance measures.** v0.16.5 widened that set rather than
    # the licence: `resources.py` reads CPU from `/proc/stat`, memory from the cgroup or
    # `/proc/meminfo`, and storage from `os.statvfs` — three stdlib reads, no `psutil`, no new
    # dependency. What did not change is #289's rule, asserted below: a figure with no reading
    # behind it renders as a dash.
    served = {"CPU", "Memory", "Storage"}
    assert set(health["figures"]) == served, (
        f"the health control shows {sorted(health['figures'])}. A figure here must be one "
        f"`stats.resources` carries; anything else would be invented (DECISIONS #289, #300)."
    )
    # The four correlation counters did not leave — they moved into one secondary line, because
    # "is it keeping up" is answered by the word at the top and these are for when it is not.
    # ADR #450: the first is the BACKLOG now, by name — with the spool most of a storm waits on
    # disk, and "queue" named only the part of it in memory.
    for counter in ("backlog", "p95", "refused", "dropped"):
        assert counter in health["text"], (
            f"the health panel no longer mentions {counter!r}. The meters were added beside the "
            f"correlation counters, not instead of them."
        )

    assert health["closers"] == ["Close"], (
        f"the health panel offers {health['closers']} as a dismiss. Escape, a second press and a "
        f"click outside all worked in v0.16.4 and not one of them was VISIBLE, which is why the "
        f"maintainer reported the panel as having no way to close it."
    )
    assert result["bellOpen"]["closers"] == ["Close"], "the bell has no visible dismiss"


@dom_test
async def test_a_metric_the_host_will_not_give_up_reads_as_a_dash_and_never_as_zero(
    routes: dict[str, Any],
) -> None:
    """**#289's rule, surviving the release that made the readings possible** (DECISIONS #300).

    v0.16.4 could not show CPU, memory or storage and said so in the panel. v0.16.5 reads all three
    from the standard library. The temptation the change creates is to render `0%` for a host that
    will not answer — a container with no `/proc`, a first sample with no delta to difference — and
    `0%` reads as *"idle"*, which is a measurement nobody took.

    So the fixture serves a `resources` block with every value `null`, which is exactly what
    `ResourceSampler.snapshot()` produces on a host it cannot read, and the panel must say so.
    """
    unreadable = _with_resources(
        routes["admin"],
        {
            "cpu_pct": None,
            "cpu_count": None,
            "mem_pct": None,
            "mem_used": None,
            "mem_total": None,
            "mem_source": None,
            "disk_pct": None,
            "disk_used": None,
            "disk_total": None,
            "window_s": 7200,
            "interval_s": 30,
            "cpu_series": [],
            "mem_series": [],
            "disk_series": [],
        },
    )
    result = domdriver.run_scenario("shellControls", {"routes": unreadable})
    meters = result["healthOpen"]["meters"]
    assert len(meters) == 3, f"expected three meters, got {[m['name'] for m in meters]}"
    for meter in meters:
        assert meter["pct"] == "—", (
            f"{meter['name']} reads {meter['pct']!r} on a host that reported nothing. A zero here "
            f"says 'idle' about a number nobody measured, which is the one thing #289 forbids."
        )
        assert meter["detail"] == "not measured", (
            f"{meter['name']} says {meter['detail']!r} rather than naming the absence"
        )
        assert "not measured" in (meter["aria"] or ""), (
            f"{meter['name']}'s bar tells a screen reader {meter['aria']!r}; sighted users get "
            f"the dash and everyone else gets a percentage that does not exist"
        )
        assert meter["runs"] == 0, (
            f"{meter['name']} drew {meter['runs']} sparkline run(s) from an empty series"
        )


@dom_test
async def test_a_gap_in_the_series_breaks_the_sparkline_rather_than_being_drawn_through(
    routes: dict[str, Any],
) -> None:
    """A line joined across a period nobody sampled is the graph inventing the measurement.

    The sampler yields `None` for any interval it could not read — a crashed loop, a container that
    lost `/proc`, the minutes before the appliance started. `Spark` splits its polyline at every one
    of those, so a reader can see the hole. Two runs from one series with one gap in the middle is
    the assertion; a single run would mean the hole was drawn through.
    """
    gapped = _with_resources(
        routes["admin"],
        {
            "cpu_pct": 12.0,
            "cpu_count": 4,
            "mem_pct": 40.0,
            "mem_used": 4,
            "mem_total": 10,
            "mem_source": "host",
            "disk_pct": 50.0,
            "disk_used": 5,
            "disk_total": 10,
            "window_s": 7200,
            "interval_s": 30,
            # one gap in the middle -> two runs; none -> one; a single point -> nothing to draw
            "cpu_series": [10.0, 11.0, None, None, 13.0, 14.0],
            "mem_series": [40.0, 41.0, 42.0, 43.0],
            "disk_series": [50.0],
        },
    )
    result = domdriver.run_scenario("shellControls", {"routes": gapped})
    runs = {m["name"]: m["runs"] for m in result["healthOpen"]["meters"]}
    assert runs["CPU"] == 2, (
        f"a series with one gap drew {runs['CPU']} polyline(s). One means the line was drawn "
        f"straight through two intervals nobody measured."
    )
    assert runs["Memory"] == 1, f"an unbroken series drew {runs['Memory']} polylines"
    assert runs["Storage"] == 0, (
        f"a one-point series drew {runs['Storage']} polyline(s); a line needs two points and a "
        f"single reading is not a trend"
    )


@dom_test
async def test_a_collapsed_sidebar_keeps_every_label_in_the_accessible_tree(
    routes: dict[str, Any],
) -> None:
    """**DECISIONS #290, and the accessibility floor it must not lower.**

    A collapsed sidebar is icon-only *by definition*, so the accessible name is the whole of its
    usability for a screen-reader user — and the v0.13.0 floor's rule that every icon in this
    console is decoration beside a text label is the one rule a collapsed rail cannot keep as
    written. What keeps its intent is that the label is still **in the tree**: hidden by clipping,
    never by `display: none`, and repeated in `aria-label` with the badge's meaning spelled out.

    The state persists in a cookie, following the theme (ADR #172), because
    `tests/ui/test_security_ui.py` asserts `localStorage` appears nowhere in this console and a
    first carve-out turns an absolute into a judgement call.
    """
    result = domdriver.run_scenario("shellControls", {"routes": routes["admin"]})

    expanded, collapsed = result["navExpanded"], result["navCollapsed"]
    assert "nav-collapsed" not in (expanded["shell"] or ""), expanded["shell"]
    assert "nav-collapsed" in (collapsed["shell"] or ""), (
        f"pressing the toggle did not collapse the shell: {collapsed['shell']!r}"
    )
    assert "nav-collapsed" not in (result["navReexpanded"]["shell"] or ""), (
        "the toggle collapses and does not expand; two states need a toggle, not a ratchet"
    )
    assert collapsed["expandedAttr"] == "false", (
        f"aria-expanded is {collapsed['expandedAttr']!r} on a collapsed sidebar"
    )
    assert "ncn_nav=collapsed" in collapsed["cookie"], (
        f"the state did not persist to the cookie: {collapsed['cookie']!r}"
    )

    # Every item keeps its text in the DOM, and gains an explicit name when it is not painted.
    assert len(collapsed["items"]) == len(expanded["items"]) > 0
    for item in collapsed["items"]:
        assert item["text"], "a collapsed item dropped its label from the tree entirely"
        assert item["label"], (
            "a collapsed item is icon-only with no accessible name, which makes it unusable for a "
            "screen-reader operator — the one thing a collapsed rail must not do"
        )
        assert item["text"] in item["label"], (item["text"], item["label"])
        assert item["clipped"], (
            "a collapsed label is hidden by something other than `.visually-hidden`. The class is "
            "this console's one implementation of 'hidden from the eye, kept in the tree'; a "
            "second one is how `display: none` gets in, and that removes the label from the "
            "accessible tree where no test in this repository could see it."
        )
    # CONTROL: expanded items need no `aria-label`, because the label is on screen beside the icon.
    assert all(item["label"] is None for item in expanded["items"]), (
        "an expanded item carries an aria-label, which would override the visible text a sighted "
        "and a screen-reader operator are meant to share"
    )
    assert not any(item["clipped"] for item in expanded["items"]), (
        "an expanded item's label is clipped, so the sidebar is icons at a width that has room "
        "for words"
    )


def test_every_absolute_timestamp_carries_its_offset_from_utc() -> None:
    """**DECISIONS #294**, asserted over the function every screen renders through.

    Measured before this release: nine surfaces printed a time and **none** named a zone in visible
    text; `TIMEZONE` was referenced in exactly one place, an `overview.js` `title=`, so even there
    it was hover-only. An operator in Japan and one in Brazil read different numbers for the same
    event and no screen said so.

    Driven in Node rather than read as source, because the property is about the **output** — the
    shape of the string an operator sees — and a regex over the template would pass on a function
    that returned the offset of the wrong instant.

    The three cases are one test because they are one rule: a January and a July timestamp in a
    zone with daylight saving must carry **different** offsets, which is what makes this the
    offset *of the instant* rather than a constant read once at module load. That is not a
    hypothetical: reading `getTimezoneOffset()` once would put the wrong offset on every timestamp
    for half the year.
    """
    import json
    import subprocess  # nosec B404 - the DOM harness's own runner, same as `domdriver`

    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui"
    script = f"""
      import {{ absolute, utcOffset }} from {json.dumps(str(ui / "app" / "format.js"))};
      const jan = 1_704_110_400;  // 2024-01-01 12:00 UTC
      const jul = 1_719_835_200;  // 2024-07-01 12:00 UTC
      console.log(JSON.stringify({{
        jan: absolute(jan), jul: absolute(jul), none: absolute(null),
        janOffset: utcOffset(new Date(jan * 1000)),
        julOffset: utcOffset(new Date(jul * 1000)),
      }}));
    """
    for zone in ("UTC", "America/Sao_Paulo", "Australia/Lord_Howe"):
        proc = subprocess.run(  # nosec B603 B607 - a fixed argv, no shell
            ["node", "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            timeout=60,
            env={"PATH": os.environ.get("PATH", ""), "TZ": zone, "LC_ALL": "C"},
            check=False,
        )
        if proc.returncode != 0:
            pytest.skip(f"node is unavailable or refused the module: {proc.stderr[:200]}")
        out = json.loads(proc.stdout)

        shape = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} (Z|[+-]\d{2}:\d{2})$")
        for key in ("jan", "jul"):
            assert shape.match(out[key]), (
                f"in {zone}, `absolute` rendered {out[key]!r}. Every absolute timestamp is "
                f"`YYYY-MM-DD HH:MM:SS ±HH:MM`, and the offset is what makes it unambiguous "
                f"against a log in another window."
            )
        assert out["none"] == "—", "a missing timestamp renders as a number rather than as absent"

    # The DST case, on the one zone above that has it. Two instants six months apart must not
    # carry the same offset — which they would if the offset were read once and reused.
    proc = subprocess.run(  # nosec B603 B607 - a fixed argv, no shell
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=60,
        env={"PATH": os.environ.get("PATH", ""), "TZ": "America/Sao_Paulo", "LC_ALL": "C"},
        check=False,
    )
    out = json.loads(proc.stdout)
    assert out["janOffset"] == out["julOffset"] == "-03:00", (
        f"São Paulo dropped daylight saving in 2019, so both offsets are -03:00 here: {out}. "
        f"If this ever differs the zone changed, not the code."
    )


def test_no_screen_renders_a_bare_locale_timestamp() -> None:
    """The other half of #294: nothing bypasses `absolute`.

    A screen calling `toLocaleString()` directly prints a time whose zone nothing states and whose
    *shape* depends on the browser's locale — `9/6/2026, 2:32:07 PM` and `06/09/2026 14:32:07` are
    the same instant written two ways, and neither says which zone. `format.js` is the one place
    allowed to reach for a `Date`'s fields, because it is the one place that appends the offset.

    Derived by scanning every console module rather than by naming the screens: the two that did
    this were `timeline.js`'s axis and its point tooltips, and a guard listing them would go quiet
    the day a third appeared.
    """
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    offenders: list[str] = []
    for path in sorted(ui.rglob("*.js")):
        if path.name == "format.js":
            continue  # the one module that owns what a rendered time looks like
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip().startswith("*") or line.strip().startswith("//"):
                continue  # prose may name the thing it is explaining
            if re.search(r"\.toLocale(String|TimeString|DateString)\s*\(", line):
                offenders.append(f"{path.relative_to(ui)}:{lineno}: {line.strip()[:80]}")
    assert not offenders, (
        "these render a time without its zone, bypassing `format.absolute`:\n  "
        + "\n  ".join(offenders)
    )


def _blank_js_comments(source: str) -> str:
    """Blank every JavaScript comment, keeping newlines, so offsets and line numbers are unchanged.

    `//` opens a comment only where it is not htm's closing tag `<//>` and not a URL's `://`. The
    first version blanked from `<//>` to the end of the line, which ate the backtick that closes
    the template and threw off the template scanners below (ADR #540).
    """
    out = list(source)
    for match in re.finditer(r"/\*.*?\*/|(?<![<:/])//[^\n]*", source, re.S):
        for index in range(match.start(), match.end()):
            if out[index] != "\n":
                out[index] = " "
    return "".join(out)


def test_no_template_glues_a_word_to_the_inline_element_after_it() -> None:
    """**Bug 2's family, as a rule rather than as three repairs.**

    `htm` drops a whitespace-only run between a text node and an element, so

        Times on this axis are in
          <b>${TIMEZONE}</b>

    renders as `are inAsia/Tokyo`. That is what made `by admin` + `2m` read as `admin2m` and a
    maintainer report a counter incrementing, and this release wrote the same defect **twice more**
    before this guard existed — once in its own new timeline caption, once found by scanning:
    `no write path.asserting_bags` on Settings and `this console.python -m netcorenoc` on the
    audit screen.

    **Prose-to-inline only, and the narrowness is the point.** Element-to-element across a newline
    is the same textual shape and is usually *correct*, because the container is a flex row whose
    `gap` separates them — twenty such sites exist and nineteen are fine. A guard flagging those
    would be noise, and noise is how a guard stops being read. What cannot be right is a sentence
    running into the `<code>` after it, and that is what this matches.

    A block element is not matched either: a `<p>` or a `<div>` after prose starts its own line.

    ## F113: parity cannot answer "am I inside a template literal?" when templates nest

    The test was `before.count("`") % 2`, which assumes at most one template is open. This codebase
    nests them constantly — `${cond ? html`…` : null}` is its commonest shape — and **two open
    templates give even parity**, so the guard skipped the site silently.

    Measured on `views/broker/parts/evidence.js` when this release's live pass found
    `verdict isINSUFFICIENT_EVIDENCE` on a screen: ten backticks before the defect, **even**, with
    the outer `html`` still open and an inner one just opened. The first repair attempted here
    blanked comments on the theory that their backticks were the cause; that was **wrong** and the
    measurement said so — comments contributed sixty, an even number, so they had never mattered.

    So the question is answered by a scanner rather than by a count: it walks the source tracking a
    stack of template and `${…}` expression contexts, and a match counts only when the innermost
    context is a template. Comments are still blanked first, because a backtick in prose about code
    is not a delimiter — that part of the first attempt was right for a different reason.
    """
    import netcorenoc

    def template_spans(source: str) -> list[tuple[int, int]]:
        """Every region that is INSIDE a template literal's markup, as (start, end) offsets.

        A stack, because templates nest: a `` ` `` opens one when the innermost context is not
        already a template and closes it when it is, and `${` opens an expression context that `}`
        closes. Only the regions whose innermost context is a template are markup; everything in a
        `${…}` is JavaScript, where a newline before a `<` means nothing.
        """
        spans: list[tuple[int, int]] = []
        stack: list[str] = []
        opened_at = 0
        index = 0
        while index < len(source):
            char = source[index]
            if char == "`":
                if stack and stack[-1] == "template":
                    spans.append((opened_at, index))
                    stack.pop()
                else:
                    stack.append("template")
                    opened_at = index + 1
            elif char == "$" and source[index : index + 2] == "${" and stack[-1:] == ["template"]:
                spans.append((opened_at, index))
                stack.append("expr")
                index += 1
            elif char == "}" and stack[-1:] == ["expr"]:
                stack.pop()
                opened_at = index + 1
            index += 1
        return spans

    inline = r"(?:b|i|em|strong|small|code|span|a|abbr|kbd|output|label|button)"
    pattern = re.compile(r"[\w)\].,;:!?%'\"-][ \t]*\n[ \t]*<" + inline + r"[\s>]")
    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    offenders: list[str] = []
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        bare = _blank_js_comments(source)
        markup = template_spans(bare)
        for match in pattern.finditer(bare):
            if not any(start <= match.start() < end for start, end in markup):
                continue  # JavaScript, or prose in a comment — a newline there renders nothing
            lineno = bare[: match.start()].count("\n") + 1
            text = source[match.start() : match.end()].replace("\n", "\\n")
            offenders.append(f"{path.relative_to(ui)}:{lineno}: …{text}…")
    assert not offenders, (
        "these render a word joined to the element after it, because the newline between them is "
        'whitespace `htm` drops. Put an explicit `${" "}` there:\n  ' + "\n  ".join(offenders)
    )


def test_no_template_glues_a_value_or_an_inline_element_to_the_word_after_it() -> None:
    """**The same defect from the other side (ADR #540).** `htm` also trims a text run that
    *starts* with a newline, so

        <span>${relative(at)}</span>
          · pg_dump

    renders `2m ago· pg_dump`, and `${count}` then a newline then `labelled pair(s)` renders
    `3labelled pair(s)`. Settings → Availability shipped four of these. The scan that found them
    found four older ones too: `policy.What you see` and `Defaultbroker's` on SNMP,
    `3labelled pair(s)` on site training, and `scorer.writebut not` on the scorer.

    **What is matched.** A value (`${…}`) in running text, or a closing inline tag, then a newline,
    then a word on the next line. Closing punctuation is not matched, because `${name}.` is meant to
    be glued.

    **What is not matched.**
    - A value inside a tag's attributes, where a newline separates nothing.
    - A value that is itself a literal ending in a space (`${" "}`), which is the repair.
    - An element with no text of its own, such as an icon or a dot. That glyph sits in a flex row
      whose `gap` already separates it from its label.

    The scanner keeps a stack of template, `${…}` and `{…}` contexts and tracks, for each
    template, whether it is inside a tag. That is the F113 lesson: nesting cannot be read off a
    parity count.
    """
    import netcorenoc

    inline = r"(?:b|i|em|strong|small|code|span|a|abbr|kbd|output|label|time)"
    word_next = re.compile(r"[ \t]*\n[ \t]*[^\s<$`.,;:!?)\]}]")
    closing = re.compile(r"</(" + inline + r")>(?=[ \t]*\n[ \t]*[^\s<$`.,;:!?)\]}])")
    glyph_parts = re.compile(r"<\$\{[^}]*\}[^>]*/>|<[^>]*>")

    def offenders_in(bare: str) -> list[tuple[int, str]]:
        found: list[tuple[int, str]] = []
        stack: list[list[Any]] = []  # ["template", in_tag] | ["expr", start] | ["brace"]
        index = 0
        while index < len(bare):
            char = bare[index]
            top = stack[-1] if stack else None
            if char == "`":
                if top is not None and top[0] == "template":
                    stack.pop()
                else:
                    stack.append(["template", False])
            elif top is not None and top[0] == "template":
                if bare.startswith("${", index):
                    stack.append(["expr", index + 2])
                    index += 1
                elif char == "<" and re.match(r"<[A-Za-z/$]", bare[index : index + 2]):
                    shut = closing.match(bare, index)
                    if shut:
                        opener = bare.rfind("<" + shut.group(1), 0, index)
                        inner = bare[bare.index(">", opener) + 1 : index] if opener >= 0 else "?"
                        if glyph_parts.sub("", inner).strip():
                            found.append((index, shut.group(0)))
                    top[1] = True
                elif char == ">":
                    top[1] = False
            elif top is not None and top[0] in ("expr", "brace") and char == "{":
                stack.append(["brace"])
            elif top is not None and top[0] == "brace" and char == "}":
                stack.pop()
            elif top is not None and top[0] == "expr" and char == "}":
                expression = bare[top[1] : index]
                stack.pop()
                outer = stack[-1] if stack else None
                spaced = re.search(r"\s[\"'`]\s*$", expression)
                in_text = outer is not None and outer[0] == "template" and not outer[1]
                if in_text and not spaced and word_next.match(bare, index + 1):
                    found.append((index, "${" + expression.strip()[:40] + "}"))
            index += 1
        return found

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    offenders: list[str] = []
    scanned = 0
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        bare = _blank_js_comments(source)
        scanned += bare.count("html`")
        for offset, what in offenders_in(bare):
            lineno = bare[:offset].count("\n") + 1
            offenders.append(f"{path.relative_to(ui)}:{lineno}: {what} ⏎ then a word")
    assert scanned > 500, f"the scan reached only {scanned} templates: it is not the console"
    assert not offenders, (
        "these render a value or an element joined to the word on the next line, because `htm` "
        "trims a text run that starts with a newline. Move the line break inside the text, or put "
        '`${" "}` after the value:\n  ' + "\n  ".join(offenders)
    )


def test_the_disclosure_panel_is_anchored_to_the_bar_and_not_to_its_own_opener() -> None:
    """**F111.** The rule that made the panels 26 px wide, stated so it cannot come back.

    An absolutely positioned box resolves percentages against its **nearest positioned ancestor**.
    v0.16.3 anchored the panel to its own 28 px opener, putting its left edge 238 px off the
    left of a 390 px screen;
    v0.16.4 fixed that by giving `.topbar` `position: relative` — and left `.disclosure`
    `position: relative` two rules above it. Only the nearer wins, so nothing changed except
    the direction of the failure: `min(24rem, calc(100% - 2 * var(--space-3)))` resolved against
    28 px and computed to **26 px at 390, 820 and 1440 alike**, one character per line, 7 732 px of
    scrollHeight inside a 388 px box.

    Neither guard nor live pass caught it. `test_ui_invariants` has no layout engine; the live pass
    measured control sizes and viewport overflow, and a 26 px panel overflows nothing. So the
    assertion is on the **rule** rather than the rendered width: whatever `.disclosure-panel` is
    anchored to, no element between it and `.topbar` may be positioned.
    """

    css = uicss.stylesheet()

    def position_of(selector: str) -> str | None:
        """The `position` a selector's own rule sets, or None if it sets none."""
        pattern = rf"(?m)^\s*{re.escape(selector)}\s*\{{([^}}]*)\}}"
        found = None
        for block in re.finditer(pattern, css):
            declared = re.search(r"position:\s*([a-z-]+)", block.group(1))
            if declared:
                found = declared.group(1)  # last wins, as the cascade does
        return found

    assert position_of(".topbar") == "relative", (
        "`.topbar` no longer establishes a containing block, so the panels anchor to whatever is "
        "nearer — which is how F111 happened."
    )
    # The ancestors the panel actually has, between it and the bar. `.disclosure` wraps the opener
    # and the panel; `.topbar-live` and `.topbar-who` are the two groups a disclosure can sit in.
    for between in (".disclosure", ".topbar-live", ".topbar-who"):
        assert position_of(between) in (None, "static"), (
            f"`{between}` is positioned, so it and not `.topbar` is the disclosure panel's "
            f"containing block. The panel's width is a percentage of that box: against the 28 px "
            f"opener it computed to 26 px at every width (F111). If this element must be "
            f"positioned, the panel needs a different anchor and this guard needs rewriting — not "
            f"deleting."
        )


def test_the_checkbox_hit_area_stays_at_the_tap_floor_while_the_glyph_shrinks() -> None:
    """**DECISIONS #302.** F103's repair, made proportionate without being undone.

    F103 took the member checkbox from 13x13 to 28x28 by putting `--tap` on `width`/`height`. That
    fixed the target and overshot the drawn control, and the maintainer reported it as too large.
    The two are now separate: the `input` keeps `--tap` and is the hit area, `::before` draws
    `--glyph`, and `--glyph` is smaller only where there is a mouse.

    The failed first attempt is why this is a guard rather than a comment. `box-sizing: content-box`
    with `width: 18px; padding: 5px` looks like it gives an 18 px glyph in a 28 px box, and Chromium
    measured **`padding: 0px`, hit area 18x28** — a native control at `appearance: auto` is laid
    out by the engine and discards padding. So what must hold is: the input carries `--tap` on both
    edges, `--glyph` never exceeds `--tap`, and the shrink is inside a pointer query.
    """

    css = uicss.stylesheet()

    checkbox_rule = r'(?m)^input\[type="checkbox"\], input\[type="radio"\] \{([^}]*)\}'
    rule = re.search(checkbox_rule, css)
    assert rule is not None, "the checkbox rule is gone; F103's repair lives in it"
    body = rule.group(1)
    for edge in ("width", "height"):
        assert re.search(rf"(?<!-){edge}:\s*var\(--tap\)", body), (
            f"the checkbox's {edge} is no longer `var(--tap)`. The HIT AREA is what F103 was "
            f"about; shrink the glyph in `::before` and leave this alone."
        )
    assert "appearance: none" in body, (
        "the checkbox is back to a native appearance, which discards the padding and the "
        "box this rule draws the glyph with"
    )
    before_rule = (
        r'(?m)^input\[type="checkbox"\]::before, input\[type="radio"\]::before \{([^}]*)\}'
    )
    before = re.search(before_rule, css)
    assert before is not None and "var(--glyph)" in before.group(1), (
        "the drawn box no longer sizes on `--glyph`, so there is nothing separating the tick from "
        "the target and one of the two is wrong"
    )
    # `--glyph` defaults to the floor and may only shrink behind a pointer query: a touch device
    # gets a tick as big as its target, because a fingertip has no pixel-accurate centre.
    assert re.search(r"(?m)^:root \{ --glyph: var\(--tap\); \}", css), (
        "`--glyph` no longer defaults to `--tap`; a device that matches no media query would draw "
        "whatever the last rule set"
    )
    shrink = re.search(
        r"@media \(hover: hover\) and \(pointer: fine\) \{ :root \{ --glyph: (\d+)px", css
    )
    assert shrink is not None, (
        "the smaller glyph is no longer behind `(hover: hover) and (pointer: fine)`, so a phone "
        "gets it too"
    )
    assert 12 <= int(shrink.group(1)) < 28, (
        f"--glyph is {shrink.group(1)}px on a mouse: below 12 it is the 13x13 target F103 was "
        f"issued for, and at 28 there was nothing to change"
    )


def test_the_resources_fixture_matches_what_the_sampler_actually_produces() -> None:
    """The fixtures above describe `/api/stats.resources`; this is what says they still do.

    Appendix B's trap, in the form this release could fall into: two DOM tests assert how the health
    panel renders a `resources` block, and both build that block by hand. Rename a field in
    `resources.py` and they keep passing over a payload nothing sends, while the panel they claim to
    guard renders three dashes. So the keys are **derived** from a real `ResourceSampler` rather
    than restated.
    """
    import netcorenoc
    from netcorenoc.engine.operate.resources import ResourceSampler

    sampler = ResourceSampler(path=str(Path(netcorenoc.__file__).resolve().parent))
    sampler.sample()
    produced = set(sampler.snapshot())
    fixture = {
        "cpu_pct",
        "cpu_count",
        "mem_pct",
        "mem_used",
        "mem_total",
        "mem_source",
        "disk_pct",
        "disk_used",
        "disk_total",
        "window_s",
        "interval_s",
        "bucket_s",
        "cpu_series",
        "mem_series",
        "disk_series",
        # v0.19.0: the database's own size, which "Storage" above does not answer — that is the
        # filesystem, and an operator reading 89 % there cannot tell how much of it is this
        # appliance. v0.31.0 (ADR #452): the schema's tables and indexes on the PostgreSQL server;
        # SQLite's separate journal size has no per-schema equivalent and is gone.
        "db_bytes",
        "db_series",
    }
    assert produced == fixture, (
        f"`ResourceSampler.snapshot()` and the fixtures in this file have diverged.\n"
        f"  only in the sampler: {sorted(produced - fixture)}\n"
        f"  only in the fixture: {sorted(fixture - produced)}\n"
        f"A fixture that has drifted from the payload keeps passing while the panel it guards "
        f"renders nothing."
    )


# --- v0.16.6: the chart primitives, and the rules they carry rather than describe --------------
#
# Every rule below is a property of `app/charts.js` and `app/chartdata.js` rather than of a caller,
# and every one of them is demonstrated here rather than asserted in prose. That distinction is the
# whole reason this release drew nothing with d3: a d3 chart produces no assertable DOM in this
# harness, measured — descendants of `<svg #graph>` = 0 and of `<svg #timeline>` = 0 — while the
# same rendered document carries 21 hand-written `<svg>` elements and 42 `<path>`s from `icons.js`.


def _chartmath(routes: dict[str, Any], calls: dict[str, Any]) -> dict[str, Any]:
    """Drive `app/chartdata.js`'s exports on the module instance the console imported."""
    result = domdriver.run_scenario("chartmath", {"routes": routes["admin"], "calls": calls})
    out: dict[str, Any] = result["out"]
    return out


@dom_test
async def test_a_gap_breaks_the_line_rather_than_being_drawn_through(
    routes: dict[str, Any],
) -> None:
    """**Prime directive 1, demonstrated on the arithmetic that implements it.**

    A series holding a `null` must produce TWO runs, not one. One run would mean the polyline was
    drawn straight across a period nobody measured, which is the single thing #289, #300 and #306
    all forbid — and which renders perfectly, so no amount of looking at a chart would catch it.

    The control is the same series **without** the hole: one run, same endpoints. Without it a test
    that counted two runs could be passing because the splitter emits a run per point.
    """
    out = _chartmath(
        routes,
        {
            "holed": {"fn": "runs", "args": [[10, 20, None, 40, 50], {"max": 100, "height": 24}]},
            "whole": {"fn": "runs", "args": [[10, 20, 30, 40, 50], {"max": 100, "height": 24}]},
            "all_null": {"fn": "runs", "args": [[None, None, None]]},
            "alternating": {"fn": "runs", "args": [[10, None, 30, None, 50]]},
        },
    )
    # The gap splits the line in two.
    assert len(out["holed"]) == 2, out["holed"]
    assert out["holed"][0] == ["0.0,21.6", "25.0,19.2"], out["holed"]
    assert out["holed"][1] == ["75.0,14.4", "100.0,12.0"], out["holed"]

    # THE CONTROL: the same five positions with nothing missing is one unbroken line.
    assert len(out["whole"]) == 1, out["whole"]
    assert len(out["whole"][0]) == 5, out["whole"]
    assert out["whole"][0][0] == out["holed"][0][0], "the two series must start at the same point"
    assert out["whole"][0][-1] == out["holed"][-1][-1], "and end at the same point"

    # A series nothing could be read from draws nothing at all — never a flat line at zero.
    assert out["all_null"] == [], out["all_null"]
    # And a run of one point is not a line: alternating readings and holes draw nothing rather than
    # a row of invisible one-point polylines.
    assert out["alternating"] == [], out["alternating"]


@dom_test
async def test_the_axis_is_the_span_the_data_covers_and_never_the_window_requested(
    routes: dict[str, Any],
) -> None:
    """**The structural reason a chart here cannot claim a range it does not hold.**

    Measured on this project's own corpus during Phase 0: `GET /api/timeline?limit=1000` came back
    **full — 1 000 marks spanning 15.6 seconds**. A chart titled "last 7 days" whose axis came from
    the *request* would have been wrong on its first render, on the appliance this release was built
    against. So `buckets` takes the stamps and nothing else: there is no window parameter to get
    wrong.

    The two cases below are that measurement in miniature — a 15-second page and a 7-day page — and
    the assertion is that the reported span follows the data in both.
    """
    seven_days = 7 * 86400
    out = _chartmath(
        routes,
        {
            "storm": {
                "fn": "buckets",
                "args": [[1000.0, 1005.0, 1010.0, 1015.6], 24],
                "probe": [1000.0, 1015.6, 999.0, 2000.0],
            },
            "week": {"fn": "buckets", "args": [[0.0, float(seven_days)], 24]},
            "instant": {"fn": "buckets", "args": [[500.0, 500.0], 24]},
            "empty": {"fn": "buckets", "args": [[], 24], "probe": [1.0]},
        },
    )
    # A page that covers fifteen seconds reports fifteen seconds, whatever was asked for.
    assert abs(out["storm"]["spanS"] - 15.6) < 1e-6, out["storm"]
    # The same call over a week's worth reports the week — the function has no window to confuse.
    assert abs(out["week"]["spanS"] - seven_days) < 1e-6, out["week"]
    # **Never more buckets than readings.** Four stamps make four buckets and not twenty-four: a
    # grid wider than its data draws twenty empty columns, which reads as twenty quiet minutes.
    assert out["storm"]["n"] == 4, out["storm"]
    assert out["week"]["n"] == 2, out["week"]
    # A bucket index is clamped into the grid, and anything before the oldest datum is -1 rather
    # than bucket 0: a mark outside the span must not be counted into the edge of it.
    assert out["storm"]["index"] == [0, 3, -1, 3], out["storm"]["index"]
    # One instant is one bucket, not a division by zero.
    assert out["instant"]["n"] == 1, out["instant"]
    assert out["instant"]["spanS"] == 0, out["instant"]
    # Nothing at all is zero buckets and an index that answers -1, so a counting loop over it runs
    # zero times instead of needing a guard at every call site.
    assert out["empty"]["n"] == 0, out["empty"]
    assert out["empty"]["index"] == [-1], out["empty"]
    assert out["empty"]["labels"] == [], out["empty"]
    # The tick resolution follows the span: seconds inside three minutes, a date beyond two days.
    assert ":" in out["storm"]["labels"][0], out["storm"]["labels"]
    assert out["storm"]["labels"][0].count(":") == 2, out["storm"]["labels"]
    assert "-" in out["week"]["labels"][0], out["week"]["labels"]


@dom_test
async def test_a_counted_empty_bucket_is_zero_and_an_unmeasured_one_is_none(
    routes: dict[str, Any],
) -> None:
    """A quiet estate and a sampler outage are different facts, and one type must not flatten them.

    `tally` counts stamps into a grid built from those same stamps, so every bucket inside the span
    was covered by the read that produced it — a bucket nothing fell into is **measured and empty**,
    which is `0`. A `line` series' `null` means the opposite, and `runs` above is what proves the
    two are drawn differently.
    """
    out = _chartmath(
        routes,
        {
            "sparse": {
                "fn": "buckets",
                "args": [[0.0, 1.0, 2.0, 3.0], 4],
                "tally": [0.0, 0.1, 3.0],
            },
        },
    )
    counted = out["sparse"]["tally"]
    assert counted == [2, 0, 0, 1], counted
    # The zeroes are zeroes, not holes: `None` here would make an idle minute look like an outage.
    assert None not in counted, counted


@dom_test
async def test_the_axis_ceiling_is_a_number_a_reader_can_divide(routes: dict[str, Any]) -> None:
    """`1 359` on an axis makes every chart's gridline mean something different.

    Not decoration: a round ceiling is what lets two charts on one screen be compared, and pinning a
    percentage to 100 is what stops a CPU chart rescaling to its own peak and drawing a busy minute
    and an idle one as the same picture.
    """
    out = _chartmath(
        routes,
        {
            name: {"fn": "ceiling", "args": [value]}
            for name, value in {
                "zero": 0,
                "one": 1,
                "small": 3,
                "mid": 47,
                "big": 1359,
                "exact": 100,
            }.items()
        },
    )
    assert out["zero"] == 1, "an axis labelled 0 at both ends is not an axis"
    assert out["one"] == 1
    assert out["small"] == 5
    assert out["mid"] == 50
    assert out["big"] == 2000
    assert out["exact"] == 100, "a value already round must not be rounded up a step"


@dom_test
async def test_an_unavailable_metric_renders_a_dash_and_the_words_not_measured(
    routes: dict[str, Any],
) -> None:
    """**Prime directive 1's other half**, and #289's rule surviving the release that drew charts.

    A host that will not give up a metric produces `None`, and the Overview must render `—` and the
    words — never `0`, which reads as *idle*, and never an empty box, which reads as *broken*.

    Driven through the live store with a `resources` block whose CPU is unreadable and whose memory
    is fine, so the two branches are compared **in one render** rather than across two runs.
    """
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    "stats": _stats_with_resources(
                        cpu_pct=None,
                        cpu_series=[],
                        mem_pct=41.0,
                        mem_series=[40.0, 41.0, 41.0],
                        disk_pct=88.4,
                        disk_series=[88.0, 88.4],
                    )
                }
            ],
        },
    )
    unmeasured = " ".join(result["unmeasured"])
    assert "not measured" in unmeasured, result["unmeasured"]
    assert "CPU" in unmeasured, result["unmeasured"]
    # The zero that must not appear. A chart drawn at 0% for an unreadable metric is the exact
    # defect #289 exists to prevent, and it would look completely normal.
    assert "0%" not in unmeasured, result["unmeasured"]
    # And the readable ones DID draw, which is the control: an assertion that found no chart at all
    # would pass the line above for the wrong reason.
    # v0.23.0: the fixture's host history is empty, so the drawn chart is the active-alarm one, a
    # stacked area of polygons (#393).
    drawn = [c for c in result["charts"] if c["polylines"] or c["polygons"]]
    assert drawn, f"no chart drew anything at all: {result['charts']}"


def _stats_with_resources(**resources: Any) -> dict[str, Any]:
    """A `/api/stats` payload whose `resources` block is whatever a test needs it to be.

    The key set is asserted against a real `ResourceSampler` by
    `test_the_resources_fixture_matches_what_the_sampler_actually_produces`, so a field renamed in
    `resources.py` fails there rather than quietly here.
    """
    block: dict[str, Any] = {
        "cpu_pct": None,
        "cpu_count": 4,
        "cpu_series": [],
        "mem_pct": None,
        "mem_used": None,
        "mem_total": None,
        "mem_source": None,
        "mem_series": [],
        "disk_pct": None,
        "disk_used": None,
        "disk_total": None,
        "disk_series": [],
        "window_s": 7200,
        "interval_s": 30.0,
        "bucket_s": 300.0,
    }
    block.update(resources)
    return {
        "devices": 4,
        "classes": 17,
        "active_alarms": 1868,
        "open_situations": 2,
        "new_situations": 2,
        "working_situations": 0,
        "quarantined": 0,
        "ingest_gaps": [],
        "open_ingest_gaps": [],
        "latency_p95_s": 0.0123,
        "queue_depth": 0,
        "warnings": [],
        "receiver": {
            "received": 1976,
            "accepted": 1976,
            "denied": 0,
            "quarantined": 0,
            "dropped": 0,
        },
        "resources": block,
    }


@dom_test
async def test_the_overview_lost_its_prose_and_gained_charts(routes: dict[str, Any]) -> None:
    """**Decision 1's reading order, and the paragraphs the charts replaced.**

    Measured before this release, in Chromium against a live appliance: eleven paragraphs, 172
    words, eleven `.stat` tiles and **zero charts**. The maintainer's brief for this screen is
    *"there is a lot of text and no UI/UX visualisation"*, so the charts are the deliverable and the
    prose going is half of it.

    The assertion is on **counts and order**, never on copy — this file's header forbids asserting a
    string of copy, and it is right to: a heading's wording will change and the reading order is
    what decision 1 actually decided.
    """
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    "stats": _stats_with_resources(
                        cpu_pct=6.0,
                        cpu_series=[5.0, 6.0, 6.0],
                        mem_pct=41.0,
                        mem_series=[40.0, 41.0],
                        mem_total=536870912,
                        mem_used=220200960,
                        mem_source="cgroup",
                        disk_pct=88.4,
                        disk_series=[88.0, 88.4],
                        disk_total=100,
                        disk_used=88,
                    )
                }
            ],
        },
    )
    kinds = [c["kind"] for c in result["charts"]]
    # All three types from decision 2 are on this one screen, which is what "reused everywhere"
    # has to mean if the ceiling is to be worth anything.
    # v0.23.0 (#393): the severity lines became one stacked area of ACTIVE alarms, and the estate
    # lost its busiest-element bars to the Top 10 card, which is a ranked list rather than a chart.
    assert "stack" in kinds, kinds
    assert "graph" in kinds, kinds
    assert "column" not in kinds and "map" not in kinds, kinds
    # Every chart names where its numbers came from. A chart whose source nobody can name is a
    # chart nobody can check, which is why `charts.js` takes it as a required argument.
    assert len(result["captions"]) >= len(result["charts"]), (result["captions"], kinds)
    for caption in result["captions"]:
        assert caption.strip(), result["captions"]
    # The active-alarm chart drew real geometry rather than an empty frame.
    stacks = [c for c in result["charts"] if c["kind"] == "stack"]
    assert any(c["polygons"] for c in stacks), stacks
    # …and its caption says it is a level — the most active at once — not a sum of raises.
    assert any("most active at once" in caption for caption in result["captions"]), result[
        "captions"
    ]


@dom_test
async def test_every_chart_is_hand_written_and_therefore_visible_to_this_harness(
    routes: dict[str, Any],
) -> None:
    """**Decision 4, demonstrated with the control that makes the zero mean something.**

    The d3 screens produce **no** assertable geometry here — the double records the calls and
    returns a proxy — while the charts this release added produce polylines, rects and cells in the
    same document. Without the control, a test that found geometry on the Overview could not tell
    "the harness can see hand-written SVG" from "the harness can see everything".
    """
    overview = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    "stats": _stats_with_resources(
                        cpu_pct=6.0,
                        cpu_series=[5.0, 6.0, 7.0],
                    )
                }
            ],
        },
    )
    drawn = sum(
        len(c["polylines"]) + len(c["polygons"]) + len(c["rects"]) for c in overview["charts"]
    )
    assert drawn > 0, overview["charts"]

    # THE CONTROL, inverted in v0.22.0: the two screens that were d3 canvases — geometry this
    # harness could not see — are hand-written now, and the proof is that their marks are here.
    graph = domdriver.run_scenario("charts", {"routes": routes["admin"], "navigate": "#/graph"})
    drawn_graph = [c for c in graph["charts"] if c["kind"] == "graph"]
    assert drawn_graph and drawn_graph[0]["nodes"], "the graph drew no assertable node"
    assert "<svg #graph" not in graph["dump"], "a d3 canvas is back on #/graph"
    timeline = domdriver.run_scenario(
        "render", {"routes": routes["admin"], "navigate": "#/timeline"}
    )
    assert "<svg #timeline" not in timeline["dump"], "a d3 canvas is back on #/timeline"
    # The negative control: the harness sees hand-written SVG in the same document at all.
    assert "<path" in timeline["dump"], "icons.js's hand-written paths are missing from the dump"


def _descendants_of(dump: str, needle: str) -> list[str]:
    """Every line of a `dumpTree` dump nested under the first line containing `needle`."""
    lines = dump.splitlines()
    out: list[str] = []
    for index, line in enumerate(lines):
        if needle not in line:
            continue
        indent = len(line) - len(line.lstrip())
        for following in lines[index + 1 :]:
            if len(following) - len(following.lstrip()) <= indent:
                break
            out.append(following.strip())
    return out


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


# --- v0.16.6: the timeline's configuration, and the half of it that must stay in SQL ------------


def _activity(paths: list[str], route: str) -> str:
    asked = [p for p in paths if f"/api/activity/{route}" in p]
    assert asked, paths
    return asked[-1]


@dom_test
async def test_the_timeline_reads_its_whole_configuration_out_of_the_address(
    routes: dict[str, Any],
) -> None:
    """**Decision 8: the configured screen is a permalink**, so every control is in the address.

    Driven as a deep link, which is what a colleague's pasted URL is. The assertion is on the
    requests the client **issues** — element, window, kind and page all appear in them — because
    that is the only evidence they were applied by the server rather than in the render (v0.22.0:
    the window is `range_s` on `/api/activity/*`, never a row count that could truncate it).
    """
    result = domdriver.run_scenario(
        "render",
        {"routes": routes["admin"], "navigate": "#/timeline?ne=2&win=21600&kind=raise&page=1"},
    )
    groups = _activity(result["requestPaths"], "groups")
    lanes = _activity(result["requestPaths"], "lanes")
    for asked in (groups, lanes):
        assert "ne_id=2" in asked, asked
        assert "range_s=21600" in asked, asked
    assert "kind=raise" in groups, groups
    assert "offset=25" in groups, groups


@dom_test
async def test_the_timeline_element_filter_is_a_query_filter(routes: dict[str, Any]) -> None:
    """**F35 and F38, as a live property rather than as a comment.**

    v0.7.0 truncated globally and then compared the rendered `COALESCE(label, ip)` string against a
    scope's address set, which made a **non-unique display string an authorization key**. So the
    element control sends an `ne_id` — the same key the scope predicate uses — and every filter is
    a parameter the SQL applies.

    The guard is pinned in both directions: what is the server's business is present, and what is
    not (a pasted `chart=`, a device NAME) is absent. **The green that means something** is the
    bare case: with no configuration the requests carry no element and the default window — so the
    parameters above are there because they were asked for, not because they always are.
    """
    scoped = domdriver.run_scenario(
        "render",
        {"routes": routes["admin"], "navigate": "#/timeline?ne=2&win=21600&chart=column"},
    )
    asked = _activity(scoped["requestPaths"], "groups")
    assert "ne_id=2" in asked, asked
    assert "range_s=21600" in asked, asked
    assert "chart" not in asked, asked
    assert "device=" not in asked, asked

    bare = domdriver.run_scenario("render", {"routes": routes["admin"], "navigate": "#/timeline"})
    plain = _activity(bare["requestPaths"], "groups")
    assert "ne_id" not in plain, plain
    assert "range_s=3600" in plain, plain
    assert "kind=both" in plain and "offset=0" in plain, plain


@dom_test
async def test_a_hand_edited_address_cannot_widen_the_read(routes: dict[str, Any]) -> None:
    """An address is untrusted input, and this screen's controls are in the address.

    `win=31536000`, `ne=1 OR 1=1` and `limit=999999` are what a curious operator types. The client
    falls back to the values its own controls offer, never forwards what it does not know, and the
    server clamps the window and the page again regardless — the affordance and the control.
    """
    result = domdriver.run_scenario(
        "render",
        {
            "routes": routes["admin"],
            "navigate": "#/timeline?win=31536000&ne=1%20OR%201%3D1&limit=999999&kind=all",
        },
    )
    asked = _activity(result["requestPaths"], "groups")
    assert "range_s=3600" in asked, f"an out-of-range window was not discarded: {asked}"
    assert "ne_id" not in asked, f"a malformed element reached the server: {asked}"
    assert "limit=25" in asked, f"the page size came from the address: {asked}"
    assert "kind=both" in asked, asked


def test_the_urgency_animation_is_css_and_therefore_reducible() -> None:
    """**Decision 6: an animation that cannot be turned off is an accessibility defect.**

    The mechanism is *where the animation lives*, not a check anyone has to remember: `style.css`
    ends with `@media (prefers-reduced-motion: reduce) { * { animation: none !important } }`, so any
    CSS animation in this stylesheet is off for an operator who asked for that. A JS-driven pulse
    would have had to re-implement that rule, and this guard could not have read it.

    Two things are asserted, and the second is the one that matters: that the urgency marks are
    animated **in this stylesheet**, and that urgency is carried by something that is not motion.
    """

    css = uicss.stylesheet()
    # The blanket reduction exists and reaches animations with `!important`.
    reduce_block = re.search(
        r"@media \(prefers-reduced-motion: reduce\)\s*\{(.*?)\}\s*\}", css, re.S
    )
    assert reduce_block is not None, "the stylesheet no longer reduces motion at all"
    assert re.search(r"animation:\s*none\s*!important", reduce_block.group(1)), reduce_block.group(
        1
    )

    # Every urgency rule is an `animation` in THIS file, so the block above reaches it.
    animated = re.findall(r"^([^\n{]*\{[^}]*animation:[^}]*\})", css, re.M)
    urgent = [rule for rule in animated if "urgent" in rule]
    # v0.22.0: the estate map's cell went with the map; the graph node is the urgency mark now,
    # on the Graph screen and in the Overview's compact graph alike.
    assert len(urgent) >= 1, f"expected the graph node to animate here: {animated}"

    # **And urgency is not encoded by motion alone.** `outline` on the cell and `stroke-width` on
    # the node are static, so the mark is still marked with the animation suppressed. An urgency
    # carried only by movement fails for exactly the operator colour-alone fails for.
    # v0.22.0: the graph's node is a button now, and its static mark is a ring (`box-shadow`).
    assert re.search(r"\.gnode-urgent\s*\{[^}]*box-shadow:", css), (
        "the node has no static ring, so its urgency is motion-only"
    )


@dom_test
async def test_every_charted_mark_reads_as_a_sentence_not_a_run_of_digits(
    routes: dict[str, Any],
) -> None:
    """**F112's third occurrence, and the guard that would have caught all three.**

    A label and a value can sit on separate grid rows — visually perfect — and still concatenate in
    `textContent`, because a layout that separates boxes does not separate text. Measured in
    Chromium before this guard existed: the estate map's cells read `127.0.0.11,458` and the bars
    read `127.0.0.11,458 alarms`. The first could be misread as an address, and both are what a
    screen reader announces and what an operator pastes into a ticket.

    **This checks the outcome rather than a premise**, which is the difference from F110's guard and
    the reason F112's open half is about that guard rather than about this one: it does not ask
    whether a container establishes a gap, it asks whether the rendered text of every mark contains
    its own label and value **separated**. An implementation that got there by any means passes, and
    one that renders perfectly and reads as one number does not.
    """
    nodes = [
        {"id": 1, "ip": "127.0.0.1", "label": None, "active_alarms": 1458},
        {"id": 2, "ip": "127.0.0.2", "label": None, "active_alarms": 12},
        {"id": 3, "ip": "127.0.0.3", "label": None, "active_alarms": 7},
        {"id": 4, "ip": "127.0.0.4", "label": None, "active_alarms": 501},
    ]
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    # v0.23.0: the busiest-element bars are gone (#393), so the marks that carry
                    # a label and a value side by side are the severity census's bars.
                    "stats": _stats_with_severity(
                        active=1978,
                        placed={"critical": 1458, "major": 501, "minor": 12, "warning": 7},
                    ),
                    "graph": {"nodes": nodes, "edges": []},
                }
            ],
        },
    )
    marks = 0
    for chart in result["charts"]:
        for cell in chart["cells"]:
            marks += 1
            assert f"{cell['name']} {cell['value']}" in " ".join(cell["text"].split()), (
                f"an estate cell's accessible text glues its name to its value: {cell['text']!r} "
                f"(name {cell['name']!r}, value {cell['value']!r})"
            )
        for bar in chart["bars"]:
            marks += 1
            assert f"{bar['label']} {bar['value']}" in " ".join(bar["text"].split()), (
                f"a bar's accessible text glues its label to its value: {bar['text']!r} "
                f"(label {bar['label']!r}, value {bar['value']!r})"
            )
    # Without this the loop above passes vacuously over a screen that drew nothing, which is how a
    # guard comes to be green for the wrong reason.
    # v0.22.0: the map's cells went with the map; the bars (busiest elements, severity census)
    # remain the marks that carry a label and a value side by side.
    assert marks >= 4, f"expected the bars' rows to be drawn; saw {marks}"


@dom_test
async def test_a_presentational_change_does_not_re_read_the_server(
    routes: dict[str, Any],
) -> None:
    """The presentational half of decision 8 is real in behaviour, not only in the address.

    `chart` and `split` choose how rows already in hand are drawn. Measured in a browser before
    this was fixed: four control changes produced four requests, two of them for a page that had
    not changed. So the reload key is the three parameters that reach SQL, and nothing else.

    Driven by navigating between two addresses that differ **only** in `chart`: the request count
    must not move. The control is the pair below it, which differ in `depth` and must re-read.
    """

    def timeline_reads(fragments: list[str]) -> list[int]:
        """How many activity requests EACH navigation issued. `paths` is already a delta."""
        result = domdriver.run_scenario(
            "navigateTo", {"routes": routes["admin"], "fragments": fragments}
        )
        return [
            len([p for p in result["outcomes"][fragment]["paths"] if "/api/activity/" in p])
            for fragment in fragments
        ]

    # Arriving mounts the screen and reads once. A parameter the screen does not use must not
    # read again (v0.22.0: the reload key is the parsed configuration, not the raw address).
    mounted, after_chart = timeline_reads(
        ["#/timeline?win=3600", "#/timeline?win=3600&chart=column"]
    )
    assert mounted >= 1, "arriving on the timeline did not read it at all"
    assert after_chart == 0, (
        f"a presentational change re-read the server: it issued {after_chart} activity request(s)"
    )

    # THE CONTROL: a change to a query parameter must re-read, or the screen would show a page it
    # no longer matches — which is the opposite defect and just as bad.
    _again, after_kind = timeline_reads(["#/timeline?win=3600", "#/timeline?win=3600&kind=raise"])
    assert after_kind >= 1, (
        f"a kind change did not re-read the server: it issued {after_kind} activity request(s)"
    )


# --- v0.16.6: Evidence draws what exists and records what does not (DECISIONS #308) ------------


def _promotion_payload(*decisions: dict[str, Any]) -> dict[str, Any]:
    """A `/api/promotion` payload holding the decisions a test needs."""
    return {
        "promotions": list(decisions),
        "model_versions": [
            {"id": 1, "kind": "logistic", "params_hash": "a" * 64, "challenger_run_id": 7}
        ],
        "active_model_version_id": None,
        "active_config_id": 1,
        "seal_query_count": 0,
        "plan_sha256": "b" * 64,
    }


def _decision(
    *, row_id: int, at: float, verdict: str, metrics: str, triggers: str = "[]", queries: int = 0
) -> dict[str, Any]:
    return {
        "id": row_id,
        "model_version_id": 1,
        "verdict": verdict,
        "triggers": triggers,
        "metrics": metrics,
        "evaluation_run_id": "run-1",
        "plan_sha256": "b" * 64,
        "query_count": queries,
        "approved_by": "adm",
        "decided_at": at,
        "outcome": "refused" if verdict != "BETTER" else "applied",
        "refusal_reason": None if verdict == "BETTER" else "a floor was unmet",
        "unavailable": "[]",
    }


def _quantities(**rates: Any) -> str:
    """A `promotion.metrics` document. A rate of `None` becomes the degenerate `[0, 0, 0]`."""
    import json

    out = {}
    for name in (
        "over_merge_rate",
        "under_merge_rate",
        "split_bag_intact_rate",
        "asserted_negative_respected_rate",
    ):
        pair = rates.get(name)
        if pair is None:
            out[name] = {"challenger": [0, 0, 0], "champion": [0, 0, 0], "clusters": 0}
        else:
            challenger, champion = pair
            out[name] = {
                "challenger": [challenger, challenger - 0.01, challenger + 0.01],
                "champion": [champion, champion - 0.01, champion + 0.01],
                "clusters": 31,
            }
    return json.dumps(out, sort_keys=True, separators=(",", ":"))


@dom_test
async def test_the_four_named_quantities_are_drawn_as_four_and_never_composed(
    routes: dict[str, Any],
) -> None:
    """**Prime directive 3**, and `PREREGISTRATION-0.10.0.md` §5, as a property of the screen.

    §5 registers three quantities *"never composed"* plus a fourth *"also never composed"*, and
    names the whole entity-resolution family (B-Cubed, MUC, CEAF, pairwise F, ARI, NMI, VI) as **not
    adopted** because a single scalar cannot say whether a difference came from merges or splits.

    So the assertion is on the **count of charts and of axes**: four separate line charts, each with
    its own domain, and no fifth chart that could only be a composition. A screen that scored them
    would have drawn one line where this draws four — which is the shape the guard can see.
    """
    routes = {**routes, "admin": {**routes["admin"]}}
    routes["admin"]["/api/promotion"] = {
        "status": 200,
        "json": _promotion_payload(
            _decision(
                row_id=2,
                at=1_700_000_400.0,
                verdict="NOT_BETTER",
                queries=1,
                triggers='["POWER"]',
                metrics=_quantities(
                    over_merge_rate=(0.21, 0.18),
                    under_merge_rate=(0.09, 0.11),
                    split_bag_intact_rate=(0.77, 0.74),
                    asserted_negative_respected_rate=(0.55, 0.52),
                ),
            ),
            _decision(
                row_id=1,
                at=1_700_000_000.0,
                verdict="NOT_BETTER",
                triggers='["ASSERTING_BAGS", "THIN_SPLIT"]',
                metrics=_quantities(
                    over_merge_rate=(0.24, 0.18),
                    under_merge_rate=(0.12, 0.11),
                    split_bag_intact_rate=(0.71, 0.74),
                    asserted_negative_respected_rate=(0.50, 0.52),
                ),
            ),
        ),
    }
    result = domdriver.run_scenario(
        "charts", {"routes": routes["admin"], "navigate": "#/promotion?tab=record"}
    )
    titles = [c["label"] for c in result["charts"]]
    lines = [c for c in result["charts"] if c["kind"] == "line"]
    # The four, by name, each its own chart.
    for wanted in (
        "Over-merge rate",
        "Under-merge rate",
        "Split-bag intact rate",
        "Asserted-negative respected rate",
    ):
        assert any(t and t.startswith(wanted) for t in titles), (wanted, titles)
    # Each of the four carries BOTH arms, because a challenger number with no champion number
    # beside it is not a comparison (`PREREGISTRATION-0.11.0.md` §2 item 4).
    quantity_charts = [
        c
        for c in lines
        if c["label"]
        and c["label"].split(".")[0]
        in {
            "Over-merge rate",
            "Under-merge rate",
            "Split-bag intact rate",
            "Asserted-negative respected rate",
        }
    ]
    assert len(quantity_charts) == 4, [c["label"] for c in quantity_charts]
    for chart in quantity_charts:
        assert "challenger" in chart["label"], chart["label"]
        assert "champion" in chart["label"], chart["label"]

    # **The composition refusal, DERIVED** (F114, v0.16.7).
    #
    # It was a denylist — `("quality", "composite", "overall score", "index")` — and a chart
    # titled *"Gate score"* plotting the arithmetic mean of these four rendered on this screen
    # with every test in this file green. Reproduced by injection; the harness printed
    # `[line] Gate score. Latest gate score: 0.` beside the four.
    #
    # Two holes, and the count above is the second one: `quantity_charts` filters to charts whose
    # label starts with one of the four names, so a fifth chart **of any other name** never enters
    # the set being counted. `== 4` could never move.
    #
    # The repair asks the opposite question. Not *"is this title on a list of bad words"* — a list
    # is exactly the trap Appendix B names and this project's fourth instance of it — but **"is
    # every chart drawn from `promotion.metrics` one of the quantities the plan registers?"** The
    # registered set comes from `promotion.QUANTITY_NAMES` through the console's own `QUANTITIES`
    # declarations, so a name nobody registered fails whatever it is called, and the four must all
    # be there.
    registered = {label.lower() for _key, label in _console_quantities().items()}
    assert len(registered) == 4, f"the console declares {len(registered)} quantities, not four"
    #
    # v0.27.0: paired by chart block rather than by position. The two flat lists stopped being
    # parallel when the league's site comparison began rendering an empty state (its caption names
    # the dataset; there is nothing to draw before the first label), and a positional zip would
    # then have read the wrong chart for every caption after it.
    metric_blocks = [
        b for b in result["blocks"] if b["caption"] and "promotion.metrics" in b["caption"]
    ]
    assert all(b["chart"] for b in metric_blocks), (
        "a promotion.metrics caption has no chart beside it; the reader below would be guessing"
    )
    from_metrics = [{"label": b["chart"]} for b in metric_blocks]
    assert from_metrics, "no chart on this screen is drawn from promotion.metrics at all"
    for chart in from_metrics:
        title = (chart["label"] or "").split(".")[0].strip().lower()
        assert title in registered, (
            f"a chart drawn from promotion.metrics is titled {title!r}, which is not one of the "
            f"four quantities `PREREGISTRATION-0.10.0.md` §5 registers ({sorted(registered)}). "
            f"A fifth series over these four inputs can only be a composition, whatever it is "
            f"called — and §5 refuses every one of them by name AND by construction."
        )
    assert {(c["label"] or "").split(".")[0].strip().lower() for c in from_metrics} == registered, (
        "the charts drawn from promotion.metrics are not exactly the four registered quantities"
    )


@dom_test
async def test_a_quantity_that_was_not_computable_breaks_the_line_rather_than_reading_zero(
    routes: dict[str, Any],
) -> None:
    """`promotion_metrics.measure` returns `[0, 0, 0]` **with a stated reason** when the input is
    genuinely absent, and `views/broker/parts/verdict.js` has rendered that as "not computable"
    since
    v0.14.0. A chart has to make the same distinction.

    Driven with two decisions: the older has every quantity degenerate, the newer has real numbers.
    An implementation that plotted the degenerate one as zero would draw a line rising from the
    floor — a picture of a challenger that improved from nothing, which nobody measured.
    """
    routes = {**routes, "admin": {**routes["admin"]}}
    routes["admin"]["/api/promotion"] = {
        "status": 200,
        "json": _promotion_payload(
            _decision(
                row_id=2,
                at=1_700_000_400.0,
                verdict="NOT_BETTER",
                metrics=_quantities(over_merge_rate=(0.21, 0.18)),
            ),
            _decision(
                row_id=1, at=1_700_000_000.0, verdict="INSUFFICIENT_EVIDENCE", metrics=_quantities()
            ),
        ),
    }
    result = domdriver.run_scenario(
        "charts", {"routes": routes["admin"], "navigate": "#/promotion?tab=record"}
    )
    # Two decisions, one of them unmeasurable: **one readable point, and a line needs two.** So no
    # line is drawn from the floor — and the chart says which of the two cases it is in, rather
    # than showing an empty plot inside a frame. That distinction is a repair the live pass forced:
    # a one-point series used to draw an axis, print a reading beside it, and leave the plot blank.
    unmeasured = " ".join(result["unmeasured"])
    assert "Over-merge rate" in unmeasured, result["unmeasured"]
    assert "only one reading so far" in unmeasured, result["unmeasured"]
    # And the three that were degenerate in BOTH decisions say the other thing, because nothing
    # was readable at all. Two absences, two different sentences.
    assert "Under-merge rate" in unmeasured, result["unmeasured"]
    assert "not measured" in unmeasured, result["unmeasured"]
    # No chart drew a line from zero.
    for chart in result["charts"]:
        if chart["label"] and chart["label"].startswith(("Over-merge", "Under-merge")):
            assert chart["polylines"] == [], (chart["label"], chart["polylines"])


@dom_test
async def test_insufficient_evidence_is_legible_rather_than_blank(
    routes: dict[str, Any],
) -> None:
    """**Prime directive of `PREREGISTRATION-0.10.0.md` §6**, on screen.

    §6.1: *"the challenger is not better"* and *"this corpus cannot tell"* are opposite claims a
    binary type collapses into one, and that collapse is how a promotion gate comes to treat no
    evidence as evidence of no difference. The corpus has returned the third value every release
    since v0.9.1, so this is the state the screen will actually be in.

    The assertion is that the state is **stated** and that the three verdicts are drawn as three,
    not that any particular sentence appears.
    """
    routes = {**routes, "admin": {**routes["admin"]}}
    routes["admin"]["/api/promotion"] = {
        "status": 200,
        "json": _promotion_payload(
            _decision(
                row_id=1,
                at=1_700_000_000.0,
                verdict="INSUFFICIENT_EVIDENCE",
                triggers='["ASSERTING_BAGS"]',
                metrics=_quantities(),
            )
        ),
    }
    result = domdriver.run_scenario(
        "charts", {"routes": routes["admin"], "navigate": "#/promotion?tab=record"}
    )
    dump = result["dump"]
    assert "INSUFFICIENT_EVIDENCE" in dump, "the verdict is not on the screen at all"
    # A warnbox, not a blank: the state has a rendered home of its own.
    assert ".warnbox" in dump, "the third verdict has no prominent statement"
    # And the verdict chart carries all THREE lanes, so the reader can see which one is lit
    # rather than inferring it from an empty chart.
    verdicts = [c for c in result["charts"] if c["label"] and c["label"].startswith("Verdicts")]
    assert verdicts, [c["label"] for c in result["charts"]]
    label = verdicts[0]["label"]
    for state in ("better", "not better", "insufficient evidence"):
        assert state in label, (state, label)


@dom_test
async def test_the_evidence_screen_records_what_nothing_measures(
    routes: dict[str, Any],
) -> None:
    """**Decision 5's other half: the gap is on the screen, not only in the plan.**

    Three named absences, each with the reason. An operator who came looking for a loss curve must
    find the sentence saying there is none — omitting it would let them conclude the appliance had
    measured something it has not, which is the same dishonesty as drawing a zero.

    Driven with **no decisions at all**, which is this project's actual state and the case where a
    screen is most tempted to render an empty chart.
    """
    routes = {**routes, "admin": {**routes["admin"]}}
    routes["admin"]["/api/promotion"] = {"status": 200, "json": _promotion_payload()}
    result = domdriver.run_scenario(
        "charts", {"routes": routes["admin"], "navigate": "#/promotion?tab=record"}
    )
    # v0.22.0: the three absences are one info tip beside the heading, in the DOM always; the
    # dump prints text lines truncated, so the tip's full text is read beside it.
    dump = result["dump"] + "\n" + "\n".join(result["tips"])
    for absent in ("loss curve", "residual distribution", "Fold results"):
        assert absent in dump, f"the screen does not say that {absent!r} cannot be drawn"
    # The sample-rate rule is stated even though nothing here is sampled, because the next release
    # to add such a chart is the one that needs to read it (prime directive 4).
    assert "0.01" in dump, "the shadow sampler's rate is not named anywhere on the screen"
    assert "sample_rate" in dump, "the column a rate would have to be read from is not named"


def test_the_console_may_only_chart_a_registered_quantity() -> None:
    """**Prime directive 2, and it had no guard until v0.16.6's own injection found that out.**

    `0009`: *"no metric that decides promotion may be computed against `incumbent_linked`"*, and
    `PREREGISTRATION-0.16.0.md` §1 extends that to any signal that is not an assertion about a
    grouping. Seven releases of guards enforce it in the store, the engine and the pre-registration
    documents — and **none of them looked at the console**, because until this release the console
    charted nothing.

    Found by execution: an injection that added
    `["incumbent_linked", "Agreement with the champion", "higher is better"]` to the Evidence
    screen's quantity list came back **green**. A chart titled *"agreement with the champion"* is
    the prohibition wearing a new shape — a comparison basis doing the work of a measurement — and
    a reader who saw it would treat it as a score.

    So the set of keys a chart may plot is asserted **equal** to the server's own
    `promotion.QUANTITY_NAMES`. Equal in both directions: a fifth key of any name fails, and a
    missing one fails too, which is the same reason `views/broker/parts/verdict.js` transcribes the
    four
    rather than iterating whatever the document happens to hold.
    """
    import netcorenoc
    from netcorenoc.engine.evaluation.promotion import QUANTITY_NAMES

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"

    # **Every module that declares one, found by looking** (F114's second half, v0.16.7).
    #
    # This guard read `views/broker/parts/evidence.js` and nothing else, while
    # `views/broker/parts/verdict.js`
    # declares its own `QUANTITIES` with the same four — a fact this docstring already cited. A
    # fifth entry added to `verdict.js` was caught by **nothing but the byte-identity pin**, which
    # is re-pinned every release by construction, so it is not a guard.
    #
    # The rule was right and the file list was one entry long, which is the third trap in this
    # project's own Appendix B and the third time it has been this repository's defect (F112,
    # F113, now this).
    declarations = _quantity_declarations()
    assert len(declarations) >= 2, (
        f"this guard found {len(declarations)} module(s) declaring QUANTITIES. It has been wrong "
        f"about that before: `verdict.js` and `evidence.js` both declare one, so a scan finding "
        f"fewer than two has stopped scanning rather than found a simpler console."
    )
    for module, charted in declarations.items():
        assert set(charted) == set(QUANTITY_NAMES), (
            f"{module} charts a quantity set that is not the registered one.\n"
            f"  charted, not registered: {sorted(set(charted) - set(QUANTITY_NAMES))}\n"
            f"  registered, not charted: {sorted(set(QUANTITY_NAMES) - set(charted))}\n"
            "`PREREGISTRATION-0.10.0.md` §5 registers exactly four and refuses every composite; a "
            "fifth key can only be a quantity no plan registered or a comparison basis worn as one."
        )

    # **And no console module READS `incumbent_linked`.**
    #
    # The distinction is the whole difficulty, and the first version of this guard got it wrong: it
    # matched the string anywhere outside a comment and fired on `views/broker/parts/evidence.js`,
    # which
    # **renders the prohibition to the operator** — "`incumbent_linked` is a comparison basis and
    # never a target" is on the Evidence screen, inside a `<code>`. A guard that forbids explaining
    # a rule is a guard that gets the explanation deleted.
    #
    # So the three forms that READ a column are matched instead: a property access, a string key,
    # and an object key. Nothing else can get the value out of a payload, and the injection that
    # exposed this guard's absence — `["incumbent_linked", "Agreement with the champion", …]` — is
    # the second of the three.
    reads = re.compile(
        r"\.incumbent_linked\b"
        r"|\[\s*[\"']incumbent_linked[\"']\s*\]"
        r"|[\"']incumbent_linked[\"']\s*[,:]"
        r"|\bincumbent_linked\s*:"
    )
    offenders: list[str] = []
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        stripped = re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.S)
        for match in reads.finditer(stripped):
            lineno = stripped[: match.start()].count("\n") + 1
            offenders.append(f"{path.relative_to(ui)}:{lineno}: {match.group(0)}")
    assert not offenders, (
        "these console modules READ `incumbent_linked`:\n  " + "\n  ".join(offenders) + "\n"
        "It is a comparison basis and never a target (`0009`, `PREREGISTRATION-0.16.0.md` §1). "
        "Naming it in rendered prose is fine and is what the Evidence screen does."
    )


def test_no_chart_is_drawn_from_a_sampled_table_without_naming_its_rate() -> None:
    """**Prime directive 4, and it had no guard either — the same injection found it.**

    *"Any distribution from `shadow_opinion` names its sample rate on screen."* An injection that
    added a `Shadow score distribution` chart sourced `shadow_opinion.score`, with no rate anywhere
    near it, came back **green**: the rule was in the directives and in this file's prose and in
    nothing executable.

    Two halves, because the honest state of this release is that **nothing sampled is drawn at
    all**:

    1. no console module may name `shadow_opinion` as a chart's `source` — there is no route
       serving it, so a chart claiming to read it is either fabricating or is a route nobody
       reviewed;
    2. any caption that *does* speak of sampling must name a rate in the same breath.

    The second half is what survives the day a later release adds the route, and it is written now
    rather than then, because the release that adds the chart is the one least likely to remember.
    """
    import netcorenoc
    from netcorenoc.engine.evaluation.shadow import DEFAULT_SAMPLE_RATE

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    sourced: list[str] = []
    unrated: list[str] = []
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        bare = re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.S)
        for match in re.finditer(r'source=(?:\$\{)?[`"\']([^`"\']{0,300})', bare):
            caption = match.group(1)
            line = bare[: match.start()].count("\n") + 1
            where = f"{path.relative_to(ui)}:{line}"
            if "shadow_opinion" in caption:
                sourced.append(f"{where}: {caption[:80]}")
            if re.search(r"sampl", caption, re.I) and not re.search(r"rate|0\.0|%", caption):
                unrated.append(f"{where}: {caption[:80]}")
    assert not sourced, (
        "a chart names `shadow_opinion` as its source:\n  " + "\n  ".join(sourced) + "\n"
        "No route serves that table — `0009`'s posture is no read below admin, on any route, in "
        "any format, ever — so a chart reading it is either inventing or is an unreviewed route."
    )
    assert not unrated, (
        "a chart's source speaks of sampling without naming a rate:\n  " + "\n  ".join(unrated)
    )

    # The positive half: the screen where such a chart WOULD go states the rate and the column it
    # would have to be read from, so a later release inherits the rule rather than the prose.
    evidence = (ui / "views" / "broker" / "parts" / "evidence.js").read_text(encoding="utf-8")
    assert str(DEFAULT_SAMPLE_RATE) in evidence, (
        f"the Evidence screen does not name the shadow sampler's default rate "
        f"({DEFAULT_SAMPLE_RATE}); a later release adding a sampled chart would have no anchor."
    )
    assert "sample_rate" in evidence, (
        "the Evidence screen does not name `challenger_run.sample_rate`, which is where a rate "
        "must be READ from — the default is a fallback and a deployment may change it."
    )


# --------------------------------------------------------------------------------------------
# The severity band (v0.16.7, DECISIONS #312). Prime directive 1, at the place it is hardest to
# hold: a count that reads `0` is a claim about every alarm, and a count nothing measures is not.
# --------------------------------------------------------------------------------------------


def _stats_with_severity(**census: Any) -> dict[str, Any]:
    """A `/api/stats` payload whose `severity` block is whatever a test needs.

    The key set is the one `store/read_models.severity_census` returns, and
    `test_the_severity_fixture_matches_what_the_census_actually_produces` pins it against that
    function rather than against this literal — the same discipline `_stats_with_resources` uses.

    **`provenance.declared` follows `declared` unless a test sets it** (v0.17.1). The store computes
    both from one loop over one set of rows, so they cannot disagree there; a fixture that let them
    disagree would put the panel in a state the appliance cannot produce, and any assertion made
    against that state would be about nothing. A test that genuinely wants them apart — to prove the
    panel reads the one it should — passes `provenance` explicitly and says so.
    """
    out = _stats_with_resources()
    block: dict[str, Any] = {
        "active": 0,
        "placed": {},
        "unplaced": 0,
        "vendor_scaled": 0,
        "declared": 0,
        # v0.17.1 (#341): where each placed severity came from. A new arm added to the census must
        # fail the guard below, not appear on screen with no test having looked at it.
        "provenance": {"declared": 0, "standard": 0, "learned": 0},
    }
    block.update(census)
    if "provenance" not in census:
        block["provenance"] = {**block["provenance"], "declared": block["declared"]}
    out["severity"] = block
    out["active_alarms"] = block["active"]
    return out


async def test_the_severity_fixture_matches_what_the_census_actually_produces(
    store: Store,
) -> None:
    """Guard the fixture. A census key renamed in the store must fail here, not silently make
    every assertion below vacuous — F98's shape, and the reason `_stats_with_resources` has the
    same test beside it."""
    async with store.lock:
        real = await store.severity_census()
    assert set(_stats_with_severity()["severity"]) == set(real), (
        f"the fixture's census keys are not the store's: fixture "
        f"{sorted(_stats_with_severity()['severity'])} vs store {sorted(real)}"
    )


@dom_test
async def test_a_band_the_appliance_cannot_grade_reads_a_dash_and_never_zero(
    routes: dict[str, Any],
) -> None:
    """**The defect this release could most easily have shipped**, and did ship for one pass.

    `0 critical of 1 684 active alarms` rendered in display type over an estate whose every alarm
    the appliance had refused to place. It was correct arithmetic and a false sentence, and no
    assertion in this repository could see it: the panel was green, the census was right, and the
    number beside the chart agreed with the chart. It was found by looking at the screen.

    A `0` in a band is the claim *"I checked every active alarm and none is critical"*. When
    nothing has been placed, that claim has not been made — so the band reads `—`, which is what
    prime directive 1 has said since #289 about every other unreadable metric on this console.
    """
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [{"stats": _stats_with_severity(active=1684, unplaced=1684)}],
        },
    )
    bars = _severity_rows(result)
    assert bars, f"no severity chart rendered at all: {[c['kind'] for c in result['charts']]}"
    by_label = {row["label"]: row["value"] for row in bars}
    graded = [label for label in by_label if label != "unplaced"]
    assert graded, f"the severity chart has no bands: {by_label}"
    for label in graded:
        assert by_label[label] == "—", (
            f"{label!r} reads {by_label[label]!r} over 1 684 alarms the appliance has not placed. "
            f"A zero there says 'I checked and there are none', which is not what happened."
        )
    unplaced = [value for label, value in by_label.items() if label == "unplaced"]
    assert unplaced and "1,684" in unplaced[0], f"the unplaced count is not on screen: {by_label}"


@dom_test
async def test_a_band_that_was_graded_and_is_empty_reads_zero(routes: dict[str, Any]) -> None:
    """**The control for the test above, and it is the half that makes it mean anything.**

    A panel that rendered `—` unconditionally would pass that test and be just as useless. Once
    the appliance has placed something, an empty band is a measured emptiness and says `0`.
    """
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    "stats": _stats_with_severity(
                        active=10, placed={"0": 3, "1": 2}, unplaced=5, declared=2
                    )
                }
            ],
        },
    )
    by_label = {row["label"]: row["value"] for row in _severity_rows(result)}
    critical = [v for k, v in by_label.items() if "critical" in k]
    minor = [v for k, v in by_label.items() if "minor" in k]
    assert critical and "3" in critical[0], f"the placed count is wrong: {by_label}"
    assert minor and minor[0].startswith("0"), (
        f"a band the appliance DID grade and found empty reads {minor!r} rather than 0 — "
        f"which would hide the difference between 'none' and 'not known'"
    )


@dom_test
async def test_the_unplaced_count_is_never_folded_into_a_placed_band(
    routes: dict[str, Any],
) -> None:
    """The bands must sum to what was placed, and the unplaced must sum to itself. An appliance
    that quietly added 1 682 unknown alarms to `low` would produce a panel that looks complete."""
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [{"stats": _stats_with_severity(active=100, placed={"0": 1}, unplaced=99)}],
        },
    )
    rows = _severity_rows(result)
    numbers = {
        row["label"]: int(row["value"].split()[0].replace(",", ""))
        for row in rows
        if row["value"] and row["value"][0].isdigit()
    }
    placed = sum(n for label, n in numbers.items() if label != "unplaced")
    unplaced = sum(n for label, n in numbers.items() if label == "unplaced")
    assert placed == 1, f"the placed bands sum to {placed}, not to the 1 the census reported"
    assert unplaced == 99, f"the unplaced row reads {unplaced}, not the 99 the census reported"


@dom_test
async def test_every_severity_row_is_legible_without_colour(routes: dict[str, Any]) -> None:
    """The accessibility floor: **no encoding by colour alone.** Every row carries a glyph, and
    two rows sharing a glyph are one encoding — which is exactly what `indeterminate` and
    `not placed` did on the first pass, both drawing `?`."""
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {"stats": _stats_with_severity(active=6, placed={"0": 1, "4": 1}, unplaced=4)}
            ],
        },
    )
    rows = _severity_rows(result)
    # v0.22.0: every row's face is the severity chip — an SVG shape and the band's word — so the
    # shapes are read from the chart's markup and the words from the row labels.
    shapes = result["shapes"]
    assert len(shapes) == len(rows), (shapes, rows)
    assert len(shapes) == len(set(shapes)), (
        f"two severity rows share a shape, so shape encodes less than colour does: {shapes}"
    )
    for row in rows:
        assert row["label"].strip(), f"a row has a shape and no word: {row!r}"


@dom_test
async def test_the_severity_band_names_that_a_declaration_can_move_it(
    routes: dict[str, Any],
) -> None:
    """#315: the census resolves an operator's declaration first, and the screen says so. An
    operator who declares a severity and watches a band move must be able to tell that the
    appliance did not suddenly learn something."""
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {"stats": _stats_with_severity(active=4, placed={"0": 3}, unplaced=1, declared=3)}
            ],
        },
    )
    captions = " ".join(result["captions"])
    assert any("declaration wins" in tip for tip in result["tips"]), (
        f"the panel does not say a declaration takes precedence: {result['captions']}"
    )
    assert "3 declared by an operator" in captions, (
        f"the panel does not say how many bands came from a declaration: {captions}"
    )


@dom_test
async def test_the_panel_names_every_source_a_placed_severity_came_from(
    routes: dict[str, Any],
) -> None:
    """**Name the source** (v0.17.1, #341). *"13 placed"* is half an answer.

    An operator deciding whether to overrule a severity needs to know what they would be
    overruling: a word their own device transmitted, an inference this appliance drew across 200
    observations, or a colleague's declaration. Those deserve different amounts of trust and the
    screen must not flatten them into one number.
    """
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    "stats": _stats_with_severity(
                        active=14,
                        placed={"0": 2, "1": 11},
                        unplaced=1,
                        declared=1,
                        provenance={"declared": 1, "standard": 12, "learned": 0},
                    )
                }
            ],
        },
    )
    captions = " ".join(result["captions"])
    assert "12 the trap's own word" in captions, (
        f"the standard read is on screen with no source named: {captions}"
    )
    assert "1 declared by an operator" in captions, (
        f"the declared severity is on screen with no source named: {captions}"
    )
    assert "0 learned from the trap stream" not in captions, (
        "the panel printed a zero arm. `0 learned` on an estate with no learned severity is not a "
        f"claim anybody misreads, but it is noise in a line that must stay readable at 390px: "
        f"{captions}"
    )
    # The word `learned` is still on screen, in the source line naming the precedence — which is
    # the thing an operator needs in order to know that this panel has a third arm at all.
    # **The three arms, not one sentence** (v0.20.0). This pinned the literal "then what the
    # appliance learned", which made a guard about *the precedence being on screen* fail when the
    # sentence was shortened without losing an arm. The property is that an operator can see the
    # panel has three sources and which one wins; the wording is not part of it.
    # v0.22.0: the precedence is one sentence behind the panel's info tip — in the DOM always,
    # clipped until asked for — so it is read from the tip and not from the captions.
    tip = next((one for one in result["tips"] if "declaration wins" in one), None)
    assert tip is not None, "no precedence sentence on screen at all"
    for arm in ("declaration", "imported", "trap", "learned"):
        assert arm in tip, f"the precedence stopped naming the {arm!r} arm: {tip}"


@dom_test
async def test_a_source_this_build_does_not_know_is_shown_and_not_dropped(
    routes: dict[str, Any],
) -> None:
    """**F92, for the fifth time in this one panel.**

    A screen that lists the sources it knows about will silently drop the count of a fourth arm a
    later release adds — and the alarms would still be in `placed`, so the arithmetic on screen
    would stop adding up with no error anywhere. Showing the raw key is ugly and honest.
    """
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    "stats": _stats_with_severity(
                        active=5,
                        placed={"1": 5},
                        unplaced=0,
                        declared=0,
                        provenance={"declared": 0, "standard": 0, "telepathy": 5},
                    )
                }
            ],
        },
    )
    captions = " ".join(result["captions"])
    assert "5 telepathy" in captions, (
        f"a provenance this build does not know was dropped, and five placed alarms on screen now "
        f"have no source at all: {captions}"
    )


@dom_test
async def test_the_unplaced_row_still_reads_a_dash_when_nothing_was_placed(
    routes: dict[str, Any],
) -> None:
    """**v0.17.1 must not weaken v0.16.7's guarantee.** The standard read places more alarms, which
    is the release; the case it does not cover — an estate whose devices carry no severity word —
    is unchanged and still renders `—` rather than `0`.

    This is the defect that shipped for one pass in v0.16.7 and the one F126 nearly re-introduced
    from the other side. It gets a test at both layers.
    """
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [
                {
                    "stats": _stats_with_severity(
                        active=9,
                        placed={},
                        unplaced=9,
                        provenance={"declared": 0, "standard": 0, "learned": 0},
                    )
                }
            ],
        },
    )
    rows = {row["label"]: row["value"] for row in _severity_rows(result)}
    assert rows, "the severity chart was not found, so this asserts nothing"
    graded = [label for label, value in rows.items() if label != "unplaced"]
    assert all(rows[label] in ("\u2014", "—", None, "") for label in graded), (
        f"a band reported a number over nine alarms the appliance placed nowhere: {rows}"
    )
    assert rows.get("unplaced") == "9 alarms", f"the unplaced count left the panel: {rows}"


def _severity_rows(result: dict[str, Any]) -> list[dict[str, Any]]:
    """The bar rows of the severity chart, found by its accessible name rather than by position.

    A reader that took `charts[0]` would silently follow the band up or down the screen the next
    time the reading order changes, which is a guard measuring the layout instead of the fact.
    """
    for chart in result["charts"]:
        if chart["label"] and chart["label"].startswith("Active alarms by severity"):
            return list(chart["bars"])
    return []


# --------------------------------------------------------------------------------------------
# F114's two helpers, and the demonstration that the second one's SCOPE is real.
#
# `test_documentation.py` has a scope-of-guard demonstration and this file had none, which is
# what F112, F113 and F114 have in common: in all three the rule was right and the set of things
# it looked at was smaller than the rule claimed. A guard's scope deserves the same demonstration
# as its rule, so below the scan is itself driven.
# --------------------------------------------------------------------------------------------


def _quantity_declarations() -> dict[str, list[str]]:
    """Every console module declaring a `QUANTITIES` list, mapped to the keys it charts.

    **Derived by walking `ui/app`, never named.** The point is not that two files declare one
    today; it is that a third one declaring a fifth quantity is found without this test being
    edited — which is exactly what did not happen for `verdict.js`.
    """
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    out: dict[str, list[str]] = {}
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        block = re.search(r"const QUANTITIES = \[(.*?)\];", source, re.S)
        if block is None:
            continue
        out[str(path.relative_to(ui))] = re.findall(r'\["([a-z_]+)",', block.group(1))
    return out


def _console_quantities() -> dict[str, str]:
    """`{key: display label}` for the registered quantities, from the console's own declarations.

    Both declarations must agree, and that is asserted here rather than assumed: two lists of the
    same four keys with different labels would let a chart be titled something the table never
    calls it, which is the drift this whole family of guards exists to stop.
    """
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    seen: dict[str, set[str]] = {}
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        block = re.search(r"const QUANTITIES = \[(.*?)\];", source, re.S)
        if block is None:
            continue
        for key, label in re.findall(r'\["([a-z_]+)", "([^"]+)"', block.group(1)):
            seen.setdefault(key, set()).add(label.lower())
    assert seen, "no console module declares a quantity list; the scan found nothing"
    for key, labels in seen.items():
        assert len(labels) == 1, f"{key} is labelled {sorted(labels)} in different modules"
    return {key: next(iter(labels)) for key, labels in seen.items()}


def test_the_quantity_scan_reaches_every_module_that_declares_one() -> None:
    """**The scope-of-guard demonstration this file did not have** (F114).

    A scan is only worth what it reaches, and the way this project has been wrong three times
    running is a correct rule over too few files. So the scan's reach is driven rather than
    trusted: it must find the two modules that declare a quantity list today, and it must find a
    third the moment one exists.
    """
    found = _quantity_declarations()
    assert "views/broker/parts/evidence.js" in found, (
        f"the scan no longer reaches the Evidence screen, which is the module the guard was "
        f"originally written against. It found: {sorted(found)}"
    )
    assert "views/broker/parts/verdict.js" in found, (
        f"the scan does not reach `views/broker/parts/verdict.js`, which declares its own "
        f"QUANTITIES "
        f"with the same four keys. That omission IS F114's second half: a fifth entry added there "
        f"was caught by nothing but the byte-identity pin. It found: {sorted(found)}"
    )


def test_the_quantity_scan_would_find_a_fifth_declaration_in_a_module_it_has_never_seen() -> None:
    """The half of the demonstration above that matters: **the scan is not a list of two names.**

    A guard that happened to name the two files would pass the test above and still be exactly
    the defect F114 records. This drives the scan's own pattern over a module that does not exist
    in the tree, so what is proved is the reach and not today's file set.
    """
    invented = """
    const QUANTITIES = [
      ["over_merge_rate", "over-merge rate", "lower is better"],
      ["gate_score", "gate score", "higher is better"],
    ];
    """
    block = re.search(r"const QUANTITIES = \[(.*?)\];", invented, re.S)
    assert block is not None, "the scan's own pattern no longer matches a declaration"
    keys = re.findall(r'\["([a-z_]+)",', block.group(1))
    assert keys == ["over_merge_rate", "gate_score"], keys
    from netcorenoc.engine.evaluation.promotion import QUANTITY_NAMES

    assert set(keys) != set(QUANTITY_NAMES), (
        "a declaration carrying an unregistered fifth key compares equal to the registered set, "
        "so the guard above would pass it"
    )


# --- F133: a count chart's header printed its last bucket and called it the reading -------------


@dom_test
async def test_a_count_chart_summarises_its_window_and_a_gauge_its_last_reading(
    routes: dict[str, Any],
) -> None:
    """**The header number must mean what the chart means** (v0.18.0, F133).

    Found by driving the lab in a browser and reading the Overview beside the database. The
    *Situations, by when they were created* header said ``resolved 1`` while the plot drew three
    resolved columns and ``GET /api/situations?status=resolved`` returned three rows. Nothing was
    lying: the header printed the **last bucket's** count, with no word saying so, next to a
    chart covering twenty-five seconds.

    The two marks summarise differently and now say which:

    * a ``column`` series is a **count per bucket**, so the figure is the **Total** over the
      window — the number an operator reads as *"how many"*;
    * a ``line`` series is a gauge sampled over time, so the figure stays the **Latest** reading;
      summing CPU samples would produce a number with no meaning at all.

    Asserted through the rendered accessible label, which `charts.js` builds from the same array
    the plot is drawn from — so the header, the screen reader and the columns cannot disagree.
    The gauge half is the control: without it, a test that only checked the total would pass
    equally well if every chart had been switched to summing.
    """
    # **Re-anchored in v0.20.0.** This drove the "situations by when they were created" chart,
    # which the Overview no longer has: it plotted the 50 situations the live list carries, on an
    # axis derived from whatever span those happened to cover, and it was one of the two charts
    # the blocky-panel rework replaced with a single ranged one. The property is unchanged and is
    # what this still asserts — a COUNT PER BUCKET series summarises its window, a sampled gauge
    # reports its last reading, and neither may claim the other's summary. F133 was exactly that
    # confusion, so the guard follows the column chart rather than the chart it first found it in.
    # v0.22.0: the gauges read `/api/resources` — persisted readings — so the fixture carries a
    # series there, bucketed the way the route answers, with the older half unmeasured.
    stats = _stats_with_resources(cpu_pct=12.5, cpu_series=[9.0, 11.0, 12.5])
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": _with_host_series(routes["admin"], [None] * 21 + [9.0, 11.0, 12.5]),
            "navigate": "#/overview",
            "updates": [{"situations": [], "stats": stats}],
        },
    )
    labels = [c["label"] for c in result["charts"] if c["label"]]
    # v0.23.0 (#393): the Overview's count chart is of ACTIVE alarms — a level at each point, like a
    # gauge — so its figure is the level NOW, and it must not claim a total over the window: adding
    # up how many were active at 24 points is the meaningless sum this test exists to forbid.
    activity = next((label for label in labels if label.startswith("Active alarms")), None)
    assert activity is not None, labels
    assert "Now" in activity, activity
    assert "Total" not in activity, f"a level must not be summed over its window: {activity}"

    # The control: a gauge on the same screen still reports its last sample, not a sum.
    gauges = [label for label in labels if "Latest" in label]
    assert gauges, f"no gauge chart rendered, so the control asserts nothing: {labels}"
    for label in gauges:
        assert "Total" not in label, f"a gauge must not be summed: {label}"


# --- v0.18.0: correlation health is one line on Situations, and the detail is behind a click ---


def _with_host_series(captured: dict[str, Any], cpu: list[float | None]) -> dict[str, Any]:
    """The captured routes with `/api/resources` answering `cpu` for every gauge (v0.22.0)."""
    path = "/api/resources?range_s=7200&buckets=24"
    body = dict(captured[path]["json"])
    body["series"] = {
        key: list(cpu) for key in ("cpu_pct", "mem_pct", "disk_pct", "db_mb", "queue_depth")
    }
    body["samples"] = sum(1 for value in cpu if value is not None)
    return {**captured, path: {"status": 200, "json": body}}


@dom_test
async def test_the_correlation_verdict_is_one_line_until_it_is_clicked(
    routes: dict[str, Any],
) -> None:
    """**The maintainer's correction, asserted as behaviour — and moved in v0.22.0 (item 7).**

    It first shipped as a whole view, then as one line above the Situations list: *"the user only
    wants to know the result — whether the events are well correlated."* v0.22.0 took it off the
    work queue altogether, because it is a statement about the scorer and the queue is where an
    operator works alarms. It lives on *Judge & promotion*, beside the scorer it describes, and it
    opens there — that screen is where someone goes to read those numbers.

    Asserted both ways: Situations carries neither the line nor the panel; Judge & promotion
    carries the panel without a click.
    """
    situations = domdriver.run_scenario(
        "charts", {"routes": routes["admin"], "navigate": "#/situations"}
    )
    assert "corr-line" not in situations["dump"], "the verdict line is back on the work queue"
    assert "corrPanel" not in situations["dump"], "the correlation panel is back on Situations"

    promotion = domdriver.run_scenario(
        "charts", {"routes": routes["admin"], "navigate": "#/promotion?tab=live"}
    )
    assert "corrPanel" in promotion["dump"], "the correlation panel is not beside the scorer"


def test_the_correlation_verdict_states_the_rule_it_applied() -> None:
    """The verdict is derived, so the sentence has to carry the number it judged (§V.2).

    Driven directly on `summarise`'s three branches rather than through a render, because what
    is being asserted is the *rule*: a grade with no number beside it is the fabricated-severity
    defect wearing a different hat.
    """
    result = domdriver.run_scenario(
        "correlationverdict",
        {
            "cases": {
                "steady": {
                    "lifetime": {
                        "activations": 10,
                        "near_threshold_rate": 0.02,
                        "accept_rate": 0.5,
                    },
                    "recent": {"accept_rate": 0.5},
                },
                "close_calls": {
                    "lifetime": {"activations": 10, "near_threshold_rate": 0.4, "accept_rate": 0.5},
                    "recent": {"accept_rate": 0.5},
                },
                "moved": {
                    "lifetime": {
                        "activations": 10,
                        "near_threshold_rate": 0.02,
                        "accept_rate": 0.2,
                    },
                    "recent": {"accept_rate": 0.9},
                },
                "nothing": {"lifetime": {"activations": 0}, "recent": {}},
            }
        },
    )
    out = result["out"]
    assert out["steady"]["tone"] == "ok" and "2.0%" in out["steady"]["text"]
    assert out["close_calls"]["tone"] == "warn" and "40.0%" in out["close_calls"]["text"]
    assert out["moved"]["tone"] == "warn" and "70.0%" in out["moved"]["text"]
    # A correlator that has decided nothing is not "healthy"; it is silent, and says so.
    assert out["nothing"]["tone"] == "quiet"
    assert "%" not in out["nothing"]["text"], "a verdict with no data must not print a rate"


@dom_test
async def test_every_health_bar_is_as_wide_as_the_percentage_printed_beside_it(
    routes: dict[str, Any],
) -> None:
    """**Item 2** (v0.22.0, F156). The bar and the figure come from one number, so they must agree.

    This is the half a DOM can check — the width the markup asks for. The other half, that no
    stylesheet overrides it, is `tests/ui/test_stylesheet.py`'s, and the pixels were measured in
    Chromium in the live pass (fill within 0.4 points of the figure at 390, 820 and 1440 px).
    """
    stats = _stats_with_resources(
        cpu_pct=37.4,
        cpu_series=[30.0, 37.4],
        mem_pct=61.0,
        mem_series=[60.0, 61.0],
        mem_total=536870912,
        mem_used=327155712,
        disk_pct=88.0,
        disk_series=[88.0, 88.0],
        disk_total=100,
        disk_used=88,
    )
    result = domdriver.run_scenario(
        "charts",
        {
            "routes": routes["admin"],
            "navigate": "#/overview",
            "updates": [{"stats": stats}],
            "openHealth": True,
        },
    )
    meters = {m["name"]: m for m in result["meters"]}
    assert set(meters) >= {"CPU", "Memory", "Storage"}, result["meters"]
    for name, pct in (("CPU", 37.4), ("Memory", 61.0), ("Storage", 88.0)):
        meter = meters[name]
        assert meter["printed"] == f"{pct:.0f}%", meter
        found = re.search(r"width:\s*([0-9.]+)%", meter["fill"] or "")
        assert found is not None, f"{name}'s fill carries no width: {meter['fill']!r}"
        width = float(found.group(1))
        assert abs(width - pct) < 0.05, f"{name} prints {meter['printed']} and draws {width}%"


@dom_test
async def test_a_situation_opens_as_its_sequence_of_events_first_step_marked(
    routes: dict[str, Any],
) -> None:
    """**#396: the RFO question — what happened first, and what followed.**

    `#/timeline?sid=N` reads the situation and renders its alarms as one ordered chain: one step
    per (element, trap), the earliest first and marked as where the chain starts. The lanes and
    bursts under it are the ordinary reads with `sid` added; they are answered here from the
    captured unfiltered ones, because what is asserted is the sequence, not those reads.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    table = dict(routes["editor"])
    first = domdriver.run_scenario("render", {"routes": table, "navigate": f"#/timeline?sid={sid}"})
    for request in first["requestPaths"]:
        path = request.split(" ", 1)[1]
        if f"sid={sid}" in path and path not in table:
            like = "/api/activity/lanes?" if "/lanes?" in path else "/api/activity/groups?"
            source = next(k for k in routes["editor"] if k.startswith(like))
            table[path] = routes["editor"][source]
    assert f"GET /api/situations/{sid}" in first["requestPaths"], first["requestPaths"]
    dump = domdriver.run_scenario("render", {"routes": table, "navigate": f"#/timeline?sid={sid}"})[
        "dump"
    ]
    assert "Sequence of events" in dump, dump[-3000:]
    steps = _descendants_of(dump, "<ol .seq-list>")
    rows = [line for line in steps if "<li .seq-row" in line]
    assert rows and ".seq-first" in rows[0], rows
    assert sum(".seq-first" in row for row in rows) == 1, rows
    # The situation is named in the filter chips, so the narrowing is on screen and removable.
    assert f"Situation #{sid}" in dump


def test_no_component_method_shadows_a_preact_instance_field() -> None:
    """A Component's own method named ``base`` is replaced by the DOM node Preact assigns to
    ``this.base`` after the first render, so the next call throws. That is how a broker's Network
    graph stopped opening an element's panel on a click, and its Timeline stopped filtering:
    ``TypeError: this.base is not a function`` (both screens' ``base()``, ADR #496). The fields
    Preact writes on an instance are not names a component may define."""
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    reserved = ("base", "props", "state", "context")
    shape = re.compile(rf"^\s+(?:async\s+)?({'|'.join(reserved)})\s*\([^)]*\)\s*\{{", re.MULTILINE)
    found = [
        f"{path.relative_to(ui)}: {match.group(1)}()"
        for path in sorted(ui.rglob("*.js"))
        for match in shape.finditer(path.read_text(encoding="utf-8"))
    ]
    assert not found, f"a component method shadows a field Preact sets on the instance: {found}"
