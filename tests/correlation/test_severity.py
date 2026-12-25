"""Learned severity (S8, §5.3): a varbind becomes severity only when it is severity-shaped
*and* its candidate ordering is borne out by observed alarm lifetimes. When it cannot be
validated, severity stays unknown (NULL) — a fabricated severity is worse than none."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import asyncpg
import pytest

from netcorenoc.engine.correlate import severity
from netcorenoc.engine.correlate.varbind_profile import VarbindProfiler
from netcorenoc.ingest.wire.events import TrapEvent, Varbind
from netcorenoc.main import Engine
from netcorenoc.store import Store

import authutil
import domdriver
import uifixtures
from domdriver import dom_test

DEV = "10.30.0.1"
CLS_A = "1.3.6.1.4.1.9.9.999.0.1"
CLS_B = "1.3.6.1.4.1.9.9.999.0.2"
SEV_OID = "1.3.6.1.4.1.9.9.999.1.1.5"  # a vendor perceived-severity varbind
ID_OID = "1.3.6.1.4.1.9.9.999.1.1.1"  # a per-port identifier (never a severity)
BASE = 6_000_000.0
_SEV_CYCLE = ("critical", "major", "minor")
_LIFETIME = {"critical": 300.0, "major": 120.0, "minor": 30.0}  # monotone in rank


def _event(cls: str, inst: str, sev: str, ts: float) -> TrapEvent:
    return TrapEvent(
        device=DEV,
        trap_oid=cls,
        instance=inst,
        ts=ts,
        varbinds=[
            Varbind(oid=ID_OID, kind="str", value=inst),
            Varbind(oid=SEV_OID, kind="str", value=sev),
        ],
    )


async def _seed_history(engine: Engine, store: Store, n: int = 240) -> int:
    """Feed the profiler cross-class observations and build closed alarms whose lifetimes are
    ordered by severity (critical lives longest here). Returns the NE id."""
    ne_id = await store.ne_id(DEV, BASE)
    class_a = await store.class_id(CLS_A, BASE)
    class_b = await store.class_id(CLS_B, BASE)
    device_id = await store.device_id(DEV, BASE)
    async with store.lock:
        for i in range(n):
            sev = _SEV_CYCLE[i % 3]
            cls_oid, cls_id = (CLS_A, class_a) if i % 2 == 0 else (CLS_B, class_b)
            inst = f"port-{i}"
            ev = _event(cls_oid, inst, sev, BASE + i)
            engine.profiler.observe(ne_id, cls_id, [(v.oid, v.value) for v in ev.varbinds], ev.ts)
            await store.ingest(ev)
            await store.clear_alarm(device_id, cls_id, inst, ev.ts + _LIFETIME[sev])
        await store.commit()
    return ne_id


async def _alarm_severity(store: Store, instance: str) -> tuple[Any, Any]:
    async with store.lock:
        cur = await store.conn.execute(
            "SELECT severity, severity_rank FROM alarm WHERE instance=?", (instance,)
        )
        row = await cur.fetchone()
    assert row is not None
    return row["severity"], row["severity_rank"]


async def test_severity_is_confirmed_against_lifetimes_and_set_forward_only(store: Store) -> None:
    engine, _queue, _app = await authutil.make_env(store)
    ne_id = await _seed_history(engine, store)

    await engine._maybe_confirm_severity(ne_id, BASE + 10_000)
    assert engine.ne_severity.get(ne_id) == SEV_OID  # the varbind was confirmed as severity

    async with store.lock:
        cur = await store.conn.execute(
            "SELECT outcome, details FROM audit_log WHERE action='severity.confirm'"
        )
        rows = [dict(r) for r in await cur.fetchall()]
    assert rows and rows[0]["outcome"] == "ok"
    assert SEV_OID in rows[0]["details"]

    # A new raise carrying the severity varbind is now labelled; rank follows the vocabulary.
    async with store.lock:
        await engine._process(_event(CLS_A, "new-major", "major", BASE + 20_000))
        await engine._process(_event(CLS_B, "new-crit", "critical", BASE + 20_001))
        await store.commit()
    assert await _alarm_severity(store, "new-major") == ("major", 1)
    assert await _alarm_severity(store, "new-crit") == ("critical", 0)


async def test_unrecognised_or_absent_value_stays_unknown(store: Store) -> None:
    """Honest fallback: on a confirmed severity field, a value outside the vocabulary and a
    trap that omits the field both leave severity NULL — never a fabricated default."""
    engine, _queue, _app = await authutil.make_env(store)
    ne_id = await _seed_history(engine, store)
    await engine._maybe_confirm_severity(ne_id, BASE + 10_000)
    assert engine.ne_severity.get(ne_id) == SEV_OID

    async with store.lock:
        bogus = _event(CLS_A, "weird", "chartreuse", BASE + 30_000)
        await engine._process(bogus)
        missing = TrapEvent(
            device=DEV,
            trap_oid=CLS_A,
            instance="no-sev",
            ts=BASE + 30_001,
            varbinds=[Varbind(oid=ID_OID, kind="str", value="no-sev")],
        )
        await engine._process(missing)
        await store.commit()
    assert await _alarm_severity(store, "weird") == (None, None)
    assert await _alarm_severity(store, "no-sev") == (None, None)


async def test_severity_survives_restart(store: Store) -> None:
    engine, _queue, _app = await authutil.make_env(store)
    ne_id = await _seed_history(engine, store)
    await engine._maybe_confirm_severity(ne_id, BASE + 10_000)
    await engine.maintenance(now=BASE + 10_001, retention_days=365.0)  # persists the role

    fresh = Engine(store, asyncio.Queue())
    await fresh.start()
    assert fresh.ne_severity.get(ne_id) == SEV_OID  # reloaded from the persisted 'severity' role


# -- pure detection / validation ---------------------------------------------------------


def _profiler_with(values_a: list[str], values_b: list[str]) -> VarbindProfiler:
    prof = VarbindProfiler()
    for i, val in enumerate(values_a):
        prof.observe(1, 10, [(SEV_OID, val), (ID_OID, f"p{i}")], float(i))
    for i, val in enumerate(values_b):
        prof.observe(1, 11, [(SEV_OID, val), (ID_OID, f"q{i}")], 1000.0 + i)
    return prof


def test_candidate_picks_the_small_ordinal_cross_class_field() -> None:
    prof = _profiler_with(list(_SEV_CYCLE) * 60, list(_SEV_CYCLE) * 60)  # 180 + 180 obs, 2 classes
    cand = severity.severity_candidate(prof, 1, entity_oids=set())
    assert cand is not None
    assert cand.varbind_oid == SEV_OID and cand.kind == "vocab"
    assert set(cand.ranks) == {"critical", "major", "minor"}


def test_candidate_ignores_the_entity_discriminator_and_high_cardinality() -> None:
    prof = _profiler_with(list(_SEV_CYCLE) * 60, list(_SEV_CYCLE) * 60)
    # The identifier is high-cardinality (never a severity); excluding SEV_OID leaves nothing.
    assert severity.severity_candidate(prof, 1, entity_oids={SEV_OID}) is None


def test_candidate_accepts_integer_severities() -> None:
    """Ordinality can also come from raw integers, not just the bundled vocabulary (§5.3)."""
    prof = _profiler_with(["1", "2", "3"] * 60, ["1", "2", "3"] * 60)
    cand = severity.severity_candidate(prof, 1, entity_oids=set())
    assert cand is not None
    assert cand.kind == "int" and cand.ranks == {"1": 1, "2": 2, "3": 3}


def test_confirm_ordinality_requires_monotone_lifetimes_with_spread() -> None:
    cand = severity.SeverityCandidate(
        SEV_OID, "vocab", {"critical": 0, "major": 1, "minor": 2}, 240, 2
    )
    monotone = [("critical", 300.0)] * 20 + [("major", 120.0)] * 20 + [("minor", 30.0)] * 20
    assert severity.confirm_ordinality(cand, monotone)

    scrambled = [("critical", 30.0)] * 20 + [("major", 300.0)] * 20 + [("minor", 120.0)] * 20
    assert not severity.confirm_ordinality(cand, scrambled)  # not monotone in rank

    flat = [("critical", 100.0)] * 20 + [("major", 100.0)] * 20 + [("minor", 100.0)] * 20
    assert not severity.confirm_ordinality(cand, flat)  # no spread: does not stratify

    too_few = [("critical", 300.0)] * 10 + [("minor", 30.0)] * 10  # < SEVERITY_MIN_CLOSED
    assert not severity.confirm_ordinality(cand, too_few)


def test_normalize_maps_vocab_and_integers_and_rejects_junk() -> None:
    assert severity.normalize("Critical") == ("critical", 0)
    assert severity.normalize("minor") == ("minor", 2)
    assert severity.normalize("3") == ("3", 3)
    assert severity.normalize("not-a-severity") == (None, None)


# --- v0.16.2: what the CONSOLE does with what the appliance learned ------------------------

#: One alarm per band, in `SEVERITY_VOCAB`'s own tokens plus the two the console must not place.
#: `warning` is rank 3 and IS a placement; `indeterminate` is rank 4 and is not; a `None` severity
#: is the never-learned case, which a zero-config appliance is in on its first day.
BANDS: list[tuple[str | None, int | None, str]] = [
    ("critical", 0, "sev-critical"),
    ("major", 1, "sev-major"),
    ("minor", 2, "sev-minor"),
    ("warning", 3, "sev-warning"),
    ("indeterminate", 4, "sev-indeterminate"),
    (None, None, "sev-unplaced"),
]


def _with_bands(routes: dict[str, Any], sid: int) -> dict[str, Any]:
    """The captured payload with one alarm per band, so every band is on screen at once.

    A real corpus resolves **no** learned severity — 0 of 2 252 alarms, measured in v0.13.0 —
    which is a fact about the corpus and about the floors
    `severity.py` refuses below. It is not a reason to leave four of the five bands unrendered by
    any test in this repository.
    """
    import copy

    doctored = copy.deepcopy(routes)
    alarms = doctored[f"/api/situations/{sid}"]["json"]["alarms"]
    assert len(alarms) >= len(BANDS), f"the corpus situation has {len(alarms)} members"
    for alarm, (value, rank, _band) in zip(alarms, BANDS, strict=False):
        alarm["severity"] = value
        alarm["severity_rank"] = rank
    return doctored


@dom_test
async def test_every_severity_band_carries_a_glyph_and_text_not_only_colour(
    store: Store,
) -> None:
    """**The accessibility rule, at the DOM** (DECISIONS #276, #277).

    `format.js` has documented since v0.13.0 that every severity carries a colour AND a glyph AND
    its text, *"because colour alone fails for a colour-blind operator and on a bad monitor at
    3 a.m."* Nothing checked it. This drives the real console over a real capture and reads back
    what the members table rendered, for **every band including `unknown`** — a badge that carries
    colour alone fails here, which is the whole reason it exists.

    Three properties, and each is a different way the pill could quietly stop being three
    encodings:

    * every pill carries a non-empty **level** (`data-level`, v0.23.0) and a non-empty **word**;
    * the glyphs are distinct **shapes** — `critical` and `major` both drew `▲` until this release,
      which made two adjacent bands one encoding rather than three, and they are the pair that also
      collides on hue under deuteranopia;
    * the word is in the cell's own **text**, not only in a `title=`, because a tooltip is not a
      rendering.
    """
    routes = await uifixtures.all_routes(store)
    sid, count = uifixtures.largest_situation(routes["editor"])
    assert count >= len(BANDS)
    result = domdriver.run_scenario(
        "severityBands", {"routes": _with_bands(routes["editor"], sid), "sid": sid}
    )
    cells = result["cells"][: len(BANDS)]
    assert len(cells) == len(BANDS), f"the members table rendered {len(cells)} severity cells"

    glyphs: list[str] = []
    for cell, (value, _rank, band) in zip(cells, BANDS, strict=True):
        assert band in cell["classes"].split(), f"{value!r} rendered as {cell['classes']!r}"
        assert cell["glyph"].strip(), f"{value!r} rendered no glyph — colour alone"
        assert cell["text"].strip(), f"{value!r} rendered no text — colour alone"
        assert cell["text"].strip() in cell["cellText"], (
            f"{value!r}'s word is not in the cell's text; a title= is not a rendering"
        )
        glyphs.append(cell["glyph"].strip())

    # `warning` is a placement on the scale and `indeterminate` is not, and they must not look the
    # same: rendering the vocabulary's own word for "I do not know" as *low* is a claim about
    # seriousness the element never made (DECISIONS #276).
    assert cells[3]["classes"] != cells[4]["classes"], (
        "`warning` and `indeterminate` render as the same band"
    )
    # The never-learned case shares `unknown`'s band and must still be distinguishable by its word.
    assert cells[4]["text"].strip() != cells[5]["text"].strip(), (
        "a learned `indeterminate` and a never-learned severity render identically"
    )
    assert len(set(glyphs[:4])) == 4, f"two placed bands share a glyph: {glyphs[:4]}"


def test_only_one_module_renders_a_severity() -> None:
    """**One component, every severity surface** (DECISIONS #277), enforced rather than intended.

    V.3's reason for the component is that *two screens disagreeing about what `major` looks like*
    is the defect it exists to prevent — and today there is exactly one consumer, which is when a
    rule like this is cheapest to install and most likely to be forgotten. A second screen that
    wanted a severity would reach for the class, not the component, because the class is what a
    reader sees in the stylesheet.

    The stylesheet is where the bands are *defined* and is not scanned; the assertion is that no
    module **emits** one except the module that owns the pill.
    """
    import netcorenoc

    root = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    emitters = sorted(
        str(path.relative_to(root))
        for path in root.rglob("*.js")
        if "sev-" in path.read_text(encoding="utf-8")
    )
    assert emitters == ["widgets/widgets.js"], (
        f"modules other than widgets.js emit a severity class: {emitters}. The pill is one "
        "component so that two screens cannot disagree about what `major` looks like."
    )


# --- the declaration, at the DOM (v0.16.3) ------------------------------------------------------


#: An alarm whose class carries a **declared** severity, and whose learned one is still there.
#: Precedence is a read-time decision, so the two live side by side and the pill picks (#284).
def _with_declaration(
    routes: dict[str, Any], sid: int, *, learned: tuple[str, int] | None, declared: str | None
) -> dict[str, Any]:
    import copy

    from netcorenoc.ingest.vocabulary import known_oids

    doctored = copy.deepcopy(routes)
    for alarm in doctored[f"/api/situations/{sid}"]["json"]["alarms"]:
        alarm["severity"], alarm["severity_rank"] = learned or (None, None)
        alarm["severity_ranks"] = [] if learned is None else [learned[1]]
        alarm["declared_severity"] = declared
        alarm["declared_severity_rank"] = (
            None if declared is None else known_oids.severity_rank(declared)
        )
    return doctored


@dom_test
async def test_a_declared_severity_renders_in_the_pill_and_is_marked_as_declared(
    store: Store,
) -> None:
    """**The declared wins, and the screen says which value is in use** (DECISIONS #284).

    Both arms run against the same alarm and differ only in whether a declaration exists, so this
    measures the precedence rather than the rendering: without the control arm, a pill that had
    simply started showing `critical` for everything would pass.
    """
    routes = await uifixtures.all_routes(store)
    sid, _ = uifixtures.largest_situation(routes["editor"])

    declared = domdriver.run_scenario(
        "severityBands",
        {
            "routes": _with_declaration(
                routes["editor"], sid, learned=("minor", 2), declared="critical"
            ),
            "sid": sid,
        },
    )
    cell = declared["cells"][0]
    assert "sev-critical" in cell["classes"].split(), cell["classes"]
    assert "critical" in cell["cellText"], cell["cellText"]
    assert "*" in cell["cellText"], "the pill does not mark the value as declared"

    learned_only = domdriver.run_scenario(
        "severityBands",
        {
            "routes": _with_declaration(routes["editor"], sid, learned=("minor", 2), declared=None),
            "sid": sid,
        },
    )
    control = learned_only["cells"][0]
    assert "sev-minor" in control["classes"].split(), control["classes"]
    assert "*" not in control["cellText"], "a learned severity is marked as if declared"


@dom_test
async def test_an_integer_rank_above_the_vocabulary_no_longer_renders_as_one_band(
    store: Store,
) -> None:
    """**F99, at the DOM.** Three severities the appliance validated, three different pills.

    `severity.py::_candidate_ranks` returns `kind="int"` with the varbind's raw integer as the
    rank, bounded in count and not in magnitude, so a vendor numbering severity 10/20/30 wrote
    ranks 10, 20 and 30 — every one of which fell off the end of the bands and rendered as the
    same `unknown` pill. The ordering was validated against observed lifetimes and then discarded
    at the last step.

    The control is in the same test: the bundled vocabulary is unchanged by the repair, and rank 4
    is still UNKNOWN, because `indeterminate` is a placement on no scale rather than a low one.
    """
    import copy

    routes = await uifixtures.all_routes(store)
    sid, count = uifixtures.largest_situation(routes["editor"])
    assert count >= 4

    doctored = copy.deepcopy(routes["editor"])
    alarms = doctored[f"/api/situations/{sid}"]["json"]["alarms"]
    for alarm, value in zip(alarms, (10, 20, 30), strict=False):
        alarm["severity"], alarm["severity_rank"] = str(value), value
        alarm["severity_ranks"] = [10, 20, 30]
        alarm["declared_severity"] = alarm["declared_severity_rank"] = None
    result = domdriver.run_scenario("severityBands", {"routes": doctored, "sid": sid})
    bands = [c["classes"].split()[-1] for c in result["cells"][:3]]
    assert len(set(bands)) == 3, f"three validated severities render as {bands}"
    assert bands[0] == "sev-critical", f"the most severe is not the most severe band: {bands}"
    for cell, shown in zip(result["cells"][:3], ("10", "20", "30"), strict=False):
        assert shown in cell["cellText"], (
            f"the element's own value {shown!r} is not on screen: {cell['cellText']!r}"
        )

    control = domdriver.run_scenario(
        "severityBands",
        {
            "routes": _with_declaration(
                routes["editor"], sid, learned=("indeterminate", 4), declared=None
            ),
            "sid": sid,
        },
    )
    assert "sev-indeterminate" in control["cells"][0]["classes"].split(), (
        "rank 4 was placed on the scale; `indeterminate` is the vocabulary's word for "
        "'I do not know how serious this is', which is a placement on no scale at all"
    )


# --------------------------------------------------------------------------------------------
# The census (v0.16.7, DECISIONS #312/#315/#316). Active alarms by band, on `/api/stats`.
#
# The defect these tests exist to stop is not a missing feature: it is a confident one. A panel
# that reads "0 critical" over 1 716 alarms the appliance has refused to place would look like a
# quiet network, and on the corpus this repository ships that is 100 % of the alarms.
# --------------------------------------------------------------------------------------------


async def _census(store: Store, **kwargs: Any) -> dict[str, Any]:
    async with store.lock:
        return await store.severity_census(**kwargs)


async def test_an_unplaced_alarm_is_counted_as_unplaced_and_never_as_a_band(store: Store) -> None:
    """The release's whole honesty test, at the layer that produces the number.

    Every scenario in `eval/corpus/` leaves `alarm.severity` NULL — measured, ten out of ten, 2 119
    alarms — because `confirm_ordinality` needs 50 closed alarms to validate a ranking and the
    corpus closes one. So this is not an edge case; it is what the product does on day one.
    """
    engine, _queue, _app = await authutil.make_env(store)
    async with store.lock:
        for i in range(5):
            await engine._process(_event(CLS_A, f"nosev-{i}", "chartreuse", BASE + i))
        await store.commit()

    census = await _census(store)
    assert census["active"] == 5
    assert census["unplaced"] == 5, "an alarm the appliance could not place vanished from the count"
    assert census["placed"] == {}, (
        "a band was reported for alarms that have no severity: four zeros over five unplaced "
        "alarms is the defect that would look like a feature"
    )
    assert census["vendor_scaled"] == 0
    assert census["declared"] == 0


async def test_the_census_reads_a_declaration_the_column_never_received(store: Store) -> None:
    """v0.16.3 writes a declaration to `label`, never to `alarm.severity` (#284, #315).

    Measured end to end against a booted appliance: after `POST /api/labels {kind: severity}`,
    1 716 of 1 716 alarm rows are still NULL and the resolved census reads `critical 1`. A census
    that read the column alone would report an operator's own declaration as unplaced.
    """
    engine, _queue, _app = await authutil.make_env(store)
    async with store.lock:
        for i in range(3):
            await engine._process(_event(CLS_A, f"dec-{i}", "chartreuse", BASE + i))
        await engine._process(_event(CLS_B, "other", "chartreuse", BASE + 10))
        await store.commit()
    class_a = await store.class_id(CLS_A, BASE)

    before = await _census(store)
    assert before["unplaced"] == 4 and before["placed"] == {}

    async with store.lock:
        await store.set_label("severity", class_a, "critical", BASE + 100)
        await store.commit()
        cur = await store.conn.execute("SELECT COUNT(*) FROM alarm WHERE severity IS NOT NULL")
        row = await cur.fetchone()
    assert row is not None and row[0] == 0, "the declaration wrote the alarm column"

    after = await _census(store)
    assert after["placed"] == {"0": 3}, "the declared class did not move its alarms into a band"
    assert after["unplaced"] == 1, "the undeclared class stopped being unplaced"
    assert after["declared"] == 3, "the census does not say how many bands came from a declaration"
    assert after["active"] == 4, "the total moved when only its composition did"


async def test_a_vendor_scale_is_counted_apart_and_never_placed_on_the_bands(store: Store) -> None:
    """F99's rank, at aggregate. A learned `int`-kind rank is a vendor's own numbering, and
    placing it needs *that NE's* whole rank set — which an aggregate does not have. Counting it
    as `low` would let this panel and the alarm's own pill disagree about the same alarm."""
    engine, _queue, _app = await authutil.make_env(store)
    # **Driven through the learned arm rather than written into the column** (v0.21.0). D5 made
    # `severity_source` a column the ingest path writes, so an `UPDATE` that set `severity` alone
    # would leave a row claiming a value with no provenance — a state the code cannot produce.
    # Confirming the NE's severity field and sending a trap that carries a vendor number on it is
    # what actually happens on such an estate.
    ne_id = await store.ne_id(DEV, BASE)
    engine.ne_severity[ne_id] = SEV_OID
    async with store.lock:
        await engine._process(_event(CLS_A, "vendor", "20", BASE))
        await store.commit()

    assert await _alarm_severity(store, "vendor") == ("20", 20)
    census = await _census(store)
    assert census["vendor_scaled"] == 1, "a rank outside the vocabulary was silently dropped"
    assert census["placed"] == {}, "a vendor's own number was placed on the bundled scale"
    assert census["unplaced"] == 0, "a severity the appliance DID learn was reported as unknown"


async def test_the_band_boundary_is_derived_from_the_vocabulary_not_written_as_four() -> None:
    """F92's lesson in one constant: a band added to `SEVERITY_VOCAB` moves the line with it."""
    from netcorenoc.ingest.vocabulary import known_oids
    from netcorenoc.store.situations import read_models

    assert max(known_oids.SEVERITY_VOCAB.values()) == read_models.VOCAB_MAX_RANK
    assert known_oids.severity_rank("indeterminate") == read_models.VOCAB_MAX_RANK


async def test_the_census_scope_is_a_query_filter_and_not_a_render_filter(store: Store) -> None:
    """F35/F38, and F32's volume oracle. `unplaced` rising with nothing visible to explain it
    says *"a storm is happening somewhere you cannot see"*, so the scope is in the WHERE clause
    and an empty scope counts nothing at all."""
    engine, _queue, _app = await authutil.make_env(store)
    async with store.lock:
        await engine._process(_event(CLS_A, "mine", "chartreuse", BASE))
        await store.commit()
    ne_id = await store.ne_id(DEV, BASE)

    assert (await _census(store, ne_ids=None))["active"] == 1
    assert (await _census(store, ne_ids=frozenset({ne_id})))["active"] == 1
    outside = await _census(store, ne_ids=frozenset({ne_id + 999}))
    assert outside["active"] == 0 and outside["unplaced"] == 0, (
        "an out-of-scope alarm reached a scoped principal's census"
    )
    empty = await _census(store, ne_ids=frozenset())
    assert empty == {
        "active": 0,
        "placed": {},
        "unplaced": 0,
        "vendor_scaled": 0,
        "declared": 0,
        # v0.17.1: three zeros here are not the defect prime directive 1 names. That one is a band
        # count of zero over alarms nobody placed — a claim about alarms. This is a breakdown of
        # the empty set, read by a principal who can see no NE, and every arm of it is genuinely 0.
        "provenance": {"declared": 0, "imported": 0, "standard": 0, "learned": 0, "builtin": 0},
    }, "a principal who can see no NE was given a count of something"


# --------------------------------------------------------------------------------------------
# The standard read at the census (v0.17.1, DECISIONS #337/#338/#340/#341). The one number this
# release exists to move: how many active alarms carry a placed severity, and where each came
# from. `unplaced` stays a first-class count and every test below checks it did not become a zero.
# --------------------------------------------------------------------------------------------


#: The ALARM-MIB perceived-severity column the lab's NEs emit (RFC 3877). Named rather than
#: repeated, because v0.21.0 has three tests that need to send a trap carrying it.
STD_SEV_OID = "1.3.6.1.2.1.118.1.2.2.1.4"


def _carrying(cls: str, inst: str, word: str, ts: float) -> TrapEvent:
    """A trap whose ALARM-MIB severity column carries `word`, as the lab's NEs emit it."""
    return TrapEvent(
        device=DEV,
        trap_oid=cls,
        instance=inst,
        ts=ts,
        varbinds=[
            Varbind(oid=ID_OID, kind="str", value=inst),
            Varbind(oid=STD_SEV_OID, kind="str", value=word),
        ],
    )


async def test_a_trap_that_carried_its_own_severity_is_placed_from_the_standard(
    store: Store,
) -> None:
    """**The number this release moves**, at the layer that produces it.

    v0.17.0 placed nothing on the lab corpus, because the learned arm needs 50 closed alarms to
    confirm an ordering and a lab run closes far fewer (F124). The trap said `critical` the whole
    time. This reads the word it said.
    """
    engine, _queue, _app = await authutil.make_env(store)
    async with store.lock:
        await engine._process(_carrying(CLS_A, "olt-1", "critical", BASE))
        await engine._process(_carrying(CLS_A, "olt-2", "major", BASE + 1))
        await engine._process(_event(CLS_B, "quiet", "chartreuse", BASE + 2))
        await store.commit()

    census = await _census(store)
    assert census["active"] == 3
    assert census["placed"] == {"0": 1, "1": 1}, (
        "the severity the device itself transmitted was not read; v0.17.0's answer was {} over "
        "every alarm, and the trap carried the word all along"
    )
    assert census["provenance"]["standard"] == 2, "a placed severity has no stated provenance"
    assert census["provenance"] == {
        "declared": 0,
        "imported": 0,
        "standard": 2,
        "learned": 0,
        "builtin": 0,
    }
    assert census["unplaced"] == 1, (
        "the alarm whose trap carried no severity word stopped being unplaced — which is the "
        "fabrication prime directive 2 forbids, dressed as an improvement in the number"
    )
    assert census["declared"] == 0, "a standard read was reported as an operator's declaration"


async def test_a_declaration_outranks_the_word_the_trap_carried(store: Store) -> None:
    """#338's precedence, and `PREREGISTRATION-0.10.0.md` §6 at the same time.

    The operator's gesture is the only evidence in the building. A severity this repository read
    out of a standard column is knowledge, not evidence, so when the two disagree the human wins
    and the census says `declared` — never both, and never an average of them.
    """
    engine, _queue, _app = await authutil.make_env(store)
    async with store.lock:
        await engine._process(_carrying(CLS_A, "olt-1", "critical", BASE))
        await store.commit()
    class_a = await store.class_id(CLS_A, BASE)

    before = await _census(store)
    assert before["placed"] == {"0": 1} and before["provenance"]["standard"] == 1

    async with store.lock:
        await store.set_label("severity", class_a, "warning", BASE + 100)
        await store.commit()

    after = await _census(store)
    assert after["placed"] == {"3": 1}, (
        "the operator declared `warning` over a trap that said `critical` and the appliance kept "
        "its own reading — the overrule this release exists to give them does not work"
    )
    assert after["provenance"] == {
        "declared": 1,
        "imported": 0,
        "standard": 0,
        "learned": 0,
        "builtin": 0,
    }
    assert after["declared"] == 1
    assert after["active"] == 1 and after["unplaced"] == 0


async def test_the_standard_read_outranks_a_learned_severity(store: Store) -> None:
    """#338's second edge. The trap's own word is a statement by the device about this alarm; the
    learned rank is an inference this appliance drew across many. When they disagree the
    statement wins, and the census says which one it used.

    **v0.21.0 moves where the precedence is decided, not what it decides** (D5). It used to be a
    read-time comparison in `severity_census`; it is now `severity.place`, once, on the ingest
    path — which is the only place D4's severity rule can read it from. So this drives a trap that
    carries BOTH a standard word and a value on the NE's confirmed learned field, which is the
    situation the precedence exists for, instead of writing a disagreement into the column that
    the code can no longer produce.
    """
    engine, _queue, _app = await authutil.make_env(store)
    ne_id = await store.ne_id(DEV, BASE)
    engine.ne_severity[ne_id] = SEV_OID
    conflicted = TrapEvent(
        device=DEV,
        trap_oid=CLS_A,
        instance="olt-1",
        ts=BASE,
        varbinds=[
            Varbind(oid=SEV_OID, kind="str", value="minor"),  # what the appliance LEARNED to read
            Varbind(oid=STD_SEV_OID, kind="str", value="major"),  # what the DEVICE said
        ],
    )
    async with store.lock:
        await engine._process(conflicted)
        await store.commit()

    assert await _alarm_severity(store, "olt-1") == ("major", 1), (
        "the learned inference overrode the device's own word on the alarm row itself"
    )
    census = await _census(store)
    assert census["placed"] == {"1": 1}, "the learned inference overrode the device's own word"
    assert census["provenance"] == {
        "declared": 0,
        "imported": 0,
        "standard": 1,
        "learned": 0,
        "builtin": 0,
    }


async def test_a_learned_severity_still_places_an_alarm_whose_trap_said_nothing(
    store: Store,
) -> None:
    """The learned arm is not removed by this release, only outranked. An estate large enough to
    confirm an ordinality (F124) still gets its severities, and they are still labelled.

    Driven through the confirmed field rather than written into the column, for the reason the
    vendor-scale test above gives: since D5 the provenance is written beside the value by the one
    call that places it, so a direct `UPDATE` produces a row the code cannot.

    **The learned field carries `2`, not `minor`, and that is the point of the arm.** The standard
    read is keyed on the VALUE and not on the OID (`known_oids.standard_severity` says why at
    length), so a field whose values happen to be X.733 words is read as `standard` whichever OID
    carries it — correctly, because the device did transmit the word. The learned arm exists for
    the other estate: the one whose severity field is a vendor numbering that means nothing until
    `confirm_ordinality` has ordered it against observed lifetimes.
    """
    engine, _queue, _app = await authutil.make_env(store)
    ne_id = await store.ne_id(DEV, BASE)
    engine.ne_severity[ne_id] = SEV_OID
    async with store.lock:
        await engine._process(_event(CLS_A, "learned-1", "2", BASE))
        await store.commit()

    assert await _alarm_severity(store, "learned-1") == ("2", 2)
    census = await _census(store)
    assert census["placed"] == {"2": 1}
    assert census["provenance"] == {
        "declared": 0,
        "imported": 0,
        "standard": 0,
        "learned": 1,
        "builtin": 0,
    }


async def test_the_provenance_arms_account_for_every_placed_alarm(store: Store) -> None:
    """**The arithmetic a reader can check on screen**: the arms sum to `active - unplaced`.

    Derived from the census rather than written as a total, so an arm added in a later release
    without being counted fails here instead of making the panel quietly not add up.
    """
    engine, _queue, _app = await authutil.make_env(store)
    ne_id = await store.ne_id(DEV, BASE)
    async with store.lock:
        await engine._process(_carrying(CLS_A, "std-1", "critical", BASE))
        await engine._process(_carrying(CLS_A, "std-2", "minor", BASE + 1))
        await engine._process(_event(CLS_B, "none-1", "chartreuse", BASE + 2))
        # Confirmed only now, so the three traps above took the arms they were meant to: the
        # first two the standard read, the third nothing at all.
        engine.ne_severity[ne_id] = SEV_OID
        # `3`, not `warning`: a vocabulary word would be read by the standard arm whichever OID
        # carried it, which is the correct precedence and the wrong arm for this assertion.
        await engine._process(_event(CLS_B, "learn-1", "3", BASE + 3))
        await store.commit()
    class_a = await store.class_id(CLS_A, BASE)
    async with store.lock:
        await store.set_label("severity", class_a, "major", BASE + 100)
        await store.commit()

    census = await _census(store)
    placed_total = sum(census["placed"].values()) + census["vendor_scaled"]
    assert sum(census["provenance"].values()) == placed_total, (
        f"the provenance arms {census['provenance']} do not account for the {placed_total} "
        "placed alarms — a severity is on screen with no source behind it"
    )
    assert placed_total + census["unplaced"] == census["active"], (
        f"placed {placed_total} + unplaced {census['unplaced']} != active {census['active']}: "
        "an alarm is in neither column, so the panel does not add up"
    )
    assert census["provenance"] == {
        "declared": 2,
        "imported": 0,
        "standard": 0,
        "learned": 1,
        "builtin": 0,
    }
    assert census["unplaced"] == 1


async def test_a_torn_varbinds_blob_cannot_reach_the_census_at_all(store: Store) -> None:
    """A stats route the console polls must not 500 the whole estate over one unreadable row.

    **v0.21.0 changes how this is true, and the change is a declared behaviour change** (D5). The
    census used to parse `alarm.varbinds` on every row to find a severity word, so it needed a
    defence — `_varbinds_of` — against a blob that would not parse. The placement moved to the
    ingest path, the provenance is a column, and **this read touches no JSON at all**, so there is
    nothing left on the route for a torn blob to break.

    The visible consequence, stated rather than discovered: corrupting `alarm.varbinds` after
    ingest **no longer unplaces the alarm**. That is the better answer. The severity was placed
    when the trap arrived and was recorded on the row; a later corruption of a different column is
    not evidence that the device never said `critical`. The old behaviour re-derived the answer on
    every read and so could lose it to damage that happened afterwards.

    What is asserted here is the property, not the implementation: torn rows, well-formed rows
    that are not varbind lists, and an intact neighbour — the census answers, and answers the same
    thing it would have with no damage at all.

    **v0.31.0 (ADR #452): a torn blob cannot reach the census because it cannot reach the row.**
    `alarm.varbinds` is `jsonb`, so PostgreSQL refuses text that does not parse — asserted below for
    every torn blob this test used to write. The census is then asserted on the undamaged row, and
    against every well-formed blob that is not a varbind list, which the column does accept.
    """
    engine, _queue, _app = await authutil.make_env(store)
    async with store.lock:
        await engine._process(_carrying(CLS_A, "torn", "critical", BASE))
        await engine._process(_carrying(CLS_A, "intact", "major", BASE + 1))
        await store.commit()
        with pytest.raises(asyncpg.exceptions.InvalidTextRepresentationError, match="json"):
            await store.conn.execute(
                "UPDATE alarm SET varbinds='[{\"oid\": \"1.3.6.1' WHERE instance='torn'"
            )
        await store.rollback()

    census = await _census(store)
    assert census["active"] == 2
    assert census["unplaced"] == 0, "a column the census does not read changed what it reported"
    assert census["placed"] == {"0": 1, "1": 1}, (
        "the severity placed at ingest was lost to damage in an unrelated column"
    )
    assert census["provenance"] == {
        "declared": 0,
        "imported": 0,
        "standard": 2,
        "learned": 0,
        "builtin": 0,
    }

    # **Well-formed JSON that is not a list of varbinds**, and the truncated case above. Both used
    # to be paths through a parser on this route; now neither is a path at all. The assertion is
    # that the census is *indifferent* to every one of them — which is a stronger claim than the
    # old "it degrades gracefully", and the only one worth making once the parser is gone.
    for blob in ("42", '"critical"', '{"oid": "1.3.6.1"}', "null"):
        async with store.lock:
            await store.conn.execute("UPDATE alarm SET varbinds=? WHERE instance='torn'", (blob,))
            await store.commit()
        again = await _census(store)
        assert again == census, f"varbinds={blob!r} changed a census that does not read it: {again}"
    # The two blobs that are not JSON at all: refused by the column, so the census never sees them.
    for blob in ("", "[{"):
        async with store.lock:
            with pytest.raises(asyncpg.exceptions.InvalidTextRepresentationError, match="json"):
                await store.conn.execute(
                    "UPDATE alarm SET varbinds=? WHERE instance='torn'", (blob,)
                )
            await store.rollback()
        again = await _census(store)
        assert again == census, f"varbinds={blob!r} changed a census that does not read it: {again}"


# -- v0.21.0, D5: the row is placed, and the severity column is never an entity ----------------
#
# II.1's bar, stated by the brief and asserted here: *"a trap that carries a registered
# perceived-severity column is placed from it, every time, with provenance `standard`"*.


async def test_the_alarm_row_itself_carries_the_severity_and_its_source(store: Store) -> None:
    """**The measurement this release was written for.**

    Fourteen cut/repair cycles of the shipped lab at v0.20.0: 30 alarms, 29 of whose traps carried
    an X.733 severity word, and `alarm.severity` NULL in **every row**. v0.17.1 taught the CENSUS
    to read the word; the ingest path never learned to. D4's severity rule runs at ingest, where
    there is no census, so *"collect only critical alarms"* would have admitted nothing on any
    estate and looked like it worked.

    This asserts the row rather than the census, because the row is what the rule reads.
    """
    engine, _queue, _app = await authutil.make_env(store)
    async with store.lock:
        await engine._process(_carrying(CLS_A, "olt-1", "critical", BASE))
        await engine._process(_carrying(CLS_A, "olt-2", "major", BASE + 1))
        await engine._process(_event(CLS_B, "no-severity-column", "chartreuse", BASE + 2))
        await store.commit()
        cur = await store.conn.execute(
            "SELECT instance, severity, severity_rank, severity_source FROM alarm ORDER BY instance"
        )
        rows = [tuple(r) for r in await cur.fetchall()]

    assert rows == [
        ("no-severity-column", None, None, None),
        ("olt-1", "critical", 0, "standard"),
        ("olt-2", "major", 1, "standard"),
    ], "the severity a device transmitted is not on the alarm row the ingest path writes"


async def test_a_severity_column_is_never_promoted_as_the_entity_discriminator() -> None:
    """II.1(c), and the defect it actually caused. `critical` is not a piece of equipment.

    **Measured at v0.20.0**, fourteen cycles of the lab: `1.3.6.1.2.1.118.1.2.2.1.4` — the RFC 3877
    perceived-severity column — promoted as the entity discriminator on NE 1 with `n_obs=230,
    n_distinct=2, score=0.659`. It wins because `ENTITY_PROMOTE_OBS = 200` and it is the
    most-observed varbind on any NE: every trap carries it, so it crosses the observation floor
    first, and on that lab it was the only candidate to cross it at all.

    The consequence is not confined to severity. `_resolve_entity` makes the finest chain value the
    dedup INSTANCE, so every alarm on that NE was then keyed on its severity word: six ONUs' loss
    of signal collapsed into one row called `major`, and the appliance created four entities named
    `major`, `minor`, `critical` and `cleared`.

    The fixture below is that estate in miniature: a severity column observed far more often than
    the real identifier, which is exactly the shape that made it win.
    """
    profiler = VarbindProfiler()
    ne_id = 1
    for i in range(300):
        cls_id = 1 if i % 2 == 0 else 2
        profiler.observe(
            ne_id,
            cls_id,
            [
                ("1.3.6.1.2.1.118.1.2.2.1.4", _SEV_CYCLE[i % 3]),  # the severity column
                (ID_OID, f"port-{i % 7}"),  # the real identifier
            ],
            BASE + i,
        )

    assert profiler.speaks_severity(ne_id, "1.3.6.1.2.1.118.1.2.2.1.4")
    assert not profiler.speaks_severity(ne_id, ID_OID)

    chain = profiler.promotion_chain(ne_id)
    promoted = [c.varbind_oid for c in chain or []]
    assert "1.3.6.1.2.1.118.1.2.2.1.4" not in promoted, (
        f"the X.733 severity column was promoted as an entity discriminator: {promoted}"
    )
    best = profiler.best_promotable(ne_id)
    assert best is None or best.varbind_oid != "1.3.6.1.2.1.118.1.2.2.1.4"


async def test_a_real_discriminator_that_happens_to_take_one_severity_word_still_promotes() -> None:
    """The control for the test above, and the reason it tests **all** the values.

    A per-port identifier where one port is called `minor` is a real discriminator with an
    unfortunate value. Excluding it would be the guard guessing, and would silently stop the
    profiler subdividing an NE because of one string.
    """
    profiler = VarbindProfiler()
    ne_id = 1
    names = ["minor", "port-b", "port-c", "port-d", "port-e", "port-f", "port-g"]
    for i in range(300):
        profiler.observe(
            ne_id,
            1 if i % 2 == 0 else 2,
            [(ID_OID, names[i % len(names)])],
            BASE + i,
        )

    assert not profiler.speaks_severity(ne_id, ID_OID), (
        "one severity-shaped value among seven disqualified a genuine discriminator"
    )
    chain = profiler.promotion_chain(ne_id)
    assert chain is not None and [c.varbind_oid for c in chain] == [ID_OID]
