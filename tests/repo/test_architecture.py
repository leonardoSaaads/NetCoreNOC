"""Architecture guards (v0.7.2): module size with a shrink-only debt allowlist, and route order.

Both are pure-stdlib, dev-only, and assert the *shape* of the tree rather than its behaviour.
They are deliberately installed **before** the v0.7.2 `api.py` split, against the unmodified
v0.7.1 tree, so every step of that split is measured by a rule that predates it and cannot have
been shaped to fit the outcome (DECISIONS #81).

`docs/architecture/MODULE-ARCHITECTURE.md` is the document these enforce.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from netcorenoc.store import Store

import authutil
import paths
import util

REPO_ROOT = paths.REPO_ROOT
PKG = REPO_ROOT / "src" / "netcorenoc"

# --- the module-size guard ---------------------------------------------------------------

# `MODULE-ARCHITECTURE.md` §2: a module owns one noun or one decision. Over ~250 lines is a
# smell; over this many it is debt with a named owner.
MAX_MODULE_LINES = 400

# Modules over the limit today, each mapped to its measured line count and the release that owns
# the fix. Two rules make this a ratchet rather than a comment, and both are asserted below:
#
#   * the allowlist may only ever SHRINK — a module that drops to or below MAX_MODULE_LINES must
#     be removed from it, so stale exemptions cannot accumulate;
#   * an allowlisted module may not GROW — its recorded count is an upper bound, so debt is
#     allowed to exist but is not allowed to compound.
#
# Adding an entry here is therefore a visible, arguable diff, which is the entire point.
DEBT_ALLOWLIST: dict[str, tuple[int, str]] = {}

# The names permitted to appear in `DEBT_ALLOWLIST`. Enforced by
# `test_no_module_may_join_the_allowlist`, which is the half of "only shrinks" that did not exist
# before v0.7.3: the original pair of tests caught a *stale* entry but would have let a **new** one
# through green. This set shrinks when a module is fixed and never grows.
#
# v0.7.3 removed `store.py` (and the transitional `store/_all.py` it was `git mv`-d to) and
# `main.py`. v0.7.4 removed the last three — `shaping.py`, `rbac.py` and `varbind_profile.py` — so
# the set is now **empty**, and any module added to DEBT_ALLOWLIST fails immediately.
#
# An empty allowlist that nothing defends is a coincidence, not a guarantee. Both direction tests
# are kept for exactly that reason: `test_allowlist_only_shrinks` catches a stale entry, and
# `test_no_module_may_join_the_allowlist` catches a new one. The second is the one that matters
# now, because the first has nothing left to check.
ALLOWLIST_MEMBERSHIP_CEILING: frozenset[str] = frozenset()


# Modules that are over the guard by **deliberate, permanent design**, mapped to the invariant
# that forbids splitting them. This is NOT the debt allowlist and the difference is the whole
# point (v0.7.3, DECISIONS #91):
#
#   * `DEBT_ALLOWLIST` means *"too big, will be fixed by release N"*. It carries an owner and a
#     date because someone intends to do the work.
#   * `COHESION_EXEMPT` means *"large because an invariant requires it, and there is no release in
#     which that stops being true"*. It carries **no owner and no date**, because there is no fix —
#     and the absence is asserted below, so the two can never blur into each other.
#
# Conflating them would corrupt the one guard this project has against structural drift: a debt
# entry nobody intends to pay is a promise in CI that gets quietly re-dated the first time it is
# inconvenient, which is how a ratchet becomes a comment.
#
# Five constraints, each with its own test: the reason must cite an invariant **by name** from
# MODULE-ARCHITECTURE.md §1; a module may be in one list or the other, never both; entries carry
# no owner and no fix date; an exempt module may not grow past its recorded count; and at most
# MAX_COHESION_EXEMPT entries may exist, so the escape hatch cannot become the default.
MAX_COHESION_EXEMPT = 2

COHESION_EXEMPT: dict[str, str] = {
    # Note what is NOT here: an owner, a release, a date. `engine.py` is 542 lines because the
    # whole ingest path has to be readable in one place — a reviewer must be able to confirm,
    # without following imports, that nothing on it takes a lock, does I/O, or awaits where it must
    # not. There is no release in which that stops being true, so there is nothing to schedule.
    "engine/operate/engine.py": (
        "ingestion is sacred (MODULE-ARCHITECTURE.md §1): the batch lock and every decision that "
        "reasons about it stay in one file, because the invariant is only auditable if the ingest "
        "path can be read without following imports"
    ),
}

# The recorded line count of each cohesion-exempt module. Separate from the reason string so the
# reason stays a sentence about an invariant and never acquires a number that looks like a target.
# v0.8.0: 542 -> 580. Raised deliberately, argued in DECISIONS #108, and paid for by
# `test_the_engine_holds_no_capture_logic` below — the ceiling is a number, and what the exemption
# actually means is that invariant. The 38 lines are call sites and two attribute assignments;
# every capture decision lives in `capture.py`. A raise without a compensating control is how a
# ratchet becomes a comment, which is the failure this whole section exists to prevent.
#
# v0.15.1: 580 -> 545, and it FELL because the metric changed rather than because the file did
# (DECISIONS #218). `engine.py` is 569 lines, 24 of which are imports; the number here is now what
# a reviewer has to read to audit the batch lock, which is what the exemption was always about.
# v0.18.0: 545 -> 566, and it is the v0.8.0 shape exactly — **call sites, not decisions**. The
# 21 lines are: `oid_root(item.trap_oid)` on the `WindowAlarm` the correlator already builds
# (F135, seven lines because the constructor wraps), one `self.monitor.observe(...)` after
# `_assign_situation` with the comment saying why it is last (Part II), one attribute in
# `__init__`, and a return value plus docstring on `_assign_situation` so the engine can tell the
# monitor how many situations an arriving alarm fused — a fact only the engine has.
#
# Paid for the same way: `test_the_engine_holds_no_monitoring_logic` below asserts the thing the
# number is a proxy for. Every counter, every histogram bucket and every rate lives in
# `engine/correlate/monitor.py`; `engine.py` gets one call.
#
# v0.21.0: 566 -> 599, and it is the v0.8.0 and v0.18.0 shape for the third time — **call sites,
# not decisions**. The 33 lines are: two attributes in `__init__` with the comment saying what
# they are; the `windows.decide(...)` call and the comment placing it in the batch (Part V); the
# `ledger.observe_suppressed(...)` call and its early return; one `teaches` assignment with the
# comment that is ADR #372 in four lines; three `if teaches:` guards around calls that already
# existed; the `_seed_clear_pair` move and the measurement that forced it; and one
# `_maintenance_windows(now)` line in the sweep.
#
# **Every decision is elsewhere and the compensating control says so.** `engine/mw/rules.py` holds
# what a rule admits, `engine/mw/index.py` holds the per-trap check, `engine/mw/ledger.py` holds
# what a suppressed trap leaves behind, and `engine/operate/maintenance.py` holds the sweep.
# `test_the_engine_holds_no_maintenance_window_logic` below asserts that, and
# `tests/lifecycle/test_maintenance_window.py::test_the_per_trap_check_performs_no_query` reads the
# AST of the whole `engine/mw/` package and fails on an `await` or an I/O call — which is the
# property the exemption is actually about, rather than the number.
#
# v0.27.0: 599 -> 605, and it is the same bargain for the fourth time — **call sites, not
# decisions**. The six lines are: three attributes in `__init__` with one comment (the rejected
# proposals, the league's latencies, the live shadow); the reload of the rejected proposals in
# `start`; one `proposals.route(...)` call whose result `_assign_situation` executes (and a
# `routed.act` where a literal was); one `league_shadow.observe(...)` after the shadow call; and
# one `proposals.lapse(...)` line in the sweep. The merge loop got *shorter*.
#
# Paid for by `test_the_engine_holds_no_proposal_or_league_logic` below: which situation is
# confirmed, what a proposal folds, what was rejected, which model decides and how the challengers
# are sampled are all decided in `engine/operate/proposals.py`, `engine/model/league_judge.py` and
# `engine/evaluation/league_shadow.py`, and the test fails on their vocabulary appearing here.
COHESION_EXEMPT_CEILING: dict[str, int] = {"engine/operate/engine.py": 605}

# The invariant names a COHESION_EXEMPT reason may cite, taken from MODULE-ARCHITECTURE.md §1.
# A reason that cites nothing in this set is an assertion nobody has had to defend.
NAMED_INVARIANTS = frozenset({"ingestion is sacred"})


def _modules() -> dict[str, int]:
    """Every ``.py`` under ``src/netcorenoc``, keyed by its package-relative path, with the number
    of lines that are **not import statements** (DECISIONS #218).

    v0.15.1 made every moved module's import path two components longer, and `ruff format` wraps
    what no longer fits in 100 characters. That pushed `capture.py` from 398 lines to 402 — over a
    guard about *"one noun or one decision"* — without a line of its substance changing. Measuring
    the body is the honest version of what this guard was always asking, and it means a package
    reorganisation can never consume a module's budget. Nothing is lost: an import statement cannot
    hold logic, so there is nowhere for size to hide.

    `learn.py` and `promotion.py` sit at exactly 400 total lines, so this is structural rather than
    a single awkward file.
    """
    return {
        str(path.relative_to(PKG)): len(_body(path.read_text(encoding="utf-8")).splitlines())
        for path in sorted(PKG.rglob("*.py"))
    }


def test_modules_discovered() -> None:
    """Guard the guard: a glob that matched nothing would make every assertion below vacuous."""
    modules = _modules()
    assert len(modules) >= 20, modules
    assert "crosscutting/rbac/tables.py" in modules


def test_no_module_exceeds_the_size_guard() -> None:
    """No module over MAX_MODULE_LINES except allowlisted debt or a cohesion exemption."""
    over = [
        f"{name} ({count} lines)"
        for name, count in _modules().items()
        if count > MAX_MODULE_LINES and name not in DEBT_ALLOWLIST and name not in COHESION_EXEMPT
    ]
    assert not over, (
        f"module(s) over the {MAX_MODULE_LINES}-line guard and not on the debt allowlist:\n  "
        + "\n  ".join(over)
        + "\n\nSplit the module (MODULE-ARCHITECTURE.md §2), or add it to DEBT_ALLOWLIST with the "
        "release that will fix it — which is a deliberate, reviewable decision, not a formality."
    )


def test_allowlisted_modules_have_not_grown() -> None:
    """Debt may exist; it may not compound. Each entry's recorded count is an upper bound."""
    modules = _modules()
    grown = [
        f"{name}: {modules[name]} lines, allowlisted at {recorded}"
        for name, (recorded, _owner) in DEBT_ALLOWLIST.items()
        if name in modules and modules[name] > recorded
    ]
    assert not grown, (
        "allowlisted module(s) grew:\n  "
        + "\n  ".join(grown)
        + "\n\nThe allowlist is a ceiling, not a licence. Take the addition somewhere else."
    )


def test_allowlist_only_shrinks() -> None:
    """An entry that no longer needs an exemption must be removed, so the list cannot go stale."""
    modules = _modules()
    stale = [
        f"{name} ({modules[name]} lines)"
        for name in DEBT_ALLOWLIST
        if name in modules and modules[name] <= MAX_MODULE_LINES
    ]
    assert not stale, (
        "DEBT_ALLOWLIST entries that are now within the guard — delete them:\n  "
        + "\n  ".join(stale)
        + "\n\nThe allowlist may only ever shrink."
    )


def test_allowlist_names_only_real_modules() -> None:
    """A renamed or deleted module leaves a dead entry that would silently exempt nothing."""
    modules = _modules()
    missing = [name for name in DEBT_ALLOWLIST if name not in modules]
    assert not missing, f"DEBT_ALLOWLIST names module(s) that do not exist: {missing}"


def test_no_module_may_join_the_allowlist() -> None:
    """The other half of "only shrinks", which until v0.7.3 nothing actually asserted.

    `test_allowlist_only_shrinks` catches an entry that is no longer *needed*. It does not catch a
    **new** entry — and "the allowlist may only shrink" is a claim about membership in both
    directions. Without this, a contributor could add a module and every guard would stay green,
    which is precisely the ratchet-becomes-a-comment failure DECISIONS #91 describes.

    `ALLOWLIST_MEMBERSHIP_CEILING` is the set of names permitted to appear. It shrinks as modules
    are fixed and it never grows: adding a name here is the visible, arguable diff.
    """
    joined = sorted(set(DEBT_ALLOWLIST) - ALLOWLIST_MEMBERSHIP_CEILING)
    assert not joined, (
        f"module(s) newly added to DEBT_ALLOWLIST: {joined}. The allowlist may only ever shrink. "
        "Split the module instead — or, if an invariant genuinely forbids splitting it, argue for "
        "COHESION_EXEMPT, which carries no owner because it admits there is no fix."
    )


# --- the cohesion exemption, and its five constraints ------------------------------------


def test_cohesion_exempt_names_only_real_modules() -> None:
    """A dead entry would silently exempt nothing while looking like it exempted something."""
    modules = _modules()
    missing = [name for name in COHESION_EXEMPT if name not in modules]
    assert not missing, f"COHESION_EXEMPT names module(s) that do not exist: {missing}"
    orphan = sorted(set(COHESION_EXEMPT_CEILING) - set(COHESION_EXEMPT))
    assert not orphan, f"COHESION_EXEMPT_CEILING has entries with no exemption: {orphan}"


def test_every_cohesion_exemption_cites_a_named_invariant() -> None:
    """Constraint 1. The reason must cite an invariant **by name** from
    MODULE-ARCHITECTURE.md §1 — not "it's cohesive", which is what everyone says about their file.
    """
    unjustified = [
        f"{name}: {reason!r}"
        for name, reason in COHESION_EXEMPT.items()
        if not any(invariant in reason.lower() for invariant in NAMED_INVARIANTS)
    ]
    assert not unjustified, (
        "COHESION_EXEMPT entries that cite no named invariant:\n  "
        + "\n  ".join(unjustified)
        + f"\n\nThe reason must name one of {sorted(NAMED_INVARIANTS)} from "
        "MODULE-ARCHITECTURE.md §1. An exemption whose justification is a feeling is a waiver."
    )


def test_no_module_is_both_debt_and_cohesion_exempt() -> None:
    """Constraint 2. The two lists mean opposite things: "will be fixed" and "will never be".

    A module in both would be claiming an owner intends to split it *and* that an invariant
    forbids splitting it. One of those is false, and the guard could not tell you which.
    """
    both = sorted(set(DEBT_ALLOWLIST) & set(COHESION_EXEMPT))
    assert not both, (
        f"module(s) in both DEBT_ALLOWLIST and COHESION_EXEMPT: {both}. Debt is temporary and has "
        "an owner; a cohesion exemption is permanent and has none. Pick one."
    )


def test_cohesion_exemptions_carry_no_owner_and_no_fix_date() -> None:
    """Constraint 3. **This is the semantic difference from the debt allowlist**, asserted.

    A `DEBT_ALLOWLIST` value is `(lines, "v0.7.4 — do the thing")`. A `COHESION_EXEMPT` value is a
    bare reason with no release and no date, because there is no release in which the invariant
    stops being true. If a reason ever names one, the entry is debt in disguise and belongs in the
    other list, where the ratchet applies to it.
    """
    dated = [
        f"{name}: {reason!r}"
        for name, reason in COHESION_EXEMPT.items()
        if re.search(r"\bv\d+\.\d+(\.\d+)?\b|\b20\d\d\b", reason)
    ]
    assert not dated, (
        "COHESION_EXEMPT entries naming a release or a date:\n  "
        + "\n  ".join(dated)
        + "\n\nAn exemption with a fix date is debt. Move it to DEBT_ALLOWLIST, where the "
        "shrink-only ratchet will hold whoever wrote it to that date."
    )


def test_cohesion_exempt_modules_have_not_grown() -> None:
    """Constraint 4. Exempt from the guard is not exempt from a ceiling.

    "This file may be large because an invariant requires it" is not "this file may grow without
    limit". The recorded count is an upper bound, exactly as it is for allowlisted debt.
    """
    modules = _modules()
    grown = [
        f"{name}: {modules[name]} lines, exempted at {recorded}"
        for name, recorded in COHESION_EXEMPT_CEILING.items()
        if name in modules and modules[name] > recorded
    ]
    assert not grown, (
        "cohesion-exempt module(s) grew:\n  "
        + "\n  ".join(grown)
        + "\n\nThe invariant justifies the current size, not any future size. Take the addition "
        "somewhere else, or argue the new number on its own merits."
    )


def test_cohesion_exempt_is_capped() -> None:
    """Constraint 5. The escape hatch may not become the default.

    Two is enough for a project this size to express "large by design" honestly. A third entry
    means either the rule is wrong or someone is using this list to avoid an argument, and both
    of those deserve a conversation rather than a green build.
    """
    assert len(COHESION_EXEMPT) <= MAX_COHESION_EXEMPT, (
        f"COHESION_EXEMPT holds {len(COHESION_EXEMPT)} entries, over the cap of "
        f"{MAX_COHESION_EXEMPT}: {sorted(COHESION_EXEMPT)}"
    )


def test_cohesion_exempt_modules_actually_need_the_exemption() -> None:
    """Guard the guard: an entry for a module that now fits is stale and must be deleted.

    The same rule `test_allowlist_only_shrinks` applies to debt. A list that keeps entries it no
    longer needs stops describing the tree.
    """
    modules = _modules()
    stale = [
        f"{name} ({modules[name]} lines)"
        for name in COHESION_EXEMPT
        if name in modules and modules[name] <= MAX_MODULE_LINES
    ]
    assert not stale, (
        "COHESION_EXEMPT entries that are now within the guard — delete them:\n  "
        + "\n  ".join(stale)
    )


#: The nesting budget, and what each level is allowed to say. Until v0.15.1 this was one level —
#: "where earned, never two" — and it was earned twice, by `api/` and by `store/`. #207 spends the
#: second level on the layer, so a path now reads `<layer>/<domain>/<module>.py` and there is no
#: third thing it may say (DECISIONS #210).
MAX_NESTING = 2


def test_the_package_is_at_most_two_levels_deep() -> None:
    """`architecture.md`: two levels of nesting, where earned. Never three.

    The budget is spent, deliberately and completely: level one is the layer, level two is the
    domain inside `engine/` (or the package inside `crosscutting/`). A third would be a directory
    nobody can name — which is how a tree stops being a description and becomes a filing habit.
    """
    deep = [
        str(path.relative_to(PKG))
        for path in PKG.rglob("*.py")
        if len(path.relative_to(PKG).parts) > MAX_NESTING + 1
    ]
    assert not deep, f"modules nested more than {MAX_NESTING} levels deep: {deep}"


def test_the_nesting_budget_is_spent_rather_than_merely_available() -> None:
    """The control on the guard above: a limit nothing reaches is a limit nobody has tested.

    Without this, `MAX_NESTING` could be raised to any number and every assertion would still pass.
    """
    depths = {len(path.relative_to(PKG).parts) for path in PKG.rglob("*.py")}
    assert max(depths) == MAX_NESTING + 1, (
        f"the deepest module sits at {max(depths) - 1} level(s) of nesting and the budget is "
        f"{MAX_NESTING}. A budget with headroom nothing uses is a number, not a rule."
    )


# --- the route-order parity baseline -----------------------------------------------------

# The ordered (method, path) list on the app built at v0.7.1, recorded in
# docs/gates/v0.7.2-phase-0.md §5.1. FastAPI matches paths in **registration order**, so this
# sequence is behaviour: `/api/situations` before `/api/situations/{sid}`, and
# `/api/scorer/preview` before `/api/scorer/rollback` before `/api/scorer`'s own POST, all decide
# which handler a request reaches. The v0.7.2 split calls its nine `register()` functions in this
# order for exactly that reason.
ROUTE_ORDER_BASELINE: list[tuple[str, str]] = [
    ("GET", "/openapi.json"),
    ("GET", "/healthz"),
    ("GET", "/readyz"),
    ("GET", "/"),
    ("GET", "/app.js"),
    ("GET", "/app/api.js"),
    ("GET", "/app/destructive.js"),
    ("GET", "/app/dom.js"),
    ("GET", "/app/format.js"),
    ("GET", "/app/markdown.js"),
    ("GET", "/app/mailwizard.js"),
    ("GET", "/app/mssignin.js"),
    ("GET", "/app/charts.js"),
    ("GET", "/app/compare.js"),
    ("GET", "/app/chartdata.js"),
    ("GET", "/app/icons.js"),
    ("GET", "/app/logo.js"),
    ("GET", "/app/login.js"),
    ("GET", "/app/parameters.js"),
    ("GET", "/app/password.js"),
    ("GET", "/app/registry.js"),
    ("GET", "/app/router.js"),
    ("GET", "/app/session.js"),
    ("GET", "/app/shell.js"),
    ("GET", "/app/sidebar.js"),
    ("GET", "/app/store.js"),
    ("GET", "/app/theme.js"),
    ("GET", "/app/views/admin/account.js"),
    ("GET", "/app/views/admin/profile.js"),
    ("GET", "/app/views/admin/audit.js"),
    ("GET", "/app/views/broker/classes.js"),
    ("GET", "/app/views/broker/entities.js"),
    ("GET", "/app/views/broker/graph.js"),
    ("GET", "/app/views/broker/learning.js"),
    ("GET", "/app/views/broker/parts/learnuml.js"),
    ("GET", "/app/views/broker/overview.js"),
    ("GET", "/app/views/broker/promotion.js"),
    ("GET", "/app/views/broker/maintenance.js"),
    ("GET", "/app/views/broker/quarantine.js"),
    ("GET", "/app/views/broker/scorer.js"),
    ("GET", "/app/views/admin/settings.js"),
    ("GET", "/app/views/broker/situations.js"),
    ("GET", "/app/views/broker/timeline.js"),
    ("GET", "/app/views/admin/parts/facts.js"),
    ("GET", "/app/views/broker/parts/model.js"),
    ("GET", "/app/views/admin/parts/retention.js"),
    ("GET", "/app/views/broker/parts/verdict.js"),
    ("GET", "/app/views/broker/parts/lifecycle.js"),
    ("GET", "/app/views/broker/parts/restructure.js"),
    ("GET", "/app/views/broker/parts/declare.js"),
    ("GET", "/app/views/broker/parts/members.js"),
    ("GET", "/app/views/broker/parts/why.js"),
    ("GET", "/app/views/broker/parts/card.js"),
    ("GET", "/app/views/broker/parts/correlation.js"),
    ("GET", "/app/views/broker/parts/judge.js"),
    ("GET", "/app/views/broker/parts/bulkclear.js"),
    ("GET", "/app/views/broker/parts/mwform.js"),
    ("GET", "/app/views/broker/parts/mwdraft.js"),
    ("GET", "/app/views/broker/parts/mwrules.js"),
    ("GET", "/app/views/broker/parts/mwtime.js"),
    ("GET", "/app/views/broker/parts/mwmarker.js"),
    ("GET", "/app/views/broker/parts/mwsummary.js"),
    ("GET", "/app/views/broker/parts/mwreview.js"),
    ("GET", "/app/views/broker/parts/mwwhen.js"),
    ("GET", "/app/views/broker/parts/decide.js"),
    ("GET", "/app/views/broker/parts/finder.js"),
    ("GET", "/app/views/broker/parts/pulse.js"),
    ("GET", "/app/views/broker/parts/keeping.js"),
    ("GET", "/app/views/broker/parts/pipeline.js"),
    ("GET", "/app/views/broker/parts/severity.js"),
    ("GET", "/app/views/broker/parts/models.js"),
    ("GET", "/app/views/broker/parts/marks.js"),
    ("GET", "/app/views/broker/parts/evidence.js"),
    ("GET", "/app/notices.js"),
    ("GET", "/app/mentions.js"),
    ("GET", "/app/health.js"),
    ("GET", "/app/info.js"),
    ("GET", "/app/layout.js"),
    ("GET", "/app/netgraph.js"),
    ("GET", "/app/views/broker/parts/element.js"),
    ("GET", "/app/views/broker/parts/oidtree.js"),
    ("GET", "/app/views/broker/parts/importbox.js"),
    ("GET", "/app/views/broker/parts/mwdetail.js"),
    ("GET", "/app/views/broker/parts/mwboard.js"),
    ("GET", "/app/stack.js"),
    ("GET", "/app/views/broker/parts/sitsummary.js"),
    ("GET", "/app/views/broker/parts/topassets.js"),
    ("GET", "/app/views/broker/parts/tlfilters.js"),
    ("GET", "/app/views/broker/parts/sequence.js"),
    ("GET", "/app/views/broker/parts/nedetail.js"),
    ("GET", "/app/avatar.js"),
    ("GET", "/app/views/admin/access.js"),
    ("GET", "/app/views/admin/parts/capgrid.js"),
    ("GET", "/app/views/admin/parts/people.js"),
    ("GET", "/app/views/admin/parts/peoplelist.js"),
    ("GET", "/app/views/admin/parts/custscope.js"),
    ("GET", "/app/views/admin/parts/roles.js"),
    ("GET", "/app/views/admin/parts/tokenspanel.js"),
    ("GET", "/app/views/admin/parts/visibility.js"),
    ("GET", "/app/widgets.js"),
    # v0.26.0 (ADR #414): the model's charts, Settings' three new tabs and the Judge's two blocks.
    ("GET", "/app/modelcharts.js"),
    ("GET", "/app/views/broker/parts/decider.js"),
    ("GET", "/app/views/admin/parts/autonomy.js"),
    ("GET", "/app/views/broker/parts/searchpanel.js"),
    ("GET", "/app/views/broker/parts/sitejudge.js"),
    # v0.27.0: the league on the Judge screen; `shippedjudge.js` left with the single model.
    ("GET", "/app/views/broker/parts/league.js"),
    ("GET", "/app/views/broker/parts/leaguecharts.js"),
    ("GET", "/app/views/broker/parts/leaguecompare.js"),
    ("GET", "/app/recover.js"),
    ("GET", "/app/twofactor.js"),
    ("GET", "/app/views/admin/parts/snmp.js"),
    ("GET", "/app/views/admin/parts/snmpuser.js"),
    ("GET", "/app/views/admin/parts/email.js"),
    ("GET", "/app/views/admin/parts/system.js"),
    ("GET", "/app/views/admin/parts/setrows.js"),
    # ADR #540: the availability screens, served after Settings → System's rows.
    ("GET", "/app/views/admin/parts/availability.js"),
    ("GET", "/app/views/admin/parts/availrecords.js"),
    ("GET", "/app/views/admin/parts/availcluster.js"),
    # ADR #556: the checks' fixes, the picture of where it runs, the details beside it.
    ("GET", "/app/views/admin/parts/availfixes.js"),
    ("GET", "/app/views/admin/parts/availtopo.js"),
    ("GET", "/app/views/admin/parts/availdetail.js"),
    ("GET", "/app/views/broker/parts/brokeravail.js"),
    ("GET", "/app/views/admin/parts/apiref.js"),
    ("GET", "/app/views/admin/parts/scopeexamples.js"),
    # The NOC plane (ADRs #454-#458): the plane switch, the Secrets screen and its parts.
    ("GET", "/app/plane.js"),
    ("GET", "/app/views/noc/secrets.js"),
    ("GET", "/app/views/noc/parts/secretform.js"),
    ("GET", "/app/stepup.js"),
    ("GET", "/app/views/noc/parts/secretdetail.js"),
    ("GET", "/app/views/noc/parts/nocgrants.js"),
    ("GET", "/app/views/noc/cases.js"),
    ("GET", "/app/views/noc/nockpis.js"),
    ("GET", "/app/views/noc/parts/caseclock.js"),
    ("GET", "/app/views/noc/parts/caseform.js"),
    ("GET", "/app/views/noc/parts/caseacts.js"),
    ("GET", "/app/views/noc/parts/casefeed.js"),
    ("GET", "/app/views/noc/parts/caseemail.js"),
    ("GET", "/app/views/noc/parts/casedetail.js"),
    ("GET", "/app/views/noc/routines.js"),
    ("GET", "/app/roster.js"),
    ("GET", "/app/views/noc/agents.js"),
    ("GET", "/app/views/noc/org.js"),
    ("GET", "/app/views/noc/parts/nocui.js"),
    ("GET", "/app/views/noc/parts/agentkey.js"),
    ("GET", "/app/views/noc/parts/agentform.js"),
    ("GET", "/app/views/noc/parts/agentcustomers.js"),
    ("GET", "/app/views/noc/parts/agentdetail.js"),
    ("GET", "/app/views/noc/parts/agentdash.js"),
    ("GET", "/app/views/noc/parts/agentruns.js"),
    ("GET", "/app/views/noc/parts/agentadmin.js"),
    ("GET", "/app/views/noc/parts/casemilestones.js"),
    ("GET", "/app/views/noc/parts/caseassign.js"),
    ("GET", "/app/views/noc/nocoverview.js"),
    ("GET", "/app/brands.js"),
    ("GET", "/app/views/noc/parts/vaultui.js"),
    ("GET", "/app/views/noc/parts/aiproviders.js"),
    ("GET", "/app/views/noc/parts/credlist.js"),
    ("GET", "/app/views/noc/parts/custaccess.js"),
    ("GET", "/app/views/noc/parts/custmail.js"),
    ("GET", "/app/views/noc/parts/custroutines.js"),
    ("GET", "/app/views/noc/parts/custhead.js"),
    ("GET", "/app/views/noc/parts/agentrun.js"),
    ("GET", "/app/views/noc/parts/ollamamodels.js"),
    ("GET", "/app/views/noc/parts/ollamahelp.js"),
    ("GET", "/app/views/noc/parts/orgmove.js"),
    ("GET", "/app/views/broker/parts/firstrun.js"),
    ("GET", "/app/views/noc/parts/routineform.js"),
    ("GET", "/app/views/noc/parts/routinerun.js"),
    ("GET", "/app/views/noc/parts/routinedoc.js"),
    ("GET", "/app/views/noc/parts/nocstart.js"),
    ("GET", "/app/views/admin/parts/personsecurity.js"),
    ("GET", "/app/views/noc/customers.js"),
    ("GET", "/app/views/noc/parts/custbook.js"),
    ("GET", "/app/views/noc/parts/custcontacts.js"),
    ("GET", "/app/views/noc/parts/custdocs.js"),
    ("GET", "/app/views/noc/parts/circuits.js"),
    ("GET", "/app/views/noc/parts/circuitedit.js"),
    ("GET", "/app/brokers.js"),
    ("GET", "/app/heading.js"),
    ("GET", "/app/views/broker/brokers.js"),
    ("GET", "/app/views/broker/parts/brokerhome.js"),
    ("GET", "/app/views/broker/parts/brokeradmin.js"),
    ("GET", "/app/views/broker/parts/proxysetup.js"),
    ("GET", "/app/views/broker/parts/brokerlearn.js"),
    ("GET", "/app/views/broker/parts/brokerpick.js"),
    ("GET", "/app/views/broker/parts/brokerwizard.js"),
    ("GET", "/vendor/preact-10.29.8.module.js"),
    ("GET", "/vendor/htm-3.1.1.module.js"),
    ("GET", "/styles/core/tokens.css"),
    ("GET", "/styles/core/base.css"),
    ("GET", "/styles/core/shell.css"),
    ("GET", "/styles/core/charts.css"),
    ("GET", "/styles/core/components.css"),
    ("GET", "/styles/broker/situations.css"),
    ("GET", "/styles/broker/graph.css"),
    ("GET", "/styles/core/panels.css"),
    ("GET", "/styles/core/sign-in.css"),
    ("GET", "/styles/core/widths.css"),
    ("GET", "/styles/broker/health.css"),
    ("GET", "/styles/broker/maintenance.css"),
    ("GET", "/styles/broker/timeline.css"),
    ("GET", "/styles/broker/catalogue.css"),
    ("GET", "/styles/broker/overview.css"),
    ("GET", "/styles/broker/entities.css"),
    ("GET", "/styles/admin/people.css"),
    ("GET", "/styles/broker/learning.css"),
    ("GET", "/styles/admin/settings.css"),
    ("GET", "/styles/noc/plane.css"),
    ("GET", "/styles/noc/secrets.css"),
    ("GET", "/styles/noc/cases.css"),
    ("GET", "/styles/noc/overview.css"),
    ("GET", "/styles/noc/routines.css"),
    ("GET", "/styles/noc/agents.css"),
    ("GET", "/styles/noc/customers.css"),
    ("GET", "/styles/core/marks.css"),
    ("GET", "/styles/broker/first-run.css"),
    ("GET", "/styles/broker/learning-screens.css"),
    ("GET", "/styles/admin/audit.css"),
    ("GET", "/styles/noc/ollama.css"),
    ("GET", "/styles/broker/brokers.css"),
    ("GET", "/favicon.svg"),
    ("GET", "/login-bg.svg"),
    ("GET", "/vendor/inter-5.3.0.latin.woff2"),
    ("GET", "/.well-known/security.txt"),
    ("POST", "/api/login"),
    ("POST", "/api/logout"),
    ("GET", "/api/me"),
    ("POST", "/api/password"),
    ("POST", "/api/login/code"),
    ("POST", "/api/me/recovery-codes"),
    ("POST", "/api/me/two-factor/reset"),
    ("POST", "/api/users/{uid}/two-factor/reset"),
    ("GET", "/api/stats"),
    ("GET", "/api/graph"),
    ("GET", "/api/classes"),
    ("GET", "/api/situations"),
    ("GET", "/api/situations/{sid}"),
    ("GET", "/api/timeline"),
    ("GET", "/api/entities"),
    ("GET", "/api/entities/{ne_id}"),
    ("GET", "/api/state-clears"),
    ("POST", "/api/situations/{sid}/move"),
    ("POST", "/api/situations/{sid}/merge"),
    ("POST", "/api/situations/{sid}/split"),
    # v0.27.0 (ADR #428): an operator's answer to a pending proposal, after the gestures.
    ("POST", "/api/situations/{sid}/proposal"),
    ("GET", "/api/situations/{sid}/related"),
    ("POST", "/api/situations/{sid}/name"),
    ("POST", "/api/situations/{sid}/promote"),
    ("POST", "/api/alarms/{aid}/clear"),
    ("POST", "/api/alarms/clear"),
    ("POST", "/api/entities/{ne_id}/reset"),
    ("POST", "/api/profiles/{ne_id}/reset"),
    ("POST", "/api/situations/{sid}/feedback"),
    ("POST", "/api/labels"),
    ("DELETE", "/api/labels/{kind}/{target_id}"),
    ("POST", "/api/situations/{sid}/close"),
    ("GET", "/api/users"),
    ("POST", "/api/users"),
    ("POST", "/api/users/{uid}/role"),
    ("POST", "/api/users/{uid}/delete"),
    ("GET", "/api/tokens"),
    ("POST", "/api/tokens"),
    ("DELETE", "/api/tokens/{tid}"),
    ("GET", "/api/config"),
    ("POST", "/api/config"),
    ("GET", "/api/dataset/retention"),
    ("POST", "/api/dataset/retention"),
    ("GET", "/api/avatars/{uid}"),
    ("GET", "/api/people/{uid}"),
    ("POST", "/api/me/avatar"),
    ("DELETE", "/api/me/avatar"),
    ("POST", "/api/me/profile"),
    ("POST", "/api/users/{uid}/avatar"),
    ("DELETE", "/api/users/{uid}/avatar"),
    ("POST", "/api/users/{uid}/profile"),
    ("POST", "/api/users/{uid}/password-reset"),
    ("GET", "/api/scorer"),
    ("GET", "/api/correlation"),
    ("POST", "/api/scorer/preview"),
    ("POST", "/api/scorer"),
    ("POST", "/api/scorer/rollback"),
    ("GET", "/api/promotion"),
    ("POST", "/api/promotion"),
    ("GET", "/api/models"),
    ("POST", "/api/models/register"),
    # v0.26.0 (ADRs #405, #412, #413): the decider, autonomy, a situation's severity, the search
    # and the judge — registered by `learning/decider.py`, after `learning/models.py`.
    ("GET", "/api/decider"),
    ("POST", "/api/decider"),
    ("GET", "/api/autonomy"),
    ("GET", "/api/autonomy/decisions"),
    ("POST", "/api/autonomy"),
    ("POST", "/api/autonomy/stop"),
    ("POST", "/api/situations/{sid}/severity"),
    ("GET", "/api/search"),
    ("POST", "/api/search"),
    ("POST", "/api/search/stop"),
    ("GET", "/api/judge"),
    ("GET", "/api/rbac"),
    ("POST", "/api/rbac"),
    ("POST", "/api/rbac/subject"),
    ("GET", "/api/scope"),
    ("POST", "/api/scope/subject"),
    ("POST", "/api/scope"),
    ("GET", "/api/quarantine"),
    ("GET", "/api/quarantine/summary"),
    ("GET", "/api/audit"),
    ("GET", "/api/audit/facets"),
    ("GET", "/api/audit/export"),
    ("POST", "/api/audit/prune"),
    ("POST", "/api/maintenance-windows/preview"),
    ("POST", "/api/maintenance-windows/{wid}/confirm"),
    ("POST", "/api/maintenance-windows/{wid}/cancel"),
    ("POST", "/api/maintenance-windows/{wid}/end"),
    ("POST", "/api/maintenance-windows/{wid}/extend"),
    ("GET", "/api/maintenance-windows"),
    ("POST", "/api/maintenance-windows"),
    ("GET", "/api/maintenance-windows/{wid}"),
    ("POST", "/api/maintenance-windows/{wid}"),
    ("GET", "/api/organizations"),
    ("POST", "/api/organizations"),
    ("POST", "/api/organizations/{organization_id}/name"),
    ("POST", "/api/entities/{ne_id}/organization"),
    ("GET", "/api/timezones"),
    ("GET", "/api/resources"),
    ("GET", "/api/activity/severity"),
    ("GET", "/api/activity/lanes"),
    ("GET", "/api/activity/groups"),
    ("GET", "/api/activity/active"),
    ("GET", "/api/activity/top"),
    ("GET", "/api/elements/{ne_id}"),
    ("GET", "/api/inventory"),
    ("GET", "/api/elements/{ne_id}/components"),
    ("GET", "/api/notices"),
    ("POST", "/api/notices/snooze"),
    ("DELETE", "/api/notices/snooze/{digest}"),
    ("GET", "/api/me/mentions"),
    ("POST", "/api/me/mentions/read"),
    ("POST", "/api/alarms/{aid}/outlived/ack"),
    ("GET", "/api/catalogue"),
    ("GET", "/api/catalogue/tree"),
    ("GET", "/api/catalogue/rules"),
    ("POST", "/api/catalogue/rules"),
    ("DELETE", "/api/catalogue/rules/{rule_id}"),
    ("POST", "/api/catalogue/import"),
    ("DELETE", "/api/catalogue/imported"),
    ("GET", "/api/events"),
    ("GET", "/api/snmp"),
    ("POST", "/api/snmp"),
    ("GET", "/api/email"),
    ("POST", "/api/email"),
    ("POST", "/api/email/test"),
    ("POST", "/api/mail/oauth/start"),
    ("POST", "/api/mail/oauth/poll"),
    ("GET", "/api/login/options"),
    ("POST", "/api/password-reset"),
    ("POST", "/api/password-reset/confirm"),
    ("GET", "/api/reference"),
    # ADR #535: the schema, beside the reference — a literal no other route can shadow.
    ("GET", "/api/openapi.json"),
    # The NOC plane (ADRs #454-#458), appended: the vault, then who may hold it and the leases.
    ("GET", "/api/noc/secrets"),
    ("POST", "/api/noc/secrets"),
    ("GET", "/api/noc/secrets/{secret_id}"),
    ("POST", "/api/noc/secrets/{secret_id}"),
    ("POST", "/api/noc/secrets/{secret_id}/delete"),
    ("POST", "/api/noc/secrets/{secret_id}/reveal"),
    ("POST", "/api/noc/secrets/{secret_id}/agents"),
    ("POST", "/api/noc/secrets/{secret_id}/check"),
    ("GET", "/api/noc/grants"),
    ("POST", "/api/noc/grants"),
    ("GET", "/api/noc/access"),
    ("GET", "/api/noc/agent"),
    ("POST", "/api/noc/secrets/{secret_id}/lease"),
    ("POST", "/api/noc/leases/introspect"),
    ("POST", "/api/noc/leases/{lease_id}/revoke"),
    ("GET", "/api/noc/providers/ollama/detect"),
    ("POST", "/api/noc/secrets/{secret_id}/try"),
    ("POST", "/api/noc/secrets/{secret_id}/models"),
    ("GET", "/api/noc/cases"),
    ("GET", "/api/noc/cases/kpis"),
    ("GET", "/api/noc/cases/{sid}"),
    ("POST", "/api/noc/cases/{sid}/open"),
    ("POST", "/api/noc/cases/{sid}/take"),
    ("POST", "/api/noc/cases/{sid}/release"),
    ("POST", "/api/noc/cases/{sid}"),
    ("POST", "/api/noc/cases/{sid}/status"),
    ("POST", "/api/noc/cases/{sid}/resolve"),
    ("GET", "/api/noc/overview"),
    ("GET", "/api/noc/cases/{sid}/feed"),
    ("POST", "/api/noc/cases/{sid}/feed"),
    ("POST", "/api/noc/cases/{sid}/customer-update"),
    ("GET", "/api/noc/cases/{sid}/mentionable"),
    ("GET", "/api/noc/people"),
    ("POST", "/api/noc/cases/{sid}/email"),
    ("GET", "/api/noc/cases/{sid}/email/draft"),
    ("POST", "/api/noc/customers/{customer_id}/mail/try"),
    ("POST", "/api/noc/customers/{customer_id}/mail/account"),
    ("POST", "/api/noc/exec"),
    ("POST", "/api/noc/secrets/{secret_id}/hostkey"),
    # ADR #533: the guide and a draft's check before `…/{playbook_id}`, which would read them as
    # ids; a run asked for is registered with them.
    ("GET", "/api/noc/playbooks/guide"),
    ("POST", "/api/noc/playbooks/check"),
    ("POST", "/api/noc/playbooks/{playbook_id}/run"),
    ("GET", "/api/noc/playbooks"),
    ("POST", "/api/noc/playbooks"),
    ("GET", "/api/noc/playbooks/{playbook_id}"),
    ("GET", "/api/noc/playbooks/{playbook_id}/versions/{version}"),
    ("POST", "/api/noc/playbooks/{playbook_id}"),
    ("POST", "/api/noc/playbooks/{playbook_id}/enabled"),
    ("GET", "/api/noc/agents"),
    ("POST", "/api/noc/agents"),
    ("GET", "/api/noc/agents/me"),
    ("GET", "/api/noc/agents/{agent_id}"),
    ("POST", "/api/noc/agents/{agent_id}"),
    ("POST", "/api/noc/agents/{agent_id}/invoke"),
    ("POST", "/api/noc/agents/{agent_id}/pause"),
    ("POST", "/api/noc/agents/{agent_id}/resume"),
    ("POST", "/api/noc/agents/{agent_id}/terminate"),
    ("POST", "/api/noc/agents/{agent_id}/key"),
    ("GET", "/api/noc/runs/{run_id}"),
    ("POST", "/api/noc/runs/{run_id}/finish"),
    ("POST", "/api/noc/cases/{sid}/assign"),
    ("POST", "/api/noc/cases/{sid}/escalate"),
    ("GET", "/api/noc/customers"),
    ("GET", "/api/noc/customers/{customer_id}"),
    ("POST", "/api/noc/customers/{customer_id}"),
    ("POST", "/api/noc/customers/{customer_id}/memory"),
    ("POST", "/api/noc/customers/{customer_id}/contacts"),
    ("POST", "/api/noc/customers/{customer_id}/contacts/{contact_id}"),
    ("POST", "/api/noc/customers/{customer_id}/contacts/{contact_id}/delete"),
    ("POST", "/api/noc/customers/{customer_id}/end"),
    ("POST", "/api/noc/customers/{customer_id}/docs"),
    ("GET", "/api/noc/customers/{customer_id}/docs/{doc_id}"),
    ("GET", "/api/noc/customers/{customer_id}/docs/{doc_id}/file"),
    ("POST", "/api/noc/customers/{customer_id}/docs/{doc_id}/delete"),
    ("POST", "/api/noc/customers/{customer_id}/release"),
    ("GET", "/api/noc/circuits"),
    ("GET", "/api/noc/customers/{customer_id}/circuits"),
    ("POST", "/api/noc/customers/{customer_id}/circuits/import"),
    ("POST", "/api/noc/customers/{customer_id}/circuits"),
    ("GET", "/api/noc/customers/{customer_id}/circuits/{circuit_id}"),
    ("POST", "/api/noc/customers/{customer_id}/circuits/{circuit_id}"),
    ("POST", "/api/noc/customers/{customer_id}/circuits/{circuit_id}/notes"),
    ("POST", "/api/noc/customers/{customer_id}/circuits/{circuit_id}/delete"),
    ("GET", "/api/noc/customers/{customer_id}/mail"),
    ("POST", "/api/noc/customers/{customer_id}/mail"),
    ("POST", "/api/noc/customers/{customer_id}/mail/test"),
    ("POST", "/api/brokers/ingest"),
    ("GET", "/api/brokers"),
    ("GET", "/api/brokers/{broker_id}"),
    ("POST", "/api/brokers"),
    ("POST", "/api/brokers/{broker_id}"),
    ("POST", "/api/elements/{ne_id}/broker"),
    ("POST", "/api/brokers/{broker_id}/token"),
    ("POST", "/api/brokers/{broker_id}/delete"),
    # ADR #525: a broker's own SNMP policy — read, save, follow the Default broker's again.
    ("GET", "/api/brokers/{broker_id}/snmp"),
    ("POST", "/api/brokers/{broker_id}/snmp"),
    ("POST", "/api/brokers/{broker_id}/snmp/follow"),
    ("GET", "/proxy/netcorenoc-proxy.pyz"),
    ("GET", "/proxy/SHA256SUMS"),
    ("GET", "/proxy/README.md"),
    ("GET", "/proxy/install.sh"),
    ("GET", "/proxy/install.ps1"),
    ("GET", "/proxy/netcorenoc-proxy.service"),
    ("GET", "/proxy/proxy.conf"),
    ("GET", "/proxy/Dockerfile"),
    # ADR #540: availability — its checks, thresholds and records, a broker's silence alert, and
    # the metrics an outside Prometheus scrapes. Appended, before the MCP door, which stays last.
    ("GET", "/api/availability"),
    ("POST", "/api/availability/act"),
    ("POST", "/api/availability/thresholds"),
    ("POST", "/api/availability/records"),
    ("POST", "/api/availability/handover"),
    ("POST", "/api/availability/resources"),
    ("GET", "/api/brokers/{broker_id}/availability"),
    ("POST", "/api/brokers/{broker_id}/availability"),
    ("GET", "/api/metrics"),
    ("POST", "/api/mcp"),
]


def route_order(app: object) -> list[tuple[str, str]]:
    """The ordered (method, path) list on a built app, HEAD/OPTIONS excluded."""
    out: list[tuple[str, str]] = []
    for route in app.routes:  # type: ignore[attr-defined]
        path = getattr(route, "path", None)
        if path is None:
            continue
        methods = sorted(
            m for m in (getattr(route, "methods", set()) or set()) if m not in ("HEAD", "OPTIONS")
        )
        out.extend((method, path) for method in methods)
    return out


async def test_route_table_order_is_unchanged(store: Store) -> None:
    """The route table is identical, in order, to the v0.7.1 baseline.

    A reordering is not cosmetic: FastAPI resolves the first matching route, so moving
    `/api/situations/{sid}` above `/api/situations` would silently change which handler answers.
    This is the test that makes "we only moved code between files" mean something.
    """
    _engine, _queue, app = await authutil.make_env(store)
    assert route_order(app) == ROUTE_ORDER_BASELINE


#: The `/api` subsequence of the v0.7.1 baseline, unchanged through every release since.
#:
#: v0.13.0 appended 36 static module paths to the table and v0.14.0 inserted two more
#: (`app/views/model.js`, `app/views/verdict.js`), which moved the FULL list above without moving
#: anything that can shadow a handler — a static asset is an exact literal with no template and
#: cannot capture another route's requests. So the table is re-pinned **and** the property it
#: actually protects is asserted separately, rather than the whole comparison being loosened.
#:
#: This list is **derived** from the one above rather than transcribed, so a v0.14.0 edit that had
#: touched an `/api` route would have moved both and the second assertion would have caught it.
API_ORDER_BASELINE: list[tuple[str, str]] = [
    entry for entry in ROUTE_ORDER_BASELINE if entry[1].startswith("/api")
]


async def test_the_api_route_order_is_unchanged_by_the_ui_rewrite(store: Store) -> None:
    """The half of the ordering guard that decides which handler answers.

    `/api/situations` must stay above `/api/situations/{sid}` and `/api/scorer/preview` above the
    bare `POST /api/scorer`; a template that moves above its literal silently changes behaviour.
    v0.13.0 touched no `/api` route and neither did v0.14.0 or v0.15.3 — three scorer kinds, a
    repaired promotion gate, two new screens and a redrawn console moved the served API surface by
    exactly nothing.

    **v0.16.0 moves it, by five**, and the ordering property is what makes that safe to state:
    every new path is `/api/situations/{sid}/<literal>` or `/api/alarms/{aid}/clear`, and each sits
    *below* the bare `GET /api/situations/{sid}` it extends — so none can shadow a handler, which is
    the property this test actually protects. The count is asserted exactly, not as a minimum: five
    is the number DECISIONS #255 and #260 argue for, and a sixth would be a route nobody decided on.

    **v0.16.3 moves it by one**, and the same property makes it safe:
    `DELETE /api/labels/{kind}/{target_id}` is a distinct verb on a prefix no other route uses, so
    it can neither shadow a handler nor be shadowed by one. It exists because a declaration that
    cannot be undone is a declaration nobody makes (DECISIONS #284).
    """
    _engine, _queue, app = await authutil.make_env(store)
    live = [entry for entry in route_order(app) if entry[1].startswith("/api")]
    assert live == API_ORDER_BASELINE
    # v0.19.0: 53 -> 55, `GET /api/models` and `POST /api/models/register`.
    #
    # **v0.21.0: 55 -> 68.** Thirteen: nine for the maintenance-window resource and its explicit
    # operations, two for organizations, one for time zones, and
    # `POST /api/entities/{ne_id}/organization` — without which an organization is a row nothing
    # can be put into. **One of them can shadow another and
    # is ordered against it deliberately**: `POST /api/maintenance-windows/preview` is a concrete
    # segment where `POST /api/maintenance-windows/{wid}` has a template, so FastAPI would match
    # the template first if it were declared first and read `preview` as a window id.
    # `routes.maintenance_ops` therefore registers **before** `routes.maintenance`, and the
    # baseline above is what pins that ordering — `test_route_table_order_is_unchanged` is the
    # test that would catch a reordering, and this count is what makes an addition visible.
    # **v0.22.0: 68 -> 84.** Sixteen, none able to shadow another: each is a new prefix
    # (`/api/resources`, `/api/activity/*`, `/api/elements/{ne_id}`, `/api/notices*`,
    # `/api/catalogue*`) or `POST /api/alarms/{aid}/outlived/ack`, three segments below `{aid}`
    # where the existing `…/clear` routes have one and two.
    # **v0.23.0: 84 -> 88.** Four, none able to shadow another: `/api/activity/active` and
    # `/api/activity/top` are concrete siblings of the existing concrete `/api/activity/*` reads,
    # `/api/inventory` is a new prefix, and `/api/elements/{ne_id}/components` is a segment below
    # `{ne_id}` where the existing route has none (ADR #393, #395).
    # **v0.25.0: 88 -> 96.** Eight, none able to shadow another: `/api/avatars/{uid}` is a new
    # prefix, `/api/me/avatar` and `/api/me/profile` are segments below the concrete `/api/me`,
    # `/api/users/{uid}/avatar` and `…/profile` are concrete siblings of `…/role`, and
    # `/api/rbac/subject` is a concrete sibling of the `/api/rbac/*` writes (ADR #401-#403).
    # **v0.26.0: 96 -> 107.** Eleven, none able to shadow another: `/api/decider`, `/api/autonomy`,
    # `/api/search` and `/api/judge` are new prefixes whose sub-paths (`…/decisions`, `…/stop`) are
    # concrete; `POST /api/situations/{sid}/severity` is a concrete segment below `{sid}`, beside
    # the existing concrete siblings (ADRs #405, #412, #413).
    # **v0.27.0: 107 -> 108.** One, `POST /api/situations/{sid}/proposal`: a concrete segment below
    # `{sid}`, beside `…/merge` and `…/split`, which it cannot shadow (ADR #428).
    # **v0.30.0: 108 -> 117.** Nine, none able to shadow another: `/api/snmp`, `/api/email` (and its
    # concrete `…/test`), `/api/reference` and `/api/password-reset` (and `…/confirm`) are new
    # prefixes, and `GET /api/login/options` is a new verb and segment below `POST /api/login`
    # (ADRs #444-#446).
    # **v0.31.0: 117 -> 118.** `POST /api/users/{uid}/password-reset`, a concrete segment below
    # `{uid}` beside `…/role` and `…/profile`, which it cannot shadow (ADR #453).
    # **Unreleased: 118 -> 132.** The NOC plane's fourteen, none able to shadow another: every one
    # is under the new `/api/noc/` prefix, and below `/api/noc/secrets/{secret_id}` each sub-path is
    # a concrete segment (`…/delete`, `…/reveal`, `…/agents`, `…/check`, `…/lease`); the two lease
    # paths differ in length (`/introspect` against `/{lease_id}/revoke`) (ADRs #454-#458).
    # **Unreleased: 132 -> 143.** NOC cases' eleven (ADRs #459-#461): `/api/noc/cases/kpis` is
    # registered before `/api/noc/cases/{sid}`, which would otherwise read it as a case id; every
    # act on a case is a concrete segment below `{sid}`; `/api/noc/people` is a new segment.
    # **Unreleased: 143 -> 150.** The executor and playbooks (ADRs #462, #463): `/api/noc/exec` and
    # `/api/noc/playbooks` are new segments, `…/{playbook_id}/enabled` is concrete below its id,
    # and `…/secrets/{secret_id}/hostkey` is a concrete segment beside `…/check` and `…/lease`.
    # **Unreleased: 150 -> 165.** The agents, their runs, case routing and MCP (ADRs #465-#467):
    # `/api/noc/agents/me` is registered before `/api/noc/agents/{agent_id}`, which would otherwise
    # read it as an id; every act on an agent and a run is a concrete segment below its id;
    # `…/cases/{sid}/assign` and `…/escalate` are concrete below a case; `/api/mcp` is new.
    # **Unreleased: 165 -> 187.** The overview, the caller's NOC grants and an AI key's models
    # (ADRs #470, #471: `/api/noc/overview` and `/api/noc/access` are new segments,
    # `…/secrets/{secret_id}/models` concrete beside `…/check`), and the customers' nineteen (ADR
    # #473), one able to shadow another and ordered against it: `POST …/circuits/import` is a
    # concrete segment where `POST …/circuits/{circuit_id}` has a template, so it is registered
    # first; every other is a concrete segment below its id, and `/api/noc/circuits` is new.
    # **ADR #477: 187 -> 188.** `POST …/customers/{customer_id}/end`, a concrete segment below
    # the customer's id, shadowing nothing.
    # **ADR #478: 188 -> 189.** `POST …/cases/{sid}/customer-update`, a concrete segment below the
    # case's id, shadowing nothing.
    # ADR #480: +1 (Start working this); ADR #481: +3 (a customer's email) — 193.
    # ADR #482: +4 (the sign-in's second step, recovery codes, and two resets of an authenticator,
    # each a concrete path shadowing nothing) — 197. ADR #486: +1 (`/api/audit/facets`, a
    # concrete segment below `/api/audit`); ADR #487: +2 (Ollama's detect, a model's try) — 200.
    # ADR #489: +1 (`/api/situations/{sid}/related`, a concrete segment below a situation's id,
    # shadowing nothing) — 201. ADR #492: +1 (`POST …/playbooks/{playbook_id}/run`, a concrete
    # segment below a routine's id, shadowing nothing) — 202. ADR #494: +8 (the brokers: the list,
    # one broker, its token, the proxy's door, an element's move), one able to shadow another and
    # ordered against it: `POST /api/brokers/ingest` is registered before `POST …/{broker_id}`,
    # which would otherwise take `ingest` as an id and refuse it (the baseline pins that) — 210.
    # ADR #499: +1 (`POST /api/scope/subject`, one person's customers, a concrete segment) — 211.
    # ADR #500: +2 (`POST /api/noc/cases/{sid}/email`, `GET …/email/draft`: concrete segments
    # below a case's id) — 213.
    # ADR #501: an earlier version of a routine — 214.
    # ADR #507: a customer renamed in place — 215.
    # ADR #510: a mailbox signed in with Microsoft — 217.
    # ADR #510: a customer's mailbox, tried and kept — 219.
    # ADRs #515, #516: one of a customer's items released to its agents, and the refused traps'
    # summary — 221.
    # ADR #525: a broker's own SNMP policy (read, save, follow the Default broker's), concrete
    # segments below a broker's id that no other route uses — 227.
    # ADR #533: +2 (`GET …/playbooks/guide`, `POST …/playbooks/check`, literal segments registered
    # before `…/{playbook_id}`, which the baseline pins) and a person's read-only profile
    # (`GET /api/people/{uid}`, a new segment) — 230.
    # ADR #535: the schema at `GET /api/openapi.json`, a literal no template can capture — 231.
    # ADR #540: availability (`/api/availability`, its two writes, `/api/metrics`: new prefixes)
    # and a broker's (`…/{broker_id}/availability`, a literal below a broker's id) — 237.
    # ADR #542: the hand-over and the pods' size, two literals under `/api/availability/` — 239.
    # ADR #556: a check's button, `POST /api/availability/act`, a literal under it — 240.
    assert len(live) == 240, (
        f"the /api surface is {len(live)} pairs; v0.16.0 adds exactly five, v0.16.2 exactly one, "
        f"v0.16.3 exactly one, v0.16.5 exactly one — `POST /api/alarms/clear` — v0.18.0 exactly "
        f"one, `GET /api/correlation`, and v0.21.0 exactly thirteen for maintenance windows, "
        f"organizations and time zones, v0.22.0 exactly sixteen (ADR #380-#389), v0.23.0 exactly "
        f"four (ADR #393, #395), ADR #542 exactly two. Only one pair "
        f"in the whole table can shadow another — "
        f"`…/preview` against `…/{{wid}}` — and its registration order is pinned by the baseline "
        f"above (DECISIONS #301)."
    )


async def test_route_order_baseline_has_no_duplicates(store: Store) -> None:
    """A duplicated (method, path) would make the comparison above pass while shadowing a
    handler — the second registration is dead code the router never reaches."""
    _engine, _queue, app = await authutil.make_env(store)
    live = route_order(app)
    duplicates = sorted({entry for entry in live if live.count(entry) > 1})
    assert not duplicates, f"duplicate (method, path) registrations: {duplicates}"


@pytest.mark.parametrize("entry", ROUTE_ORDER_BASELINE, ids=lambda e: f"{e[0]} {e[1]}")
def test_every_baseline_route_is_uniquely_named(entry: tuple[str, str]) -> None:
    """The baseline itself is well-formed: every entry distinct, no accidental repetition."""
    assert ROUTE_ORDER_BASELINE.count(entry) == 1


# --- v0.8.0: what the engine's exemption actually means -----------------------------------

# SQL fragments and dataset table names that must never appear in `engine.py`. The point is not the
# strings: it is that "engine.py may be large" has always meant "the ingest *reasoning* lives in one
# place", and a release that let dataset persistence accumulate there would satisfy the line count
# while destroying the property the line count is a proxy for.
# Deliberately SQL-shaped rather than bare table names: `engine.py` legitimately *calls*
# `_capture_run`, and a needle matching that would be testing the method's spelling instead of the
# property. What must never appear is a statement — a table reached, not a helper named.
_CAPTURE_LEAKS: tuple[str, ...] = (
    "INSERT INTO",
    "DELETE FROM",
    "UPDATE dataset",
    "FROM dataset_",
    "INTO dataset_",
    "FROM capture_run",
    "INTO capture_run",
    "feedback_member",
)


def test_the_engine_holds_no_capture_logic() -> None:
    """**The control that pays for v0.8.0's ceiling raise (DECISIONS #108).**

    `engine.py`'s ceiling went from 542 to 565 because capture needs call sites and a call site is,
    by definition, at the call. That is only acceptable if the *reason* for the exemption is
    preserved — so this asserts the thing the number is a proxy for: **no dataset SQL, no table
    name, no capture decision in `engine.py`.** It may call into `netcorenoc.capture` and nothing
    more.

    Without this, the raise would be exactly the pattern the `COHESION_EXEMPT` comment warns about:
    a bound relaxed the first time it was inconvenient. With it, the release ends with a *stronger*
    structural guarantee than it started with — the previous rule bounded size alone.
    """
    source = (PKG / "engine" / "operate" / "engine.py").read_text(encoding="utf-8")
    leaks = [needle for needle in _CAPTURE_LEAKS if needle in source]
    assert not leaks, (
        f"engine.py contains capture/persistence logic: {leaks}\n\n"
        "The COHESION_EXEMPT entry covers the ingest reasoning, not any code that lands nearby. "
        "Dataset persistence belongs in netcorenoc/capture.py (decisions) and "
        "netcorenoc/store/dataset.py (SQL); engine.py gets a call site."
    )


def test_the_engine_holds_no_monitoring_logic() -> None:
    """**The control that pays for v0.18.0's ceiling raise** (Part II).

    Same bargain as `test_the_engine_holds_no_capture_logic` one release-family over: the
    correlation monitor needs a call site, a call site is at the call, and that is only
    acceptable while the *reason* for the exemption holds. So this asserts what the number is a
    proxy for: **no counter, no histogram, no rate arithmetic in `engine.py`.** It may construct
    the monitor and call `observe`, and nothing more.

    Without it, "observability" becomes the excuse that relaxes the one structural bound this
    project keeps on its ingest path.
    """
    source = (PKG / "engine" / "operate" / "engine.py").read_text(encoding="utf-8")
    leaks = [
        needle
        for needle in ("histogram", "accept_rate", "near_threshold", "carried_by", "snapshot(")
        if needle in source
    ]
    assert not leaks, (
        f"engine.py contains correlation-monitoring logic: {leaks}\n\n"
        "The COHESION_EXEMPT entry covers the ingest reasoning, not code that lands nearby. "
        "Every counter belongs in engine/correlate/monitor.py; engine.py gets a call site."
    )
    assert "self.monitor.observe(" in source, (
        "engine.py no longer calls the monitor, so the ceiling raise bought nothing"
    )


def test_the_engine_holds_no_proposal_or_league_logic() -> None:
    """**The control that pays for v0.27.0's ceiling raise** (ADRs #423, #428).

    The engine may *execute* the proposal guard's route and *call* the shadow; it may not decide
    which situation is confirmed, what a proposal folds, what was rejected, which model decides, or
    how challengers are sampled. The needles are that vocabulary.
    """
    source = (PKG / "engine" / "operate" / "engine.py").read_text(encoding="utf-8")
    leaks = [
        needle
        for needle in (
            "lifecycle_states",
            "pending_for",
            "orphan_proposals",
            "withdraw_proposal",
            '"pending"',
            '"open"',
            "league_judge",
            "measure_latency",
            "choose(",
            "SAMPLE_PAIRS",
            "STORM_STRIDE",
        )
        if needle in source
    ]
    assert not leaks, f"proposal or league logic moved onto the ingest path: {leaks}"
    assert source.count("proposals.route(") == 1 and source.count("proposals.lapse(") == 1
    assert source.count("league_shadow.observe(") == 1


def test_the_engine_holds_no_maintenance_window_logic() -> None:
    """**The control that pays for v0.21.0's ceiling raise** (Part V).

    The third time this bargain is struck, on the same terms as capture in v0.8.0 and the monitor
    in v0.18.0: the window check needs a call site, a call site is at the call, and that is only
    acceptable while the *reason* for the exemption holds. So this asserts what the number is a
    proxy for: **no rule evaluation, no OID matching, no ledger arithmetic and no window state
    machine in `engine.py`.** It may hold the index and the ledger, ask them, and nothing more.

    The list of needles is the vocabulary of the thing being kept out, not of the thing being kept
    in — `under_subtree`, `admits`, `covers`, `compile_windows`, and the status literals. A release
    that moved any of them here would be moving a decision onto the ingest path, which is exactly
    what the exemption does not cover.
    """
    source = (PKG / "engine" / "operate" / "engine.py").read_text(encoding="utf-8")
    leaks = [
        needle
        for needle in (
            "under_subtree",
            "startswith(",
            ".admits(",
            ".covers(",
            "compile_windows",
            "pending_confirmation",
            "TargetRules",
            "observe_raise",
            "observe_clear",
        )
        if needle in source
    ]
    assert not leaks, (
        f"engine.py contains maintenance-window logic: {leaks}\n\n"
        "The COHESION_EXEMPT entry covers the ingest reasoning, not code that lands nearby. "
        "What a rule admits belongs in engine/mw/rules.py, the per-trap check in "
        "engine/mw/index.py, what a suppressed trap leaves behind in engine/mw/ledger.py, and "
        "the sweep in engine/operate/maintenance.py; engine.py gets a call site."
    )
    assert "self.windows.decide(" in source, (
        "engine.py no longer calls the window check, so the ceiling raise bought nothing"
    )
    assert "self.ledger.observe_suppressed(" in source, (
        "engine.py no longer records what a window suppressed, so a fault that outlives a window "
        "cannot surface (prime directive 3)"
    )


def test_the_capture_module_is_the_one_that_grew() -> None:
    """The other half: the extraction actually happened, rather than the code being deleted.

    A guard that only forbids SQL in `engine.py` is satisfied by capture not existing. This asserts
    the code is somewhere — and somewhere under the ordinary 400-line module guard, which
    `test_no_module_is_too_large` already enforces for both files.
    """
    modules = _modules()
    capture = "engine/dataset/capture.py"
    assert capture in modules, f"{capture} is missing"
    assert "store/dataset.py" in modules, "netcorenoc/store/dataset.py is missing"
    assert modules[capture] > 100, "capture.py is too small to hold the capture logic"
    assert capture not in COHESION_EXEMPT, "capture.py must live under the ordinary guard"


# --- the JavaScript module-size guard (v0.13.0) -------------------------------------------------
#
# `MODULE-ARCHITECTURE.md` §2 — *a module owns one noun or one decision* — was written about Python
# and enforced only there. v0.12.0's Phase 0 measured what that omission cost: `ui/app.js` was
# 52 738 bytes with 55 top-level functions, and no guard in this repository had an opinion about it.
#
# The rule is the same rule and the number is the same number. Applying it to JavaScript is what
# stops v0.13.0 from replacing one 52 KB file with one 52 KB file in a new syntax — which would
# pass every other test here (Part XI: *replace the shape, not just the file*).
#
# **The vendored assets are exempt and the exemption is not a judgement call**: they are
# third-party bytes pinned by SHA-256, so holding them to this project's conventions would mean
# either editing them (breaking the pin, which is the point of the pin) or arguing about it once
# per asset. `test_the_javascript_exemption_is_only_vendor` asserts the exemption is exactly that
# set and nothing else — F51's lesson, which was a guard whose scope silently widened.

JS_ROOT = PKG / "ui"


def javascript_modules() -> dict[str, int]:
    """`{relative path: line count}` for every JavaScript module this project wrote."""
    return {
        str(path.relative_to(JS_ROOT)): len(path.read_text(encoding="utf-8").splitlines())
        for path in sorted(JS_ROOT.rglob("*.js"))
        if "vendor" not in path.parts
    }


def test_no_javascript_module_is_over_the_size_guard() -> None:
    """The Python guard's number, applied to the UI (Part VII.7).

    If this fails, split the module along a noun — do not raise the limit. There is deliberately no
    debt allowlist on this side: the Python one exists because it inherited debt, and this guard is
    installed against a tree that has none.
    """
    modules = javascript_modules()
    assert len(modules) >= 20, f"only {len(modules)} modules found; this guard is not guarding"
    oversize = {name: lines for name, lines in modules.items() if lines > MAX_MODULE_LINES}
    assert not oversize, (
        f"JavaScript modules over {MAX_MODULE_LINES} lines: {oversize}. "
        f"Split along a noun; do not raise the limit."
    )


def test_the_javascript_exemption_is_only_vendor() -> None:
    """Guard the guard: the skip is scoped to `ui/vendor/` and to nothing else.

    F51 was a guard scoped by a literal string — `_SKIP_DIRS` excluded `.venv` by name, so a
    virtualenv called anything else stopped being skipped. This is the mirror image: a skip that
    quietly widened would stop the guard *finding* things. So the exempt set is asserted to be
    exactly the vendored files, by counting both sides.
    """
    everything = set(JS_ROOT.rglob("*.js"))
    checked = {JS_ROOT / name for name in javascript_modules()}
    exempt = everything - checked
    assert exempt, "nothing is exempt, so this test is asserting nothing"
    assert all(path.parent.name == "vendor" for path in exempt), (
        f"the exemption reaches outside ui/vendor/: {sorted(str(p) for p in exempt)}"
    )
    # Two since v0.22.0: d3 left when its two drawings became hand-written SVG (ADR #383).
    assert len(exempt) == 2, f"expected exactly the two vendored assets, found {len(exempt)}"


def test_the_ui_entry_point_only_boots() -> None:
    """`app.js` is an entry point, and an entry point that grows is a `main()` becoming a program.

    Named separately from the size guard because the limit that matters here is far below 400: this
    file resolves a session, mounts one of two components, and opens the update stream.
    """
    lines = javascript_modules()["app.js"]
    assert lines < 160, f"the entry point is {lines} lines; it should boot and nothing else"


def test_every_javascript_module_opens_with_a_block_comment() -> None:
    """`MODULE-ARCHITECTURE.md` §2's other half: a module states the decision it owns.

    The Python side gets this from the docstring guard. The UI had no equivalent, and the file this
    release deleted opened with eleven lines of comment covering 52 KB of code.
    """
    for path in sorted(JS_ROOT.rglob("*.js")):
        if "vendor" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        assert source.lstrip().startswith("/*"), (
            f"{path.name} does not open with a block comment saying what it owns"
        )
        header = source.split("*/", 1)[0]
        assert len(header.split()) >= 20, (
            f"{path.name}'s header is {len(header.split())} words; it does not explain anything"
        )


# --- prime directive 1: the ingest path's BEHAVIOUR, not its bytes -----------------------------
#
# ## What was here until v0.18.0, and why it is gone
#
# Two tables of SHA-256 hashes — `TRAP_PATH_HASHES` and `TRAP_PATH_BODY_HASHES` — pinning five
# modules byte-for-byte against v0.13.0, plus their two tests and the import-stripping helper
# they shared: 173 lines.
#
# **They were protecting the ingest path from being edited casually by a release that had no
# business in it.** That was the right instrument while each release had a narrow theme it could
# be held to. The v0.18.0 brief withdraws it by name — *"that directive is withdrawn... The trap
# path is still not allowed to gain per-packet latency, locks or I/O — that is a behaviour
# constraint and it stays. Its bytes are no longer frozen."*
#
# A byte pin also could not tell the difference between the change that matters and the change
# that does not. Fixing a comment, sorting an import and adding a blocking `open()` to
# `datagram_received` were one event to it, and the remedy for all three was the same: recompute
# the hash. A pin that is recomputed is a pin that absorbs whatever came with the change — which
# the comment on `SRC_TREE_DIGEST` says of itself, in this same file.
#
# So the bytes are unpinned and **the behaviour is asserted instead**, below. This is not a new
# self-imposed rule (anti-overengineering §5): it is the one constraint the brief keeps, written
# as a test for the first time. Until now *"ingestion is sacred"* was a sentence in
# `MODULE-ARCHITECTURE.md` and a hash of a file, and no test anywhere read the ingest path and
# checked that it does not block.


def _body(source: str) -> str:
    """Source with every `import` / `from … import` statement removed, by `ast` span.

    **Kept when the trap-path byte pins went** (v0.18.0): those hashed a stripped body, but the
    module-size guard above needs the same strip for a different and still-live reason — a
    package reorganisation lengthens import lines and must not consume a module's line budget.
    An import statement cannot hold logic, so there is nowhere for size to hide.
    """
    import ast as _ast

    tree = _ast.parse(source)
    drop: set[int] = set()
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Import | _ast.ImportFrom):
            drop.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    # …and the blank lines the import block is separated by. Sorting an import into a different
    # position moves a blank line with it — `varbind_profile.py` lost one when `known_oids` sorted
    # past a comment — and a blank line BETWEEN imports is the import block's layout, not the
    # module's substance. Only blanks touching a removed line go; one elsewhere in the file stays,
    # which is what the control below asserts.
    lines = source.splitlines()
    changed = True
    while changed:
        changed = False
        for number, line in enumerate(lines, start=1):
            if line.strip() or number in drop:
                continue
            if (number - 1) in drop or (number + 1) in drop:
                drop.add(number)
                changed = True
    return "\n".join(line for number, line in enumerate(lines, start=1) if number not in drop)


