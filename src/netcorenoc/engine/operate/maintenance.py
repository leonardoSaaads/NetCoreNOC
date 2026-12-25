"""The periodic work that runs **off** the ingest path.

Entity promotion, severity confirmation, and flushing the profiler's accumulators. All of it
reasons about elapsed time and accumulated evidence rather than about a batch, which is why
`MODULE-ARCHITECTURE.md` §7 lets it leave the `Engine`.

`maintenance()` itself did **not** leave (DECISIONS #90). It acquires ``self.store.lock`` — the
same `asyncio.Lock` object `_commit_batch` takes, because there is only one — and it calls
`_close_situation`, which directive 4 names as must-stay. The methods here run *inside* the lock
`maintenance` already holds and must never take it themselves.

**v0.21.0 splits the maintenance-window sweep out**, to `window_sweep.py`, at the 400-line
guard and on a seam this module's own docstring already draws: everything here reasons about
*accumulated evidence* — how many observations a varbind has, how many alarms have closed — while
the window sweep reasons about *the clock*, which is a different question with a different failure
mode. `MaintenanceMixin` inherits it, so `Engine` is assembled exactly as before.

**`maintenance_loop` DID leave, in v0.9.0 (DECISIONS #121).** It takes no lock and calls no
must-stay method, and as of this release its body is no longer one call to `maintenance()`: it
sequences **two** periodic activities with *different* lock disciplines — the maintenance pass,
which holds `store.lock` throughout, and the challenger's training, which must not. Stating that
distinction is exactly what this module's docstring is for, and `engine.py`'s cohesion exemption
covers the **ingest path's** readability, which a loop that runs between batches is not part of.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from netcorenoc import __version__
from netcorenoc.crosscutting.auditing import audit
from netcorenoc.engine.correlate import severity
from netcorenoc.engine.correlate.varbind_profile import MAX_ENTITIES_PER_NE
from netcorenoc.engine.dataset import census, seal
from netcorenoc.engine.dataset.retention_policy import RETENTION_META_KEY, RetentionPolicy
from netcorenoc.engine.model import search_job
from netcorenoc.engine.operate import league_loop, pruning
from netcorenoc.engine.operate.window_sweep import WindowSweepMixin

log = logging.getLogger("netcorenoc")

MAINT_INTERVAL_S = 5.0
# Train once every this many ticks: the fit reads the whole labelled corpus and passes over it, for
# a quantity that moves when an operator clicks (minutes or hours apart). Half a period after the
# league's judge (ADR #558), so the two never take the leader's CPU on the same tick.
TRAIN_EVERY_TICKS = 60

# The pre-registration that authorises cutting the seal, recorded ON the seal row so a later reader
# can tell WHICH ratified plan it was cut under — and required again before it may ever be read
# (`PREREGISTRATION-0.10.0.md` §4.3(3)). Pinned here rather than read from the file at runtime: the
# appliance must not depend on `docs/` being installed, and a hash read from a file the operator can
# edit would authorise whatever that file happened to say.
PLAN_SHA256 = "c03aef0181554c0c71482e57d03677f25964c3a5ac20a7bf1b1d74bff1ba1e01"


class MaintenanceMixin(WindowSweepMixin):
    async def maintenance_loop(self, retention_provider: Callable[[], float]) -> None:
        """The slow loop: the maintenance pass, then — **off the lock** — the challenger's training.

        The ordering is the whole design (DECISIONS #118). Phase 0 measured that
        `Engine.maintenance` is a single `async with self.store.lock` block with zero statements
        after it, so **there was no point in the periodic path that ran outside the lock**. This is
        that point: `maintenance()` has returned and released the lock before `shadow.train` is
        called, and `train` takes the lock only to read its rows and, separately, to write its
        result. The fit itself holds nothing and yields to the event loop between iterations.

        Training failure degrades training. `Shadow.train` catches everything and records it as an
        operator warning, exactly as a capture failure does, so a bad fit can never stop the
        maintenance pass behind it or the ingestion behind that.
        """
        tick, pruner = 0, pruning.Pruner()
        while True:
            await asyncio.sleep(MAINT_INTERVAL_S)
            tick += 1
            await self.maintenance(time.time(), retention_provider(), tick)
            if tick % pruning.PRUNE_EVERY_TICKS == 0:  # ADR #545: after the pass, a batch at a time
                await pruner.run(self.store, time.time(), retention_provider() * 86400.0)
            # v0.16.2: **after** the sweep, so this counts what the sweep could not resolve rather
            # than what it was about to. See `_observe_idle_active`.
            await self._observe_idle_active(time.time())
            await self._model_ops(time.time())
            # v0.27.0 (ADR #423): the slow loop's judge — on the first tick, so a fresh appliance
            # records the champion it started with, and every `JUDGE_EVERY_TICKS` after that.
            if tick == 1 or tick % league_loop.JUDGE_EVERY_TICKS == 0:
                try:
                    await league_loop.judge_step(self, time.time())  # type: ignore[arg-type]
                except Exception:  # the slow loop's failure never reaches the fast loop
                    log.exception("the league judge step failed; the champion stays")
            if self.shadow.enabled and tick % TRAIN_EVERY_TICKS == TRAIN_EVERY_TICKS // 2:
                await self.shadow.train(self.store, time.time(), self.store.lock)
                await self._seal_once(time.time())

    @property
    def search_runner(self) -> search_job.AnyRunner:
        """The search's one slot, made on first use (ADR #413; a Kubernetes Job's, ADR #558)."""
        runner: search_job.AnyRunner | None = self.__dict__.get("_search_runner")
        if runner is None:
            runner = search_job.runner_for()
            self.__dict__["_search_runner"] = runner
        return runner

    async def _model_ops(self, now: float) -> None:
        """Autonomy's sweep and the search's tick (v0.26.0) — each its own short transaction.

        After the maintenance pass and outside it, for `_observe_idle_active`'s reason: the pass is
        one `async with self.store.lock` block, and these take the lock only for their own reads
        and writes. **A failure in either rolls back its own transaction and is logged**; it never
        reaches the next step or the ingest path, the discipline capture and shadow already keep.
        """
        from netcorenoc.engine.operate import autonomy

        engine: Any = self  # the mixin is only ever an `Engine`; the two steps take one

        async def sweep() -> None:
            await autonomy.sweep(engine, now)

        async def search() -> None:
            await self.search_runner.tick(engine, now)

        for name, step in (("autonomy", sweep), ("search", search)):
            async with self.store.lock:
                try:
                    await step()
                    await self.store.commit()
                except Exception:
                    await self.store.rollback()
                    log.exception("%s step failed; ingestion is unaffected", name)

    async def _observe_idle_active(self, now: float) -> None:
        """Count the situations the sweep just refused to resolve (v0.16.2, DECISIONS #275).

        A situation that is live, that nobody has touched for `IDLE_CLOSE_S`, and that still holds
        an **active** alarm. Until this release the sweep resolved exactly this population, which
        removed a burning incident from every live view and — because a repeating trap increments
        an existing alarm rather than raising a new one — from every view it could ever return to.
        The sweep now leaves them alone, and leaving them alone silently would be the same defect
        with a smaller radius: an operator would still not be told.

        **Here rather than in `maintenance()`** for prime directive 4's reason: `engine.py` carries
        *"ingestion is sacred"* and its bytes are pinned by `TRAP_PATH_HASHES`. `maintenance_loop`
        left that file in v0.9.0 (DECISIONS #121) and already runs at the one point in the periodic
        path that is outside the lock, which is where a second lock acquisition belongs.

        Recorded as a **count**, not a list: the warning names how many and the console names which,
        and both read `store.idle_active_situations` — one expression, so the two cannot disagree.

        **The import is function-local and that is not a style choice.** `IDLE_CLOSE_S` is defined
        at `engine.py:67`, *after* the line that imports this module, so a module-level import here
        raises `ImportError` on a cold start rather than at review time. Moving the constant would
        edit the pinned file. The threshold is read from the one place that defines it, at the one
        moment it can be.
        """
        from netcorenoc.engine.operate.engine import IDLE_CLOSE_S

        async with self.store.lock:
            self._idle_active_count = len(
                await self.store.idle_active_situations(now - IDLE_CLOSE_S)
            )

    def entity_cap_warnings(self) -> list[str]:
        """Persistent operator warnings for NEs that hit MAX_ENTITIES_PER_NE (§6). Beside the other
        warning the sweep composes; moved out of `engine.py` at its cohesion ceiling (ADR #447)."""
        return [
            f"NE {ne_id} reached the {MAX_ENTITIES_PER_NE}-entity cap; further entities are "
            "attributed to the NE. A forged per-trap identifier can cause this."
            for ne_id in sorted(self._entity_cap_hit)
        ]

    def stale_situation_warnings(self) -> list[str]:
        """The operator warning, through the channel that already carries seven others.

        *"Nobody has touched this in an hour and an alarm is still on"* is the most actionable
        sentence this appliance can produce, and `runner.py` composes it into the same list that
        carries *"the trap allowlist is empty"* to `/api/stats`. Building a second mechanism for
        the most important message would be an argument against the first one.

        Silent at zero, which is the ordinary state: a warning list that always holds an entry is a
        warning list nobody reads.
        """
        n = self._idle_active_count
        if not n:
            return []
        subject = "1 situation" if n == 1 else f"{n} situations"
        # Written as two whole sentences rather than assembled from inflected fragments. The first
        # attempt read "1 situation … They are still open", which is the kind of seam an operator
        # notices and a test does not.
        rest = (
            "It is still open and is marked stale in the console; the idle sweep will not resolve "
            "it while an alarm is on."
            if n == 1
            else "They are still open and are marked stale in the console; the idle sweep will "
            "not resolve them while an alarm is on."
        )
        verb = "holds" if n == 1 else "hold"
        return [
            f"{subject} nobody has touched for over an hour still {verb} an active alarm. {rest}"
        ]

    async def _seal_once(self, now: float) -> None:
        """Cut the sealed holdout, once, ever. **Off the batch lock, and it cannot fail upward.**

        v0.10.0, Workstream 2. The seal is a set of incidents reserved for a decision no release in
        this version is permitted to make, and it is constructed here rather than by a command
        because it must exist from the moment there is a corpus to cut — `reserving later is
        impossible; spending later is always possible`.

        **A second call is not a special case that needs handling; it is the normal steady state.**
        This runs on every training tick for the life of the appliance, and every call after the
        first returns at `seal_row()`; were it to get past that, `holdout_seal.singleton`'s UNIQUE
        constraint would refuse it.

        Any other failure degrades **sealing** and nothing else: it is counted as a shadow-mode
        error, surfaced as an operator warning, and the maintenance pass and the ingestion behind it
        are untouched. A holdout is evidence discipline, not a correlator, and it may never be the
        reason a trap is dropped.
        """
        try:
            async with self.store.lock:
                try:
                    if await self.store.seal_row() is not None:
                        return
                    first_label_at = await census.first_label_per_incident(self.store)
                    if not first_label_at:
                        return  # nothing labelled yet; there is no corpus to cut
                    await seal.construct(
                        self.store,
                        release=__version__,
                        plan_sha256=PLAN_SHA256,
                        now=now,
                        first_label_at=first_label_at,
                    )
                    await self.store.commit()
                except Exception:
                    # PostgreSQL aborts the transaction on a failed statement: undone here, under
                    # the lock, so the next holder starts clean (ADR #452).
                    await self.store.rollback()
                    raise
        except Exception as exc:
            self.shadow._degrade(exc)

    async def _capture_run(self, now: float) -> None:
        """Open or refresh the feedback-dataset capture run (v0.8.0).

        Here rather than in `engine.py` for the same reason everything else in this file is: it
        reasons about *elapsed configuration*, not about a batch. It marshals the engine's current
        scorer and retention state into `netcorenoc.capture`, which owns every decision — this is a
        call site, and `engine.py`'s COHESION_EXEMPT entry covers the ingest reasoning, not code
        that merely lands nearby.

        Called from `Engine.start` and from the top of each `maintenance` pass, alongside
        `load_scorer_config`: a capture run records the constants a period of capture shares, so a
        retune that changed the scorer must not have its pair rows attributed to the configuration
        it replaced.
        """
        await self._load_retention()
        await self.capture.open_run(
            self.store,
            now=now,
            scorer_config_id=self.scorer_config_id,
            scorer_params_hash=str(self._loaded_key[1]) if self._loaded_key else None,
            learner=self.learner,
            retention=self.retention,
        )

    async def _load_retention(self) -> None:
        """Adopt the persisted retention policy, or fall back to the shipped default and warn.

        **Why here.** `_capture_run` is the documented configuration reload point — it already runs
        at `Engine.start` and at the top of every maintenance pass, and a capture run is re-opened
        when the retention policy moves. Reading the stored policy at exactly that point means a
        restart adopts it (which is the defect: v0.8.0 answered `"saved"` and silently reverted to
        the shipped defaults on the next boot) *and* that a change written by one process is picked
        up by another, with the resulting pair rows correctly attributed to the new policy.

        **The fail-safe.** Absent is the ordinary zero-config case and is silent. Unusable —
        malformed JSON, a missing or wrong-typed field, or a stored ordering violation — keeps the
        **shipped default** and raises a persistent operator warning. Never a partial
        reconstruction: a policy that cannot be parsed must not become a policy that deletes more
        than the default would (DECISIONS #111).

        The warning goes to `store.integrity_warnings` — the channel for *durable state that is
        damaged*, which an unreadable `meta` row is — so it reaches `/api/stats` through the wiring
        `runner.py` already has, and the engine needs no new field. Added once and removed again
        when a valid policy is stored, so a maintenance pass every five seconds cannot accumulate
        copies and a fixed policy does not leave a stale complaint behind.
        """
        raw = await self.store.get_meta(RETENTION_META_KEY)
        if raw is None:
            return
        warning = (
            f"The stored feedback-dataset retention policy ({RETENTION_META_KEY}) could not be "
            "read and was ignored; the shipped defaults are in effect. Re-apply it through "
            "POST /api/dataset/retention."
        )
        stored = RetentionPolicy.from_json(raw)
        if stored is None:
            if warning not in self.store.integrity_warnings:
                self.store.integrity_warnings.append(warning)
            return
        if warning in self.store.integrity_warnings:
            self.store.integrity_warnings.remove(warning)
        self.retention = stored

    async def _promotion_sweep(self, now: float) -> None:
        """Once per maintenance pass, try to subdivide NEs that saw traffic and have no
        discriminator yet, confirm a severity field for those without one, and audit any that
        just breached the entity cap."""
        active = sorted(self._active_nes)
        self._active_nes.clear()
        for ne_id in active:
            if ne_id not in self.ne_discriminator:
                await self._maybe_promote(ne_id, now)
            if ne_id not in self.ne_severity:
                await self._maybe_confirm_severity(ne_id, now)
        for ne_id in sorted(self._entity_cap_hit - self._cap_audited):
            self._cap_audited.add(ne_id)
            await audit.write_event(
                self.store,
                ts=now,
                actor="system",
                role=None,
                source_ip=None,
                action="entity.promote",
                outcome="denied",
                object_type="ne",
                object_id=str(ne_id),
                details={"reason": "max_entities_per_ne", "cap": MAX_ENTITIES_PER_NE},
            )

    async def _maybe_promote(self, ne_id: int, now: float) -> None:
        # promotion_chain returns the coarsest->finest FD chain to promote, deferring while a
        # finer child is still emerging or an unrelated candidate is within the margin (S6).
        chain = self.profiler.promotion_chain(ne_id)
        if not chain:
            return
        self.ne_discriminator[ne_id] = [(c.varbind_oid, c.score) for c in chain]
        for candidate in chain:
            self.profiler.set_role(ne_id, candidate.varbind_oid, "entity")
        self._ne_entity_keys[ne_id] = set(await self.store.entity_keys_for_ne(ne_id))
        await self.store.del_meta(f"entity_reset:{ne_id}")  # a fresh decision clears the reset
        await audit.write_event(
            self.store,
            ts=now,
            actor="system",
            role=None,
            source_ip=None,
            action="entity.promote",
            outcome="ok",
            object_type="ne",
            object_id=str(ne_id),
            details={
                "chain": [c.varbind_oid for c in chain],
                "score": round(chain[-1].score, 4),
                "n_obs": chain[-1].n_obs,
                "n_distinct": chain[-1].n_distinct,
                "levels": len(chain),
            },
        )

    async def _maybe_confirm_severity(self, ne_id: int, now: float) -> None:
        """Confirm a severity varbind when it is both severity-shaped (the profiler: a small
        ordinal cross-class field, not the identifier) and ordinal against observed alarm
        lifetimes (the store). Forward-only: new alarms gain a severity, history is untouched;
        a field that cannot be validated stays unknown (S8, §5.3)."""
        entity_oids = {oid for oid, _ in self.ne_discriminator.get(ne_id, [])}
        cand = severity.severity_candidate(self.profiler, ne_id, entity_oids)
        if cand is None:
            return
        samples = await self.store.closed_alarm_varbind_lifetimes(ne_id, cand.varbind_oid)
        if not severity.confirm_ordinality(cand, samples):
            return
        self.ne_severity[ne_id] = cand.varbind_oid
        self.profiler.set_role(ne_id, cand.varbind_oid, "severity")
        await audit.write_event(
            self.store,
            ts=now,
            actor="system",
            role=None,
            source_ip=None,
            action="severity.confirm",
            outcome="ok",
            object_type="ne",
            object_id=str(ne_id),
            details={
                "varbind_oid": cand.varbind_oid,
                "kind": cand.kind,
                "values": sorted(cand.ranks),
                "n_obs": cand.n_obs,
                "n_classes": cand.n_classes,
            },
        )

    async def _flush_profiler(self, now: float) -> None:
        rows = self.profiler.flush_rows(now)
        if rows:
            await self.store.upsert_varbind_profiles(rows)
        await self._memory_sweep(now)

    async def _memory_sweep(self, now: float) -> None:
        """Persist the episode memory and bound the correlator's three memories (v0.26.0).

        Beside the profiler flush because it is the same kind of work — learned state leaving
        memory for the store on the maintenance cadence, never per trap — and because
        `engine.py`'s sweep already calls that helper, so the engine gains no line for it.
        """
        prune = now - self._memory_pruned_at >= 60.0
        for lane in self.lanes:  # ADR #495: each broker's memories are its own
            correlator = lane.correlator
            await self.store.upsert_episodes(correlator.episodes.flush(), lane.broker_id)
            correlator.grouper.prune(set(self.members))
            if prune:
                correlator.prune(now)
        self.upkeep.retain(self.members)  # the root samples of situations no longer open (#448)
        if prune:
            self._memory_pruned_at = now
            await self.store.prune_episodes(now - 365 * 86400.0)
