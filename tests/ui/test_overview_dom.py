"""The Overview: the appliance's health, the trap pipeline against its KPI, and severity."""

from __future__ import annotations

from typing import Any

import pytest

from netcorenoc.store import Store

import domdriver
from domdriver import dom_test
from uiscreens import _stats_with_resources, _stats_with_severity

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


@dom_test
async def test_the_backlogs_chart_reads_what_waits_now_as_its_tile_does(
    routes: dict[str, Any],
) -> None:
    """A bucket holds the PEAK of what waited: beside a tile that said 0, it said "Latest 6"."""
    path = "/api/resources?range_s=7200&buckets=24"
    peaks = {**routes["admin"][path]["json"], "series": {"queue_depth": [0] * 23 + [6]}}
    stats = _pipeline_stats(100, 16, 0.0)
    stats["classification"]["backlog"] = 0
    result = domdriver.run_scenario(
        "health",
        {
            "routes": {**routes["admin"], path: {"status": 200, "json": peaks}},
            "samples": [stats],
        },
    )
    assert result["samples"][0]["chartLatest"]["Backlog"] == "Now 0 traps"