def test_the_body_strip_is_load_bearing() -> None:
    """The control. A strip that removed everything, or nothing, makes the guard meaningless."""
    sample = (
        "import os\n"
        "from x import (\n    y,\n    z,\n)\n"  # a parenthesised import, which spans four lines
        "\n"
        "VALUE = 1\n"
        'PROSE = """this sentence contains the word import and is not one"""\n'
    )
    stripped = _body(sample).splitlines()
    assert not [line for line in stripped if line.startswith(("import ", "from "))], (
        f"the strip left an import statement behind: {stripped}"
    )
    assert "    y," not in stripped, "the strip stopped at the first line of a wrapped import"
    assert "VALUE = 1" in stripped, "the strip removed code, not just imports"
    # …and the half a line-based filter gets wrong: prose that merely says the word.
    assert any("word import and is not one" in line for line in stripped), (
        "the strip removed a string literal that mentions imports — which is what makes an `ast` "
        "span the right instrument and a pattern the wrong one"
    )
    assert _body("VALUE = 1\n") == "VALUE = 1", "a file with no imports must survive intact"
    # A blank line that is nowhere near an import is substance and must survive.
    assert _body("A = 1\n\nB = 2\n") == "A = 1\n\nB = 2", "a blank line away from imports was eaten"


#: The one function every trap passes through, before any queue, batch or lock exists.
#:
#: Named as a (module, function) pair rather than as a list of files, because the constraint is
#: about a **call path**, not about a directory: `engine._process` runs under the batch lock by
#: construction and is allowed to await, while `datagram_received` is called by the event loop
#: for every datagram and must return without yielding.
HOT_PATH = ("netcorenoc/ingest/receiver.py", "datagram_received")

