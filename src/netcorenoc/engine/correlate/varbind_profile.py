"""The varbind profiler: which varbind identifies the alarmed entity and which contains it,
read off one set of bounded counters. Runs in memory in the engine under the batch lock and
is flushed by ``maintenance()`` (prime directive 2); every accumulator is capped and evictable.

A discriminator is scored by three explainable terms, ``S_entity = 0.35*R + 0.45*X + 0.20*D``:
``R`` = repeat rate (an index recurs, a timestamp never does), ``X`` = mean cross-class Jaccard
(the decisive term — only an entity id makes the *same* value appear under different alarm
classes on one NE, e.g. ONU 42 in both loss-of-signal and dying-gasp), ``D`` = not a counter.
Containment is the functional-dependency test (S6). The predicate is evaluated here and acted
on by the engine (S5/S6) — this module never creates an entity. See docs/DESIGN.md.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

# Imported back from the extraction, and **re-exported** in the PEP 484 `as` form so every name
# `varbind_profile` exported at v0.7.3 still resolves from here: `severity.py` reads
# `MAX_DISPLAY_CHARS`, `tests/correlation/test_promotion.py` reads `ENTITY_PROMOTE_SCORE`, and
# `tests/ingest/test_varbind_profile.py` imports `Accumulator`, `ENTITY_PROMOTE_OBS` and
# `MAX_TRACKED_VALUES` (Phase 0's inventory). The split is invisible to all of them.
from netcorenoc.engine.correlate.varbind_accum import ENTITY_MAX_CARD_RATIO as ENTITY_MAX_CARD_RATIO
from netcorenoc.engine.correlate.varbind_accum import ENTITY_MIN_DISTINCT as ENTITY_MIN_DISTINCT
from netcorenoc.engine.correlate.varbind_accum import ENTITY_PROMOTE_OBS as ENTITY_PROMOTE_OBS
from netcorenoc.engine.correlate.varbind_accum import ENTITY_PROMOTE_SCORE as ENTITY_PROMOTE_SCORE
from netcorenoc.engine.correlate.varbind_accum import FD_MIN_PAIRS as FD_MIN_PAIRS
from netcorenoc.engine.correlate.varbind_accum import FD_THRESHOLD as FD_THRESHOLD
from netcorenoc.engine.correlate.varbind_accum import MAX_DISPLAY_CHARS as MAX_DISPLAY_CHARS
from netcorenoc.engine.correlate.varbind_accum import MAX_DISPLAY_VALUES as MAX_DISPLAY_VALUES
from netcorenoc.engine.correlate.varbind_accum import MAX_TRACKED_VALUES as MAX_TRACKED_VALUES
from netcorenoc.engine.correlate.varbind_accum import Accumulator as Accumulator
from netcorenoc.engine.correlate.varbind_accum import Candidate as Candidate
from netcorenoc.engine.correlate.varbind_accum import _CoOccur as _CoOccur
from netcorenoc.engine.correlate.varbind_accum import value_hash as value_hash
from netcorenoc.ingest.vocabulary import known_oids

# -- constants (one block, one line each) -------------------------------------------------
W_R, W_X, W_D = 0.35, 0.45, 0.20  # entity-score term weights (X decisive)
ENTITY_MARGIN = 1.25  # winner must beat the runner-up by this factor
MAX_TRACKED_VARBINDS_PER_CLASS = 32  # distinct varbind OIDs per (NE, class); LRU by n_obs
MAX_ENTITIES_PER_NE = 10_000  # cardinality-DoS cap, enforced by the engine (S5/§6)
MAX_ENTITY_LEVEL = 3  # containment depth cap (S6)
MAX_COOCCUR_PAIRS = 4096  # cap on tracked varbind-pairs (bounds FD memory)

# Standard framing varbinds are never entity discriminators — skip them (bounds memory too).
_SKIP_OIDS = frozenset(
    {
        known_oids.SYS_UPTIME_OID,
        known_oids.SNMP_TRAP_OID,
        "1.3.6.1.6.3.1.1.4.3.0",  # snmpTrapEnterprise
        "1.3.6.1.6.3.18.1.3.0",  # snmpTrapAddress (the v1 agent address)
    }
)


Key = tuple[int, int, str]  # (ne_id, class_id, varbind_oid)
# ne_id, class_id, oid, n_obs, n_repeat, n_monotonic, n_numeric, n_distinct, score, role, updated_at
ProfileRow = tuple[int, int, str, int, int, int, int, int, float, str | None, float]


class VarbindProfiler:
    """In-memory accumulators plus scoring; persistence and pruning are driven by the store."""

    per_class = MAX_TRACKED_VARBINDS_PER_CLASS  # the rows `load_rows` wants per (NE, class)

    def __init__(self) -> None:
        # Read freely; change only through `_put` and `_drop`, which keep `_by_ne` in step.
        self.profiles: dict[Key, Accumulator] = {}
        # ne_id -> varbind_oid -> class_id -> accumulator: scoring a varbind reads its own classes
        # instead of every accumulator. Scanning them all made each flush quadratic, and a new
        # leader that reloaded thousands of rows held its event loop 2.2 s in every 7.9 (ADR #542).
        self._by_ne: dict[int, dict[str, dict[int, Accumulator]]] = {}
        self.roles: dict[tuple[int, str], str] = {}  # (ne_id, varbind_oid) -> entity|severity|state
        self.cooccur: dict[tuple[int, str, str], _CoOccur] = {}  # (ne, oid_x<oid_y) -> FD evidence

    def set_role(self, ne_id: int, varbind_oid: str, role: str) -> None:
        self.roles[(ne_id, varbind_oid)] = role

    def clear_roles(self, ne_id: int) -> None:
        """Forget an NE's learned roles (entity/severity), keeping the evidence (S11 reset)."""
        for key in [k for k in self.roles if k[0] == ne_id]:
            del self.roles[key]

    def _put(self, key: Key, accum: Accumulator) -> None:
        ne_id, class_id, oid = key
        self.profiles[key] = accum
        self._by_ne.setdefault(ne_id, {}).setdefault(oid, {})[class_id] = accum

    def _drop(self, key: Key) -> None:
        ne_id, class_id, oid = key
        del self.profiles[key]
        oids = self._by_ne[ne_id]
        del oids[oid][class_id]
        if not oids[oid]:
            del oids[oid]
            if not oids:
                del self._by_ne[ne_id]

    def oids(self, ne_id: int) -> list[str]:
        """Every varbind OID tracked on the NE, under any class."""
        return list(self._by_ne.get(ne_id, ()))

    def drop_ne(self, ne_id: int) -> None:
        """Drop all in-memory profiler state for an NE — accumulators, co-occurrence, and
        roles — so identity/severity re-measure from scratch (S11 profile reset)."""
        for oid, classes in list(self._by_ne.get(ne_id, {}).items()):
            for class_id in list(classes):
                self._drop((ne_id, class_id, oid))
        for ckey in [k for k in self.cooccur if k[0] == ne_id]:
            del self.cooccur[ckey]
        self.clear_roles(ne_id)

    # -- observation (engine, in memory, under the batch lock) ---------------------------

    def observe(
        self, ne_id: int, class_id: int, varbinds: list[tuple[str, str]], now: float
    ) -> None:
        present: list[tuple[str, str]] = []  # (oid, value_hash) for FD co-occurrence
        for oid, value in varbinds:
            if oid in _SKIP_OIDS:
                continue
            key = (ne_id, class_id, oid)
            accum = self.profiles.get(key)
            if accum is None:
                self._enforce_varbind_cap(ne_id, class_id)
                accum = Accumulator()
                self._put(key, accum)
            accum.observe(value, now)
            present.append((oid, value_hash(value)))
        self._observe_cooccurrence(ne_id, present)

    def _observe_cooccurrence(self, ne_id: int, present: list[tuple[str, str]]) -> None:
        """Record value-pair co-occurrence for the functional-dependency test (S6)."""
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                (oa, ha), (ob, hb) = present[i], present[j]
                if oa == ob:
                    continue
                key = (ne_id, oa, ob) if oa < ob else (ne_id, ob, oa)
                xh, yh = (ha, hb) if oa < ob else (hb, ha)
                co = self.cooccur.get(key)
                if co is None:
                    if len(self.cooccur) >= MAX_COOCCUR_PAIRS:
                        continue  # bounded: stop tracking new pairs when full
                    co = self.cooccur[key] = _CoOccur()
                co.observe(xh, yh)

    def fd_parent(self, ne_id: int, parent_oid: str, child_oid: str) -> bool:
        """True if child_oid functionally determines parent_oid (each child value maps to one
        parent value) over enough co-observations — i.e. parent_oid contains child_oid (S6)."""
        if parent_oid == child_oid:
            return False
        lo, hi = sorted((parent_oid, child_oid))
        co = self.cooccur.get((ne_id, lo, hi))
        return co is not None and co.determines(child_is_x=child_oid < parent_oid)

    def speaks_severity(self, ne_id: int, varbind_oid: str) -> bool:
        """Are **all** of this varbind's observed values X.733 perceived-severity words?

        If they are, it is a severity column and it is **never** an entity discriminator (v0.21.0,
        II.1c). `critical` is not a piece of equipment.

        ## Why this is needed, measured rather than argued

        On fourteen cut/repair cycles of the shipped lab, `1.3.6.1.2.1.118.1.2.2.1.4` — the RFC
        3877 perceived-severity column — was promoted as the entity discriminator on NE 1 with
        `n_obs=230, n_distinct=2, score=0.659`. It won because it is the **most-observed varbind
        on any NE**: every trap carries it, so it crosses `ENTITY_PROMOTE_OBS` first, and on that
        lab it was the only candidate to cross it at all. It was the lowest-scoring of five
        candidates and it won uncontested.

        The damage is not confined to severity. `Engine._resolve_entity` makes the finest chain
        value the **dedup instance**, so from that moment every alarm on the NE was keyed on its
        severity word: six ONUs' loss of signal collapsed into one alarm row called `major`, and
        the appliance created four entities named `major`, `minor`, `critical` and `cleared`.

        ## Why **all** the values, and not one of them

        A genuine discriminator that happens to take the value `minor` for one entity among two
        hundred is a genuine discriminator with an unfortunate value, and excluding it would be
        this method guessing. A column whose *entire* observed vocabulary is X.733's six words is
        a severity column — that is what those six words are for.

        ## Why this refuses to answer when it cannot see the values

        `display_values` returns `None` when an accumulator exceeded the display cap, which means
        the varbind is too high-cardinality to be a severity field anyway. `False` there is both
        the safe answer and the true one: a field with thousands of values is not the X.733
        vocabulary, and a guard that excluded what it could not see would silently stop the
        profiler promoting anything on a busy NE.
        """
        values = self.display_values(ne_id, varbind_oid)
        if not values:
            return False
        return all(known_oids.severity_rank(value) is not None for value in values)

    def _promotable(self, ne_id: int) -> list[Candidate]:
        """Candidates eligible to be an entity discriminator: floor-passing, and not a severity.

        The one place both promotion decisions and the containment test read their population, so
        a varbind excluded here cannot reach any of them — including as an FD **parent**, which is
        how a coarse two-valued column gets into a chain it could never have led.
        """
        return [
            cand
            for cand in self.candidates(ne_id)
            if cand.meets_floor() and not self.speaks_severity(ne_id, cand.varbind_oid)
        ]

    def _emerging_finer_child(self, ne_id: int, cand: Candidate) -> bool:
        """Is a finer varbind that ``cand`` functionally contains still accumulating evidence?
        If so, promoting ``cand`` now would lock in a coarse parent and lose the child (S6)."""
        for other in self.candidates(ne_id):
            if self.speaks_severity(ne_id, other.varbind_oid):
                continue  # a severity column is never the child a promotion should wait for
            if (
                other.n_distinct > cand.n_distinct
                and other.n_distinct >= ENTITY_MIN_DISTINCT
                and other.n_obs >= FD_MIN_PAIRS
                and other.n_distinct <= ENTITY_MAX_CARD_RATIO * other.n_obs
                and self.fd_parent(ne_id, cand.varbind_oid, other.varbind_oid)
            ):
                return True
        return False

    def promotion_chain(self, ne_id: int) -> list[Candidate] | None:
        """The discriminator chain to promote (coarsest→finest), or None to wait. The finest
        floor-passing candidate is the entity; coarser candidates that functionally contain it
        become its parents (capped at MAX_ENTITY_LEVEL). Deferred while a finer FD-child is still
        emerging, or an unrelated candidate is within the 1.25x margin — an early wrong
        promotion costs trust (§13).

        v0.21.0: the population is `_promotable`, which excludes a varbind whose values are the
        X.733 severity vocabulary. See :meth:`speaks_severity` for the measurement that made that
        necessary."""
        valid = sorted(self._promotable(ne_id), key=lambda c: c.n_distinct)
        if not valid:
            return None
        finest = valid[-1]
        if self._emerging_finer_child(ne_id, finest):
            return None
        chain = [finest]
        for coarser in reversed(valid[:-1]):
            if len(chain) >= MAX_ENTITY_LEVEL:
                break
            if self.fd_parent(ne_id, coarser.varbind_oid, chain[0].varbind_oid):
                chain.insert(0, coarser)
        chain_oids = {c.varbind_oid for c in chain}
        unrelated = [c for c in valid if c.varbind_oid not in chain_oids]
        if unrelated and finest.score < ENTITY_MARGIN * max(c.score for c in unrelated):
            return None  # a genuinely ambiguous, non-contained tie: wait for more evidence
        return chain

    def _enforce_varbind_cap(self, ne_id: int, class_id: int) -> None:
        """MAX_TRACKED_VARBINDS_PER_CLASS with LRU-by-n_obs eviction (§6 profiler DoS)."""
        oids = self._by_ne.get(ne_id, {})
        keys = [(ne_id, class_id, oid) for oid, classes in oids.items() if class_id in classes]
        if len(keys) < MAX_TRACKED_VARBINDS_PER_CLASS:
            return
        self._drop(min(keys, key=lambda k: self.profiles[k].n_obs))

    # -- scoring -------------------------------------------------------------------------

    def _accums_for(self, ne_id: int, varbind_oid: str) -> list[Accumulator]:
        return list(self._by_ne.get(ne_id, {}).get(varbind_oid, {}).values())

    def class_count(self, ne_id: int, varbind_oid: str) -> int:
        """Distinct alarm classes the varbind was seen under (severity is cross-class, S8)."""
        return len(self._by_ne.get(ne_id, {}).get(varbind_oid, ()))

    def display_values(self, ne_id: int, varbind_oid: str) -> dict[str, int] | None:
        """Readable value -> count across classes, or None if any accumulator exceeded the
        display cap (too high-cardinality to be a severity field). Used only by S8."""
        accums = self._accums_for(ne_id, varbind_oid)
        if not accums:
            return None
        merged: dict[str, int] = {}
        for accum in accums:
            if accum.display_capped:
                return None
            for vh, value in accum.display.items():
                merged[value] = merged.get(value, 0) + accum.values.get(vh, 0)
        return merged or None

    def _cross_class_support(self, accums: list[Accumulator]) -> float:
        """Mean pairwise Jaccard of the tracked value sets across classes; 0 if < 2 classes."""
        sets = [set(a.values) for a in accums if a.values]
        if len(sets) < 2:
            return 0.0
        total, pairs = 0.0, 0
        for i in range(len(sets)):
            for j in range(i + 1, len(sets)):
                union = sets[i] | sets[j]
                if union:
                    total += len(sets[i] & sets[j]) / len(union)
                pairs += 1
        return total / pairs if pairs else 0.0

    def score(self, ne_id: int, varbind_oid: str) -> Candidate:
        return self._score(varbind_oid, self._accums_for(ne_id, varbind_oid))

    def _score(self, varbind_oid: str, accums: list[Accumulator]) -> Candidate:
        n_obs = sum(a.n_obs for a in accums)
        n_repeat = sum(a.n_repeat for a in accums)
        n_monotonic = sum(a.n_monotonic for a in accums)
        n_numeric = sum(a.n_numeric for a in accums)
        distinct = len({vh for a in accums for vh in a.values})
        r = n_repeat / n_obs if n_obs else 0.0
        x = self._cross_class_support(accums)
        d = 1.0 - n_monotonic / max(1, n_numeric)
        score = W_R * r + W_X * x + W_D * d
        return Candidate(varbind_oid, r, x, d, score, n_obs, distinct)

    def candidates(self, ne_id: int) -> list[Candidate]:
        """Every varbind seen on the NE, scored, best first (for inspection and promotion)."""
        scored = [self.score(ne_id, oid) for oid in self.oids(ne_id)]
        return sorted(scored, key=lambda c: c.score, reverse=True)

    def best_promotable(self, ne_id: int) -> Candidate | None:
        """The winner if it clears every floor *and* beats the runner-up by ENTITY_MARGIN,
        else None (wait for more evidence). Observe-only in S4; the engine acts on it in S5.

        The winner and the runner-up are both taken from candidates that pass the floor: a
        constant (distinct 1) or a timestamp (unique per trap) scores high but is not a
        competing entity discriminator — the floor gates exist precisely to exclude them, so
        they neither win nor block a genuine discriminator.

        v0.21.0: and neither does a severity column, for the same reason one level up — see
        :meth:`speaks_severity`.
        """
        valid = self._promotable(ne_id)
        if not valid:
            return None
        if len(valid) > 1 and valid[0].score < ENTITY_MARGIN * max(valid[1].score, 1e-9):
            return None
        return valid[0]

    # -- persistence (flushed and pruned by maintenance) ---------------------------------

    def flush_rows(self, now: float) -> list[ProfileRow]:
        """One row per accumulator for the varbind_profile table; the score is the NE-level
        entity-candidate score for the varbind (denormalised across its class rows)."""
        rows: list[ProfileRow] = []
        for ne_id, oids in self._by_ne.items():
            for oid, classes in oids.items():
                score = self._score(oid, list(classes.values())).score
                role = self.roles.get((ne_id, oid))
                for class_id, a in classes.items():
                    counts = (a.n_obs, a.n_repeat, a.n_monotonic, a.n_numeric, a.n_distinct)
                    rows.append((ne_id, class_id, oid, *counts, score, role, a.updated_at))
        return rows

    def prune_stale(self, cutoff: float) -> int:
        """Drop accumulators untouched since ``cutoff`` (maintenance-side, bounds memory)."""
        stale = [k for k, a in self.profiles.items() if a.updated_at < cutoff]
        for key in stale:
            self._drop(key)
        return len(stale)

    def load_rows(self, rows: Iterable[Mapping[str, Any]]) -> None:
        """Restore accumulators' summary counts after a restart. Value sets are rebuilt from
        live traffic (they are not persisted), so X recovers conservatively — a late promotion
        is cheaper than an early wrong one. Ask the store for `per_class` rows per (NE, class),
        the busiest, so a restart keeps the cap that live traffic keeps."""
        for row in rows:
            accum = replace(
                Accumulator(),
                n_obs=int(row["n_obs"]),
                n_repeat=int(row["n_repeat"]),
                n_monotonic=int(row["n_monotonic"]),
                n_numeric=int(row["n_numeric"]),
                updated_at=float(row["updated_at"]),
            )
            self._put((int(row["ne_id"]), int(row["class_id"]), str(row["varbind_oid"])), accum)
