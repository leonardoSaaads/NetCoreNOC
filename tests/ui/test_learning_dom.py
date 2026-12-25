"""What is deciding, what a promotion was decided on, and the four quantities that may be drawn."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from netcorenoc.store import Store

import domdriver
import uifixtures
from domdriver import dom_test
from uiscreens import MODELS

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
    genuinely absent, and `views/broker/situations/verdict.js` has rendered that as "not computable"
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
    missing one fails too, which is the same reason `views/broker/situations/verdict.js` transcribes
    the four
    rather than iterating whatever the document happens to hold.
    """
    import netcorenoc
    from netcorenoc.engine.evaluation.promotion import QUANTITY_NAMES

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"

    # **Every module that declares one, found by looking** (F114's second half, v0.16.7).
    #
    # This guard read `views/broker/learning/evidence.js` and nothing else, while
    # `views/broker/situations/verdict.js`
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
    # matched the string anywhere outside a comment and fired on
    # `views/broker/learning/evidence.js`, which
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
    evidence = (ui / "views" / "broker" / "learning" / "evidence.js").read_text(encoding="utf-8")
    assert str(DEFAULT_SAMPLE_RATE) in evidence, (
        f"the Evidence screen does not name the shadow sampler's default rate "
        f"({DEFAULT_SAMPLE_RATE}); a later release adding a sampled chart would have no anchor."
    )
    assert "sample_rate" in evidence, (
        "the Evidence screen does not name `challenger_run.sample_rate`, which is where a rate "
        "must be READ from — the default is a fallback and a deployment may change it."
    )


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
    assert "views/broker/learning/evidence.js" in found, (
        f"the scan no longer reaches the Evidence screen, which is the module the guard was "
        f"originally written against. It found: {sorted(found)}"
    )
    assert "views/broker/situations/verdict.js" in found, (
        f"the scan does not reach `views/broker/situations/verdict.js`, which declares its own "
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