#: What must not appear on it, and what each one would cost. Derived checks, not a denylist of
#: names: the AST node types below are *categories* of blocking, so a new blocking call of an
#: existing kind is caught without this table being edited (Appendix B).
#:
#: `open` and the `socket`/`sqlite3` module attributes are the exception — they are names, because
#: "this call does I/O" is not derivable from an AST without resolving the callee. They are a
#: floor under the structural checks, not the whole guard.
BLOCKING_CALL_NAMES = frozenset({"open", "sleep", "read", "write", "flush", "fsync", "connect"})


def _hot_path_function() -> tuple[Any, str]:
    """The AST of the per-packet entry point, found by name in its own module."""
    import ast as _ast

    path = PKG.parent.parent / "src" / HOT_PATH[0]
    assert path.is_file(), f"{HOT_PATH[0]} does not exist; the hot-path guard has no subject"
    source = path.read_text(encoding="utf-8")
    for node in _ast.walk(_ast.parse(source)):
        if isinstance(node, _ast.FunctionDef | _ast.AsyncFunctionDef) and node.name == HOT_PATH[1]:
            return node, source
    raise AssertionError(f"{HOT_PATH[0]} defines no {HOT_PATH[1]}; the guard has no subject")


def test_the_per_packet_path_takes_no_lock_and_does_no_io() -> None:
    """**Prime directive 1 as a behaviour**, read off the ingest path rather than hashed.

    `datagram_received` is called by the event loop once per datagram. Three things on it would
    each turn a 100 000-trap burst into a stall, and none of them is visible in a diff that also
    reformats a docstring:

    * **`await`** — the receiver is a `DatagramProtocol` callback and cannot be suspended; an
      `await` here is either a syntax error or a coroutine nobody schedules.
    * **a lock** — `async with self.store.lock` on the packet path serialises ingestion behind
      the batch that is committing, which is the one thing the queue exists to prevent.
    * **I/O** — a file read, a socket call or a `sqlite3` statement, each of which is unbounded
      and happens while datagrams queue in the kernel.

    Derived from the function's own AST, so it holds for however the function is written.
    """
    import ast as _ast

    node, _source = _hot_path_function()
    offences: list[str] = []
    for child in _ast.walk(node):
        if isinstance(child, _ast.Await):
            offences.append(f"line {child.lineno}: await on the per-packet path")
        if isinstance(child, _ast.AsyncWith):
            offences.append(f"line {child.lineno}: `async with` — a lock or a managed resource")
        if isinstance(child, _ast.With):
            for item in child.items:
                target = _ast.unparse(item.context_expr)
                if "lock" in target.lower():
                    offences.append(f"line {child.lineno}: acquires {target}")
        if isinstance(child, _ast.Call):
            called = _ast.unparse(child.func)
            tail = called.rsplit(".", 1)[-1]
            if tail in BLOCKING_CALL_NAMES:
                offences.append(f"line {child.lineno}: {called}() blocks")
            if called.startswith(("sqlite3.", "socket.socket", "subprocess.")):
                offences.append(f"line {child.lineno}: {called}() is I/O")
    assert not offences, (
        "the per-packet path gained work it may not do:\n  "
        + "\n  ".join(offences)
        + "\n\nEvery trap passes through this function before any queue or batch exists. "
        "A lock, an await or an I/O call here is paid once per datagram."
    )


