"""The bar above every screen: warnings, the host's readings, the collapsed sidebar."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import uicss
from netcorenoc.api.cases.headlines import headline
from netcorenoc.crosscutting.process import posture
from netcorenoc.store.upkeep.attention import notice_digest

import domdriver
from domdriver import dom_test


def _with_receiver(captured: dict[str, Any]) -> dict[str, Any]:
    """The captured `/api/stats` carrying a socket-counter block.

    A corpus replay boots no process runner, so the real capture has none and the health panel
    correctly omits `refused` and `dropped`. Asserting they are shown therefore needs a fixture
    that has them, and the shape is `ReceiverStats`' own rather than one typed here.
    """
    from dataclasses import asdict

    from netcorenoc.ingest.wire.receiver import ReceiverStats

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
    from netcorenoc.ingest.wire.receiver import ReceiverStats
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
    served = captured["/api/notices"]["json"]
    return {
        **captured,
        "/api/stats": {"status": 200, "json": {**stats, "warnings": warnings}},
        # ADR #589: the bell draws what the server makes of them, a headline and a link each.
        "/api/notices": {
            "status": 200,
            "json": {**served, "notices": [*map(_notice, warnings), *served["notices"]]},
        },
    }


def _notice(text: str, *, snoozed: bool = False) -> dict[str, Any]:
    """One warning as `GET /api/notices` serves it."""
    return {
        "digest": notice_digest(text),
        "text": text,
        **headline(text)._asdict(),
        "security": posture.is_security_posture(text),
        "snoozed": {"mode": "7d", "until": 4_000_000_000.0} if snoozed else None,
    }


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
    # ADR #589: a line is a few words, never the sentence, and leads to the screen that fixes it.
    assert set(links) <= {"#/settings", "#/settings/environment", "#/account"}, links
    assert 1 < len(links) < len(items), f"{len(links)} of {len(items)} lines lead somewhere"
    assert all(len(words) <= 80 for words in items), items
    assert len(result["bellOpen"]["dismiss"]) == len(items), "a line nobody can put away"

    # Following a warning's link closes the panel, and opening the other disclosure closes it too.
    # Both were found in the live pass: a popover that survives the navigation it caused is one an
    # operator has to dismiss twice, and two panels stacked on one another is a state neither can
    # be dismissed from.
    assert result["bellAfterLink"]["open"] is False, (
        "following a warning's link left the bell hanging over the screen it navigated to"
    )
    assert result["linkHref"].startswith("#/settings"), result["linkHref"]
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
async def test_a_live_stream_that_ended_is_tried_again(routes: dict[str, Any]) -> None:
    """Found in the lab: a new leader ended it, and the console polled until it was reloaded."""
    news = {name: routes["viewer"][f"/api/{name}"]["json"] for name in ("stats", "graph")}
    update = {**news, "situations": []}
    params = {
        "routes": routes["viewer"],
        "at": "#/overview",
        "steps": [
            ["stream", update],
            ["see", "live"],
            ["stream", "lost"],
            ["see", "lost"],
            ["stream", "again"],
            ["see", "trying"],
            ["stream", update],
            ["see", "back"],
        ],
    }
    seen = domdriver.run_scenario("plugins", params)
    said = {name: seen[name]["live"] for name in ("live", "lost", "trying", "back")}
    assert said == {"live": "live", "lost": "polling", "trying": "polling", "back": "live"}
    assert seen["back"]["streams"] == ["closed", "open"], "one stream at a time"


@dom_test
async def test_the_bells_lines_are_put_away_one_by_one_and_all_at_once(
    routes: dict[str, Any],
) -> None:
    """ADR #589: each line has its own dismissal, *Clear all* does the rest, and what is hidden is
    one press away. A mention is marked read; a warning is snoozed for a week — a security one too,
    which the server refuses to hide for ever."""
    texts = ["The data filesystem is 91% full (warning at 85%).", posture.ALLOWLIST_EMPTY]
    mention = {"id": 7, "situation_id": 3, "title": "Fibre cut", "who": "ana", "created_at": 1.0}
    again = {**mention, "id": 8}

    def notices(*hidden: str) -> dict[str, Any]:
        rows = [_notice(t, snoozed=t in hidden) for t in texts]
        return {"status": 200, "json": {"notices": rows, "security_snoozes": []}}

    fixture = {
        **routes["admin"],
        "/api/notices": notices(),
        "/api/me/mentions": {
            "status": 200,
            "json": {"mentions": [mention, again], "unread": 2},
        },
        "POST /api/me/mentions/read": {"status": 200, "json": {"read": 2}},
        "POST /api/notices/snooze": {"status": 200, "json": {"until": 4_000_000_000.0}},
    }
    seen = domdriver.run_scenario(
        "bell", {"routes": fixture, "notices": [notices(), notices(*texts)]}
    )
    assert seen["open"]["lines"] == [
        "ana mentioned you 2 times",
        "Data disk 91% full",
        "Traps are accepted from any address",
    ], "one line a case, and a headline a warning"
    assert seen["open"]["label"] == "Notifications: 1 mention, 2 warnings"
    assert seen["one"]["lines"] == seen["open"]["lines"][1:]
    assert seen["none"]["lines"] == [] and seen["none"]["hidden"] == ["2 hidden"]
    assert seen["none"]["label"] == "Notifications: none"
    assert seen["sent"] == [
        {"path": "/api/me/mentions/read", "body": {"ids": [7, 8]}},
        *(
            {"path": "/api/notices/snooze", "body": {"digest": notice_digest(t), "mode": "7d"}}
            for t in texts
        ),
    ]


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
