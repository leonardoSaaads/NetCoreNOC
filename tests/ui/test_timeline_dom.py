"""The timeline reads its configuration from the address and filters in the query."""

from __future__ import annotations

import re
from typing import Any

import uicss

import domdriver
from domdriver import dom_test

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