def test_the_hot_path_guard_can_actually_fail() -> None:
    """The control, and this file's own standard for one.

    A guard over a function that happens to be clean proves nothing about the guard. Each of the
    three offences is constructed here and must be reported — otherwise the test above is a green
    light wired to nothing, which is the failure mode Appendix B names most often.
    """
    import ast as _ast

    def offences_in(body: str) -> list[str]:
        node = _ast.parse(body).body[0]
        assert isinstance(node, _ast.FunctionDef | _ast.AsyncFunctionDef)
        found = []
        for child in _ast.walk(node):
            if isinstance(child, _ast.Await | _ast.AsyncWith):
                found.append("suspends")
            if isinstance(child, _ast.With):
                for item in child.items:
                    if "lock" in _ast.unparse(item.context_expr).lower():
                        found.append("locks")
            if (
                isinstance(child, _ast.Call)
                and _ast.unparse(child.func).rsplit(".", 1)[-1] in BLOCKING_CALL_NAMES
            ):
                found.append("blocks")
        return found

    assert "suspends" in offences_in("async def f(self):\n    await self.q.put(1)\n")
    assert "locks" in offences_in("def f(self):\n    with self.store.lock:\n        pass\n")
    assert "blocks" in offences_in("def f(self):\n    open('/tmp/x').read()\n")
    assert offences_in("def f(self):\n    self.stats.received += 1\n") == [], (
        "the guard reports an offence for a function that only increments a counter"
    )


