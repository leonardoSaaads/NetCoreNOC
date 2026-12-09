"""The evaluation harness is a gate, so it must itself be trustworthy.

Three properties are asserted here:

1. **Determinism** — two consecutive replays of the whole corpus produce byte-identical
   metrics. A non-deterministic harness cannot gate anything.
2. **Non-regression** — the three headline metrics (``pairwise_f1``, ``ari``,
   ``entity_accuracy``) never fall below the frozen v0.2.0 baseline by more than the
   published tolerance. This is the check ``make qa`` runs on every algorithmic change.
3. **Corpus coverage** — the labelled corpus actually exercises the phenomena this version
   targets: PON proxying, multi-level containment, decoy varbinds, dual incidents, v1 traps.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import paths

EVAL = paths.REPO_ROOT / "eval"

import harness  # noqa: E402

# **Two baselines, because they answer two questions** (v0.18.0, F136).
#
# `BASELINE` is what `make eval` gates against and what `make eval-baseline` re-cuts; it moves
# when correlation behaviour changes on purpose. `V020` is the v0.2.0 measurement, immutable —
# the tests below that describe what v0.3.0 improved on are claims about history, and they were
# reading the same file the re-baseline target overwrites. Nothing caught it because no release
# had re-cut a baseline since the target was added in v0.17.0.
BASELINE = json.loads((EVAL / "baselines" / "current.json").read_text())
V020 = json.loads((EVAL / "baselines" / "v0.2.0.json").read_text())


# v0.27.0: `make eval` replays with the league this build packages, its champion deciding — so the
# tests of what `make eval` measures ask for it (`packaged_league`); every other test in the suite
# runs on the fail-safe formula (`conftest._no_packaged_league`). Parity mode stays the formula.

# ADR #534: a replay of the corpus is the suite's slowest call, and four tests read the same
# packaged document and two the same parity one. Each is replayed once per process and shared;
# the determinism test still compares two replays, the shared one and a fresh one. The module stays
# on one xdist worker (`make test` distributes by group) so the sharing holds under `-n`.
pytestmark = pytest.mark.xdist_group("eval_replay")

_REPLAYS: dict[bool, dict[str, Any]] = {}


async def _replay(*, promote: bool) -> dict[str, Any]:
    """The corpus replayed in this mode, once per process. A packaged replay is only asked for
    under `packaged_league` and a parity one never under `test_model`, so the mode is the key."""
    if promote not in _REPLAYS:
        _REPLAYS[promote] = await harness.run_all(promote=promote)
    return _REPLAYS[promote]


async def test_harness_is_deterministic(packaged_league: object) -> None:
    first = await _replay(promote=True)
    second = await harness.run_all()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


async def test_no_regression_against_frozen_baseline(packaged_league: object) -> None:
    current = await _replay(promote=True)
    # The aggregate and every scenario (ADR #429), exactly as `make eval` gates.
    assert harness._regressions(current, BASELINE) == []


def test_the_gate_reads_every_scenario_not_only_the_pooled_aggregate() -> None:
    """A split ten-alarm scenario beside a thousand-alarm storm barely moves the pooled F1; the
    gate must still see it (ADR #429)."""
    base = {
        "aggregate": {"pairwise_f1": 1.0, "ari": 1.0, "entity_accuracy": 0.5},
        "scenarios": {
            "olt_storm": {"pairwise_f1": 1.0, "ari": 1.0, "entity_accuracy": 0.5},
            "fiber_cut": {"pairwise_f1": 1.0, "ari": 1.0, "entity_accuracy": 1.0},
        },
    }
    current = json.loads(json.dumps(base))
    current["aggregate"]["pairwise_f1"] = 0.999
    current["scenarios"]["fiber_cut"]["pairwise_f1"] = 0.6
    assert harness._regressions(current, base) == ["fiber_cut/pairwise_f1 0.6000 < 1.0000-0.01"]
    current["scenarios"]["new_scenario"] = {"pairwise_f1": 0.0}
    assert len(harness._regressions(current, base)) == 1, "a new scenario is not a regression"
    assert harness._regressions(base, base) == []


#: Scenarios whose cold-mode metrics have **deliberately** left v0.2.0, each with the release
#: that moved them and why. Every other scenario must still reproduce v0.2.0 byte-for-byte, which
#: is what keeps this a parity gate rather than a list of excuses.
DECLARED_DIVERGENCES = {
    "camera_nvr": "v0.3.0 (S2): v0.2.0 quarantined its SNMPv1 traps; they are now ingested.",
    "dual_incident": (
        "v0.18.0 (F76): the scorer no longer applies learned cross-element affinity across "
        "enterprise subtrees, so the two incidents stay separate — pairwise_f1 0.6364 -> 1.0000, "
        "ari 0.0000 -> 1.0000, over_merge_rate 1.0000 -> 0.0000. The scenario's own description "
        "says 'must stay separate'; until now it did not."
    ),
}


async def test_cold_mode_reproduces_the_v020_baseline() -> None:
    """Cold/parity mode (no promotion) reproduces the frozen v0.2.0 output byte-for-byte on
    every fixture except the divergences a release declared — the mechanical parity gate.

    **A divergence must be declared, not discovered.** `DECLARED_DIVERGENCES` names each one and
    the release that caused it, so a grouping change nobody intended still fails here; that is
    the whole value of a parity gate against a nine-release-old measurement.
    """
    cold = await _replay(promote=False)
    for name, expected in V020["scenarios"].items():
        if name in DECLARED_DIVERGENCES:
            continue
        assert cold["scenarios"][name] == expected, (
            f"cold-mode {name} diverged from v0.2.0 and no release declared it. If the change is "
            f"intended, add {name} to DECLARED_DIVERGENCES with the reason and the numbers."
        )


async def test_parity_mode_is_the_formula_even_when_a_model_is_packaged(
    test_model: object,
) -> None:
    """`--cold` reproduces v0.2.0, which had only the formula: a league must not decide there.
    `test_model` makes a one-GAM league the champion — which, deciding, merges `background_noise`
    (F1 1.0 -> 0.0) — and parity mode must not even look at it."""
    cold = await harness.run_all(promote=False)
    for name, expected in V020["scenarios"].items():
        if name not in DECLARED_DIVERGENCES:
            assert cold["scenarios"][name] == expected, f"{name}: a model decided in parity mode"


async def test_every_declared_divergence_is_a_real_one() -> None:
    """The control: an entry that no longer diverges is an exemption hiding a passing case.

    Without this, `DECLARED_DIVERGENCES` becomes a place to park scenarios, and the parity gate
    quietly shrinks to nothing — the shape `test_no_module_may_join_the_allowlist` guards against
    for the size gate, for the same reason.
    """
    cold = await _replay(promote=False)
    for name in DECLARED_DIVERGENCES:
        assert name in V020["scenarios"], f"{name} is declared divergent and is not in v0.2.0"
        assert cold["scenarios"][name] != V020["scenarios"][name], (
            f"{name} is listed as a declared divergence but now matches v0.2.0 exactly; remove "
            "it from DECLARED_DIVERGENCES so the parity gate covers it again"
        )


async def test_learning_mode_lifts_entity_accuracy(packaged_league: object) -> None:
    """The headline: with promotion on, entity attribution improves dramatically over the
    proxied storms while grouping (pairwise_f1) never regresses."""
    learned = await _replay(promote=True)
    agg = learned["aggregate"]
    assert agg["entity_accuracy"] > 0.3  # up from v0.2.0's 0.032
    assert agg["pairwise_f1"] >= BASELINE["aggregate"]["pairwise_f1"] - harness.GATE_TOLERANCE
    # The PON dying-gasp storm is the clearest win: ONUs learned from their varbinds.
    assert learned["scenarios"]["pon_dying_gasp"]["entity_accuracy"] > 0.5


def test_baseline_is_frozen_and_complete() -> None:
    """The committed baseline covers every corpus scenario and every reported metric."""
    corpus = {p.stem for p in (EVAL / "corpus").glob("*.json")}
    assert BASELINE["scenarios"].keys() == corpus
    for metric in ("pairwise_f1", "ari", "entity_accuracy", "dedup_ratio", "over_merge_rate"):
        assert metric in BASELINE["aggregate"]


def test_corpus_covers_the_targeted_phenomena() -> None:
    corpus = {p.stem for p in (EVAL / "corpus").glob("*.json")}
    for required in (
        "pon_dying_gasp",  # proxied reporting: entity in varbinds
        "pon_pon_port_down",  # multi-level containment
        "chassis_card_fail",  # proxied reporting, two-level containment
        "decoy_varbinds",  # timestamp / sequence / constant decoys
        "dual_incident",  # over-merge guard
        "camera_nvr",  # SNMPv1 archetype
    ):
        assert required in corpus, f"corpus is missing {required}"

    v1 = json.loads((EVAL / "corpus" / "camera_nvr.json").read_text())
    assert any(int(e.get("version", 2)) == 1 for e in v1["events"]), "camera_nvr needs v1 traps"

    decoy = json.loads((EVAL / "corpus" / "decoy_varbinds.json").read_text())
    oids = {vb["oid"] for e in decoy["events"] for vb in e["varbinds"]}
    assert len(oids) >= 4, "decoy scenario must present several competing varbinds"


def test_baseline_shows_the_v020_weaknesses_to_be_improved() -> None:
    """Sanity: the frozen baseline records the failures v0.3.0 exists to fix — proxied
    entity attribution near zero, and the instance heuristic leaving dedup poor."""
    agg = V020["aggregate"]
    assert agg["entity_accuracy"] < 0.2, "baseline entity attribution should be poor (proxying)"
    assert agg["pairwise_f1"] > 0.9, "baseline grouping is already good; v0.3.0 must not regress it"


@pytest.mark.parametrize("scenario", ["pon_dying_gasp", "olt_storm", "chassis_card_fail"])
def test_proxied_scenarios_attribute_to_the_ne_in_the_baseline(scenario: str) -> None:
    """Under v0.2.0 the proxied storms attribute every alarm to the reporting NE, so their
    per-scenario entity accuracy is far below one — the gap v0.3.0 closes."""
    assert V020["scenarios"][scenario]["entity_accuracy"] < 0.5


# --- what the corpus is, pinned (v0.17.0, DECISIONS #327) ----------------------------------------
#
# `make corpus` regenerates `eval/corpus/*.json` from `eval/generators/corpus_gen.py`, and `make
# eval` gates on what that directory holds. Nothing compared the two, so a regeneration that changed
# a scenario was an invisible edit: the frozen baseline would be re-measured against a different
# corpus and the `make eval` hash would move for a reason nobody had to state.
#
# **This is the instrument the eval hash is not.** Measured in v0.17.0's Phase 0, `make eval`'s
# stdout hash is insensitive to a 50 % perturbation of the class-affinity term, because no link on
# this corpus crossed the threshold differently — a snapshot of *aggregate metrics* can only see a
# change that moves one. A digest over the corpus bytes is insensitive to nothing.
#
# **When a release legitimately grows the corpus** it updates these three constants in the same
# commit, beside the `make eval-baseline REASON="…"` entry that re-cuts the baseline (#324) — the
# reviewable-line-in-a-diff discipline `TRAP_PATH_HASHES`, `UI_HASHES` and `SRC_TREE_DIGEST` use.

#: SHA-256 over `eval/corpus/*.json`, path hashed alongside contents, ordered by the POSIX string:
#:
#:     for each path in sorted order:  update(path); update(b"\0"); update(sha256(contents))
#:
#: The path is in the digest, so **renaming a scenario file moves it** even when every byte of every
#: file is unchanged. That matters here more than it does for `src/`: `harness.run_all` enumerates
#: this directory with `sorted(CORPUS_DIR.glob("*.json"))`, so the filenames are the replay order.
#: v0.26.0: 10 -> 11 scenarios, 3 159 -> 3 175 events — `dual_incident_same_vendor.json` added
#: (`make eval-baseline` entry of the same commit); the ten existing files are byte-identical.
CORPUS_DIGEST = "48fb147f9438e26bf13bf67942739bdccd811d3e8357e255aeb6b082590ba62d"
CORPUS_SCENARIOS = 13
CORPUS_EVENTS = 3223


def _corpus_digest() -> tuple[str, int, int]:
    """`(digest, scenario count, total event count)` over the labelled corpus."""
    import hashlib

    corpus = EVAL / "corpus"
    paths = sorted(p.relative_to(corpus).as_posix() for p in corpus.glob("*.json"))
    digest = hashlib.sha256()
    events = 0
    for relative in paths:
        digest.update(relative.encode())
        digest.update(b"\0")
        raw = (corpus / relative).read_bytes()
        digest.update(hashlib.sha256(raw).digest())
        events += len(json.loads(raw).get("events", []))
    return digest.hexdigest(), len(paths), events


def test_the_corpus_is_byte_identical_to_its_pin() -> None:
    """**The gate.** `make corpus` cannot change the gate's subject without a reviewable line.

    A red here means `eval/corpus/` moved. If that was intended — a scenario added, a label
    corrected — update the three constants above **and** re-cut the baseline with
    `make eval-baseline REASON="…"`, which records both digests and what moved (#324). If it was not
    intended, someone ran `make corpus` against a generator that no longer reproduces the shipped
    corpus, and that is a defect in the generator rather than a new corpus.
    """
    digest, scenarios, events = _corpus_digest()
    assert scenarios == CORPUS_SCENARIOS, (
        f"{scenarios} corpus scenarios; the pin records {CORPUS_SCENARIOS}. A scenario was added "
        "or removed, which changes what the frozen baseline is a baseline OF."
    )
    assert events == CORPUS_EVENTS, (
        f"{events} corpus events; the pin records {CORPUS_EVENTS}. The scenario count is the "
        "same, so a scenario's contents moved — which the count alone would not have shown."
    )
    assert digest == CORPUS_DIGEST, (
        f"the corpus moved.\n  pinned: {CORPUS_DIGEST}\n  actual: {digest}\n\n"
        "Both the count and the event total matched, so this is a change inside a scenario that "
        "preserved how many events it holds — a relabelled root, a changed varbind, a different "
        "source address. Exactly the edit an aggregate-metrics snapshot can miss."
    )


def test_the_corpus_digest_is_sensitive_to_a_single_byte(tmp_path: Path) -> None:
    """The control. A digest that ignored contents, or ignored paths, would pin nothing.

    Both halves are asserted, because they fail differently: a digest over contents alone would let
    two scenarios swap filenames — and filenames are the replay order, since `run_all` globs this
    directory — while a digest over paths alone would let any scenario's body be rewritten.
    """
    import hashlib

    def digest(files: dict[str, bytes]) -> str:
        out = hashlib.sha256()
        for name in sorted(files):
            out.update(name.encode())
            out.update(b"\0")
            out.update(hashlib.sha256(files[name]).digest())
        return out.hexdigest()

    base = {"a.json": b'{"name": "a"}', "b.json": b'{"name": "b"}'}
    assert digest(base) != digest({**base, "a.json": b'{"name": "a "}'}), "contents are not in it"
    assert digest(base) != digest({"a2.json": base["a.json"], "b.json": base["b.json"]}), (
        "paths are not in the digest, so two scenarios could swap names and change the replay order"
    )


def test_the_corpus_pin_names_the_scenarios_the_harness_will_replay() -> None:
    """The pin covers the set `harness.run_all` actually enumerates, not a directory beside it.

    `run_all` uses `sorted(CORPUS_DIR.glob("*.json"))`. If the two ever read different places the
    pin would be guarding a corpus nobody replays, which is the F112 shape — a rule whose scope is
    narrower than the thing it claims to cover.
    """
    replayed = sorted(p.name for p in harness.CORPUS_DIR.glob("*.json"))
    pinned = sorted(p.name for p in (EVAL / "corpus").glob("*.json"))
    assert replayed == pinned, f"the harness replays {replayed}; the pin covers {pinned}"
    assert len(replayed) == CORPUS_SCENARIOS
