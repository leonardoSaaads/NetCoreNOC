"""The chart primitives: a gap is a gap, a zero was counted, an axis is what the data covers."""

from __future__ import annotations

import copy
from typing import Any

import domdriver
from domdriver import dom_test
from uiscreens import _stats_with_resources, _stats_with_severity

# --- v0.16.6: the chart primitives, and the rules they carry rather than describe --------------
#
# Every rule below is a property of `app/charts/charts.js` and `app/charts/chartdata.js` rather than
# of a caller, and every one of them is demonstrated here rather than asserted in prose. That
# distinction is the whole reason this release drew nothing with d3: a d3 chart produces no
# assertable DOM in this harness, measured — descendants of `<svg #graph>` = 0 and of `<svg
# #timeline>` = 0 — while the same rendered document carries 21 hand-written `<svg>` elements and 42
# `<path>`s from `icons.js`.


def _chartmath(routes: dict[str, Any], calls: dict[str, Any]) -> dict[str, Any]:
    """Drive `app/charts/chartdata.js`'s exports on the module instance the console imported."""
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
async def test_now_is_what_is_active_now_and_not_the_last_columns_peak(
    routes: dict[str, Any],
) -> None:
    """Seen in the lab: every alarm had cleared, and the chart beside *0 active alarms* said
    "Now 12 active" for five minutes: a column holds the most active at once in it."""
    key = "/api/activity/active?buckets=24&range_s=7200"
    peak = copy.deepcopy(routes["admin"][key]["json"])
    peak["series"]["critical"] = [0] * 23 + [12]
    peak["now"] = dict.fromkeys(peak["now"], 0)
    for now, said in ((0, "Now 0 active."), (3, "Now 3 active: 3 critical.")):
        peak["now"]["critical"] = now
        result = domdriver.run_scenario(
            "charts",
            {
                "routes": {**routes["admin"], key: {"status": 200, "json": peak}},
                "navigate": "#/overview",
                "updates": [],
            },
        )
        labels = [str(chart["label"]) for chart in result["charts"]]
        assert any(x.startswith("Active alarms,") and x.endswith(said) for x in labels), labels