def test_the_queue_put_on_the_hot_path_is_non_blocking() -> None:
    """The specific call the whole design turns on, named rather than inferred.

    `put_nowait` raises `QueueFull` and the receiver counts a drop; `await put()` would apply
    backpressure **to the kernel's receive buffer**, which is where §5.6's queue-full accounting
    comes from. The structural guard above forbids the `await`; this asserts the counter that
    makes the refusal visible, so "no await" cannot be satisfied by dropping silently.
    """
    import ast as _ast

    node, _source = _hot_path_function()
    body = _ast.unparse(node)
    assert "put_nowait" in body, "the hot path no longer enqueues without blocking"
    assert "QueueFull" in body, (
        "the hot path enqueues without blocking and does not handle QueueFull, so a full queue "
        "raises into the event loop instead of being counted as a drop"
    )


# --- "did any code move at all", as one reviewable line ----------------------------------------
#
# Installed in v0.15.0, whose central claim was that a release rewriting the documentation changes
# no code. v0.15.1 changes `src/` in every one of its move commits, so the pin is **recomputed in
# each of them** rather than once at the end — otherwise the strongest whole-tree guard this
# project has would be checking a tree that no longer exists for eleven commits, which is the
# `TRAP_PATH_HASHES` failure mode at the scale of the whole package (DECISIONS #214).

