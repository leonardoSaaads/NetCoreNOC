"""Why alarms were grouped: every link, every term, and the one-line correlation verdict."""

from __future__ import annotations

import re
from typing import Any

import domdriver
import uifixtures
from domdriver import dom_test
from uiscreens import _stats_with_resources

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
    mean per term, and it is checked by reading `views/broker/situations/why.js` — a test that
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