#: SHA-256 over `src/`, excluding `src/netcorenoc/__init__.py`, which carries the version string
#: and is the one file a release is always allowed to touch. Computed as
#:
#:     for each path in sorted order:  update(path); update(b"\0"); update(sha256(contents))
#:
#: — the path is hashed alongside the contents, so a **move** moves the digest even when every byte
#: of every file is unchanged, which is exactly what makes it the right guard for v0.15.1. A digest
#: over contents alone would let `learn.py` and `severity.py` swap names unnoticed.
#:
#: **When a release legitimately changes `src/`, it recomputes this in the same commit.** That is
#: the point rather than an inconvenience: it turns "did any code move" into one reviewable line of
#: a diff, the discipline `TRAP_PATH_HASHES` and `UI_HASHES` already use. The name carried
#: `_AT_V0_14_0` until v0.15.1, which is a claim this release stopped making.
#:
#: v0.16.0: 177 -> 190 files. Thirteen added, none removed, none moved — one migration, two store
#: modules, two API route modules, four engine modules, one crosscutting module and two console
#: parts. The digest and the count move together in the commits that add them, which is what keeps
#: the line reviewable rather than absorbing whatever else came with the change.
#:
#: v0.16.1: 190 -> 193 files. Three added, none removed, none moved:
#: `migrations/0015_bag_identity.sql` (the bag key), `ui/app/views/broker/parts/card.js` (the
#: situation
#: card, split out when the server-side search pushed `views/broker/situations.js` over the
#: module-graph
#: guard) and `ui/favicon.svg` (F96 — `img-src 'self'` forbids the data: URI that would otherwise
#: be a one-line fix). The other `src/` diffs are edits to files that already existed, and the
#: digest moves with them in the commit that makes each one.
#:
#: v0.16.2: 193 -> 195 files. Two added, none removed, **twelve moved**: `store/idle.py`, which is
#: `situations.py`'s four idle-population queries after the critical repair pushed that module to
#: 415 lines against the 400-line guard (DECISIONS #274), and `api/routes/__init__.py`, which is
#: the package the twelve `routes_*.py` modules moved into (DECISIONS #278). **No migration**: the
#: idle-but-active situation is derived, so `0015` is still the head of the schema.
#: v0.16.3: 195 -> 198 files. Three added, none removed, none moved:
#: `migrations/0016_operator_declaration.sql` (the operator's declaration, and the two stored
#: derivations it drops), `store/situation_reads.py` — `read_models.py`'s one cohesive cluster
#: after the release pushed that module to 508 lines against the 400-line guard, taking both of
#: its sibling-inheritance edges with it (DECISIONS #280-#284) — and
#: `ui/app/views/broker/parts/declare.js`, the three declaration controls, split out of the member
#: row
#: for the same module-graph reason `members.js` and `card.js` were.
#:
#: v0.16.6: 204 -> 210 files. Three added, none removed, none moved, and **no migration** —
#: `0016` is still the head of the schema. `ui/app/charts.js` (the three chart types),
#: `ui/app/chartdata.js` (their arithmetic, separate because it is pure and is driven directly by
#: tests with no DOM) and `ui/app/views/broker/parts/pulse.js` (the Overview's five bands, out of
#: `views/broker/overview.js` at 22 552 bytes against the 17 579-byte module-graph guard) — and
#: `ui/app/views/parts/estate.js`, the Graph screen's second projection and its two derived
#: tables, out of `views/broker/graph.js` at the same ceiling — and
#: `ui/app/views/broker/parts/marks.js`, the timeline's half of that same boundary, and
#: `ui/app/views/broker/parts/evidence.js`, which draws the promotion record over time and states
#: the three things nothing measures. A release that
#: drew charts on four screens added **no route and no route parameter** (DECISIONS #306).
#:
#: v0.17.1: 213 files, unchanged — **no file added, removed or moved**, which is the first thing
#: this pin says and the reason the count is asserted separately from the digest. Two files differ
#: in content: `ingest/known_oids.py` (the `standard_severity` read, and `BUNDLED_SOURCES` citing
#: every bundled table — #337, #344) and `store/read_models.py` (the `declared > standard > learned`
#: precedence chain and the `provenance` breakdown — #338, #341). The one behaviour that moved with
#: them is `GET /api/stats`, 290 -> 343 bytes on all three roles, and
#: `fixtures/behaviour-identity.txt` records exactly those three lines and no others. `make eval`'s
#: stdout hash did not move at all: `c2e8a0ce…` before and after, checked against a stashed tree.
#:
#: Then one more, for the console half (#348): `ui/app/views/broker/parts/severity.js` appends the
#: provenance clause to the band's note and carries the vocabulary that names the sources. Three
#: files in total; still 213; still no route but `/api/stats` and that module's own asset.
#:
#: `ui/app/format.js` is **byte-identical**, and that is a decision rather than an accident. The
#: source vocabulary was written there first, on the *"one place where a token becomes a name"*
#: argument that put `band()` there — and it pushed the file 1 146 bytes over the module-graph
#: ceiling, because `format.js` had 228 bytes of headroom (F127). It moved to its only consumer.
#:
#: **v0.21.0: 226 -> 253 files.** Twenty-seven, and the count is worth reading as the shape of the
#: release rather than as a number: three migrations (`0019` severity provenance, `0020`
#: organization, `0021` the window tables), four engine modules under a new `engine/mw/` package
#: plus `engine/operate/window_sweep.py`, five store modules, five API modules (two route modules
#: for one resource, because Part III's verbs and the resource itself split at the 400-line guard,
#: plus the request models, the shaping and the inventory routes), `crosscutting/rbac/route_map.py`
#: and `crosscutting/shaping/timezones.py`, and six console modules. **No file was deleted and none
#: moved**; what was removed this release is named in `HANDOFF.md` §7.4 and is smaller than a file
#: in every case.
#:
#: **v0.21.1: 253 -> 255.** Two console modules. `views/broker/parts/mwsummary.js` is the Overview's
#: planned-work card, and `views/broker/parts/mwreview.js` is the stepper's card 4, split out of
#: `mwform.js` when the UX repairs pushed it to 448 lines — split along a noun rather than the
#: limit being raised, which is what MODULE-ARCHITECTURE.md §2 asks for.
#: **v0.22.0: 255 -> 273.** Twenty-two added and four removed. Added: three migrations
#: (`0022`-`0024`); five store modules (`host_samples`, `class_rules`, `catalogue_reads`,
#: `activity`, `attention`); six API modules (the `host`, `activity`, `elements`, `attention` and
#: `catalogue` routes, and the `catalogue_import` parser); `crosscutting/posture.py`; seven
#: console modules (`info`, `layout`, `netgraph`, `parts/element`, `parts/oidtree`,
#: `parts/importbox`, `parts/mwdetail`). Removed: `app/vendor.js`, `views/parts/estate.js`, and d3
#: with its licence (ADR #383) — what else was removed is named in `HANDOFF.md`.
#:
#: **v0.26.0: 293 -> 323.** Thirty added, none removed: one migration (`0026`); the correlation
#: core's five (`features`, `retrieval`, `episodes`, `grouping`, and `pairs` split out of
#: `correlate.py`); the model's eight (`gam`, `gam_data`, `gam_fit`, `gam_interactions`, `search`,
#: `shipped`, `site`, `site_search`) and `evaluation/model_metrics`; `operate/autonomy`,
#: `autonomy_judge` and `flap` (split out of `engine.py`); `store/autonomy` and `store/decider`;
#: four API modules (`routes/decider`, `models_decider`, `public_paths`, `shipped_view` — split off
#: the routes at the 400-line guard); six console modules. **No model file is among them** — the
#: build ships none (ADR #422).
#:
#: **v0.28.0: 354 -> 357.** Three added, none removed: `engine/operate/occurrence.py` and
#: `store/occurrences.py` (ADRs #431, #433) and `api/core/body_limit.py` (#434).
#: **v0.28.1: 357 -> 357.** No file added, removed or moved, and no behaviour changed: the tests
#: moved into area folders, so every docstring and comment that cites one names its new path.
#: **v0.30.0: 368 -> 387.** Nineteen added, none removed: migration `0029`; `ingest/snmpconf.py`,
#: `usm.py` and `ber.py`; `crosscutting/mail.py`; `store/recovery.py`; six API modules
#: (`models_settings`, `reference`, and the `snmp`, `email`, `recovery` and `apidoc` routes); six
#: console modules (`recover`, `parts/snmp`, `snmpuser`, `email`, `apiref`, `scopeexamples`) and
#: `ui/login-bg.svg` (ADRs #443-#446).
#: **Unreleased: 387 -> 392.** Five added, none removed: `engine/operate/deadline.py` (#447),
#: `engine/operate/upkeep.py` and `store/batch_writes.py` (#448), `ingest/worker.py` and
#: `ingest/process.py` (#449). `store/situations.py` lost `add_link`, now `add_links`.
#: **Then 392 -> 399.** Seven added, none removed: `ingest/spool.py`, `ingest/records.py`,
#: `ingest/decoder.py` and `engine/operate/intake.py` (the spool, its record, the decoder and the
#: engine's reader, #450); `engine/operate/pipeline.py` and migration `0030` (the KPI's record,
#: #451); `ui/app/views/broker/parts/pipeline.js` (the Overview's trap pipeline).
#: **Then 399 -> 375.** PostgreSQL (ADR #452): the thirty SQLite migrations `0001`-`0030`
#: removed and `0031_postgresql.sql`, the designed baseline, added; `store/db.py` (the writer and
#: the reader pool), `store/codecs.py`, `store/sql.py` (the placeholder translation),
#: `store/importer.py` (the one-way SQLite import) and `store/cli.py` (the CLI's database
#: plumbing) added.
#: **Then 375 -> 380.** Five added, none removed (ADR #453): `crosscutting/vault.py` (the secret
#: key: sealing, blind indexes, the password pepper), `store/sealing.py` (what is sealed, where),
#: `store/privileges.py` (the runtime role's grants), `api/access/users.py` (the account routes,
#: split from `admin.py` with the ceiling check) and migration `0032_hardening.sql`.
#: **Then 380 -> 401.** Twenty-one added, none removed — the NOC plane (ADRs #454-#458):
#: `crosscutting/secretbox.py` (the vault's second key and seal), `crosscutting/stepup.py`,
#: `crosscutting/rbac/noc_map.py`, the `engine/noc/` domain (`__init__`, `kinds`, `health`,
#: `probe`, `lease`), `store/noc_vault.py` and `store/noc_access.py`, migration
#: `0033_noc_vault.sql`, `api/models/noc.py`, `api/noc/noc_gate.py`, the `secrets` and `noc_access`
#: routes, and six console modules (`plane`, `views/secrets`, `parts/secretform`, `stepup`,
#: `secretdetail`, `nocgrants`).
#: **Then 401 -> 422.** Twenty-one added, none removed — NOC cases (ADRs #459-#461):
#: `crosscutting/audit_noc.py` (the NOC's audit actions, split at the guard), `engine/noc/`
#: `cases`, `kpi`, `feed`, `case_ops` and `case_loop`, `store/noc_cases.py` and
#: `store/noc_feed.py`, migration `0034_noc_cases.sql`, `api/models/cases.py`,
#: `api/cases/case_view.py`, `api/cases/case_close.py`, the `cases` and `case_feed` routes, and
#: seven console modules (`views/cases`, `views/nockpis`, `parts/caseclock`, `caseform`, `caseacts`,
#: `casefeed`, `casedetail`).
#: **Then 422 -> 431.** Nine added, none removed — the executor and playbooks (ADRs #462, #463):
#: `engine/noc/` `commands`, `executor`, `playbook` and `runbook`, `store/noc_playbooks.py`,
#: migration `0035_noc_automation.sql`, the `noc_exec` and `playbooks` routes, and the
#: `views/playbooks` console module.
#: **Then 713 -> 719.** Six added, none removed — Availability drawn, with a fix per check (ADR
#: #556): `engine/operate/topology.py` and `availfix.py`, migration `0062_backup_request.sql`, and
#: three console modules (`parts/availtopo`, `availdetail`, `availfixes`).
SRC_TREE_DIGEST = "ce90e4cf5df2dfeb7d68580450e9327460dbfe4f3ee9c747be19ae7d393f5853"
SRC_FILE_COUNT = 719
SRC_VERSION_FILE = "src/netcorenoc/__init__.py"


def _src_tree_digest() -> tuple[str, int]:
    import hashlib

    root = PKG.parent.parent  # …/src/netcorenoc -> …/src -> repo root
    # Sorted by the POSIX string, not by Path, because Path ordering compares parts and would put
    # `api/app.py` on the other side of `agreement.py`. The digest is order-sensitive by design,
    # so the ordering is part of the pin and is stated rather than inherited from a comparison
    # operator that could change between Python versions.
    paths = sorted(
        p.relative_to(root).as_posix()
        for p in (root / "src").rglob("*")
        if p.is_file() and _is_source(p)
    )
    digest = hashlib.sha256()
    for relative in paths:
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256((root / relative).read_bytes()).digest())
    return digest.hexdigest(), len(paths)


def _is_source(path: Path) -> bool:
    """Tracked source only. `__pycache__` and `*.egg-info` are build output that appears from
    merely importing the package, and a guard that a test run can turn red by existing is noise."""
    parts = path.parts
    if any(part == "__pycache__" or part.endswith(".egg-info") for part in parts):
        return False
    if path.suffix == ".pyc":
        return False
    return bool(path.as_posix().split("/src/", 1)[-1] != "netcorenoc/__init__.py")


def test_src_is_byte_identical_to_the_pin_except_the_version_string() -> None:
    """Every file under `src/`, by path and by content, against one recorded digest.

    The exclusion is exactly one file and it is named, not globbed: `__init__.py` carries
    `__version__` and nothing else a release changes. An exclusion pattern would be a hole.
    """
    actual, count = _src_tree_digest()
    assert count == SRC_FILE_COUNT, (
        f"{count} source files under src/ excluding the version file; the pin records "
        f"{SRC_FILE_COUNT}. A file was added or removed, which is a src/ change whatever its "
        "contents — and in a release of pure moves it is a defect."
    )
    assert actual == SRC_TREE_DIGEST, (
        f"src/ has moved.\n  pinned:  {SRC_TREE_DIGEST}\n"
        f"  actual:  {actual}\n\n"
        "A release that legitimately changes src/ recomputes SRC_TREE_DIGEST in the same commit, "
        "which makes the change one reviewable line of a diff instead of something that happened."
    )


def test_the_version_file_is_the_only_thing_the_digest_forgives() -> None:
    """The control. Without it the test above passes on a digest that excluded everything, or on
    one whose exclusion silently grew — and it asserts the version file is genuinely excluded, so
    the bump this release makes is not being smuggled past a guard that never looked."""
    from netcorenoc import __version__

    root = PKG.parent.parent
    assert not _is_source(root / SRC_VERSION_FILE), "the version file must be excluded"
    assert _is_source(util.module_path("learn.py")), "an ordinary module must be included"
    assert not _is_source(PKG / "__pycache__" / "learn.cpython-312.pyc"), "build output is not src"
    assert __version__ == "0.30.0", "the version this release carries"


def test_no_runtime_path_is_derived_by_counting_parents() -> None:
    """**A path written as a number is wrong the moment the module moves** (v0.16.2, F102).

    Two module-level constants in the runtime package resolved a directory by walking up a fixed
    number of `.parent`s from `__file__`. One of them broke in this release: `routes_static.py`
    moved into `api/routes/` and its `Path(__file__).parent.parent / "ui"` silently repointed the
    console at `api/ui/`, a directory that does not exist. Every static route answered 500 and the
    console did not load — caught only because the behaviour record and eight UI tests drive the
    real server, and by nothing in the move itself.

    Both now resolve from `netcorenoc.__file__`, which is the package's own location and is right
    from anywhere in the tree. This is what stops the third one being written.

    **One `.parent` is allowed**: `Path(__file__).parent` is *this module's own directory*, which
    is a fact about the file rather than a count of steps to somewhere else, and it stays correct
    under a move because it moves with it.
    """
    import re

    offenders: list[str] = []
    pattern = re.compile(r"__file__\s*\)?(?:\.resolve\(\))?(?:\s*\.\s*parents?\b[^\n]*){2,}")
    for path in sorted(PKG.rglob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#") or '"' in stripped.split("__file__")[0]:
                continue  # a comment, or the constant quoted inside a docstring explaining it
            if pattern.search(line) or (".parents[" in line and "__file__" in line):
                offenders.append(f"{path.relative_to(PKG)}:{lineno}: {stripped}")
    assert not offenders, (
        "runtime module(s) deriving a path by counting `.parent`s from `__file__`:\n  "
        + "\n  ".join(offenders)
        + "\n\nResolve from `netcorenoc.__file__` instead: a count is wrong the moment the module "
        "moves, which is what happened to `web/static.py` in v0.16.2 (F102)."
    )


def test_no_migration_reads_a_clock_of_its_own() -> None:
    """**Every timestamp in this appliance comes from Python's `time.time()`** (v0.21.0).

    `0020` seeded the default organization with `strftime('%s', 'now')` — SQLite's clock, the one
    place in the tree a timestamp came from anywhere else. It cost the release its
    behaviour-identity record: `tests/support/behaviour_identity.py` freezes `time.time` and cannot
    reach a clock inside the database engine, so one seeded row made the whole HTTP record
    irreproducible across processes, and the harness reported exactly that — *"something in a
    response varies for a reason this harness has not named"*.

    The deeper reason is not the test. A row created **by a migration** has no creation instant of
    its own to record; stamping it with the moment a schema upgrade happened to run answers *"when
    was this created?"* with *"when did you upgrade?"*. A seeded row is as old as the database, and
    `0.0` says so.

    Scanned rather than listed, so a migration added later cannot reintroduce it quietly.
    """
    import re

    clocks = re.compile(
        r"strftime\s*\(|datetime\s*\(\s*'now'|CURRENT_TIMESTAMP|julianday\s*\(", re.I
    )
    offenders: list[str] = []
    for path in sorted((PKG / "migrations").glob("*.sql")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("--"):
                continue  # prose may name the thing it is explaining
            if clocks.search(line):
                offenders.append(f"{path.name}:{lineno}: {stripped[:80]}")
    assert not offenders, (
        "these migrations read a clock inside SQLite rather than taking one from the "
        "application:\n  " + "\n  ".join(offenders)
    )


def test_the_migration_clock_scanner_would_see_one() -> None:
    """The control. Without it the test above passes on a regex that matches nothing."""
    import re

    clocks = re.compile(
        r"strftime\s*\(|datetime\s*\(\s*'now'|CURRENT_TIMESTAMP|julianday\s*\(", re.I
    )
    for sample in (
        "VALUES ('x', strftime('%s', 'now'), 1);",
        "created_at REAL DEFAULT CURRENT_TIMESTAMP",
        "SELECT datetime('now')",
    ):
        assert clocks.search(sample), f"the scanner cannot see {sample!r}"
    assert not clocks.search("INSERT INTO organization VALUES ('Default organization', 0.0);")
