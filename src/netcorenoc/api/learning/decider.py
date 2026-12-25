"""What decides links, how autonomous it is, and how it is judged — v0.26.0's HTTP surface.

Five groups, one module, because the console's two redesigned screens read them together:

* ``/api/decider`` — which family decides (shipped model, site-adapted model, additive formula),
  the shipped model's provenance, and the history of switches. Switching is admin-only and needs a
  reason; switching to a **site** model re-derives its judgement on the server, and only a
  `BETTER` verdict is accepted — the request can name a mode, never assert a verdict.
* ``/api/autonomy`` — status and settings (every role reads the status: the top bar shows it on
  every screen), admin-only settings, and ``/api/autonomy/stop``, **the kill switch**, which an
  editor may press: stopping autonomy is cheap to grant, starting it is not.
* ``/api/situations/{sid}/severity`` — an operator's severity for a situation, scoped like every
  other gesture on one.
* ``/api/search`` — start, stop and read the in-product hyperparameter search.
* ``/api/judge`` — the Judge screen's data: the shipped model's measured numbers (**generated
  data**), this site's search runs and verdicts (**site data**), and the live monitor. Each block
  names its dataset, so the console can never put the two claims on one unlabelled axis.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core import broker_view
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.learning.league_view import brief_block, decider_payload, finite, member_block
from netcorenoc.api.learning.shipped_view import search_blocked
from netcorenoc.api.models import AutonomyIn, DeciderIn, SearchIn, SituationSeverityIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.model import site, site_labels, site_search
from netcorenoc.engine.operate import autonomy, autonomy_view

__all__ = ["register"]


def register(app: FastAPI, ctx: AppContext) -> None:
    store, engine, security, guarded = ctx.store, ctx.engine, ctx.security, ctx.guarded
    audit_row, write_txn, scope_for = ctx.perimeter.audit_row, ctx.write_txn, ctx.scope_for
    situation_in_scope = ctx.perimeter.situation_in_scope
    audit_scope_denial = ctx.perimeter.audit_scope_denial
    route = DeclaredRoutes(app)

    # -- the decider -------------------------------------------------------------------------

    async def _broker(broker_id: int, principal: auth.Principal | None = None) -> None:
        """A 404 for a broker that does not exist — or, when ``principal`` is given, for one this
        person cannot see: one customer's models, judge and autonomy are not another's to read."""
        if principal is not None:
            await broker_view.require_broker(store, await scope_for(principal), broker_id)
            return
        async with store.reading():
            if await store.broker(broker_id) is None:
                raise HTTPException(404, "no such broker")

    @route.get("/api/decider")
    async def get_decider(
        broker_id: int = 1, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Who decides links now **in one broker** (ADR #495): its judge's champion, the order it
        was chosen from, the pin, and every switch. `viewer+`, scoped by broker: a broker the
        caller cannot see is the 404 of one that does not exist."""
        await _broker(broker_id, principal)
        async with store.reading():
            history = await store.decider_history(20, broker_id)
            pinned = await store.decider_pin(broker_id)
            decisions = await store.league_decisions(10, broker_id)
        lane = engine.lanes.of(broker_id)
        return {
            **decider_payload(lane, pinned),
            "broker_id": broker_id,
            "history": history,
            "decisions": decisions,
        }

    @route.post("/api/decider")
    async def set_decider(
        body: DeciderIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Pin one member of the league, or hand the choice back to the judge. Admin
        (`decider.write`); effective at the next reload. The formula and the site mode are retired
        as deciders (ADR #425) and are refused with the reason."""
        if body.mode != "shipped":
            raise HTTPException(
                409,
                f"the {body.mode!r} mode is retired: the league's judge chooses among the models, "
                "and an admin may pin one of them",
            )
        await _broker(body.broker_id)
        members = engine.lanes.of(body.broker_id).league_members
        if body.pin is not None and (members is None or members.by_ref(body.pin) is None):
            raise HTTPException(409, f"{body.pin} is not a member of this appliance's league")
        now = time.time()
        async with write_txn():
            await store.set_decider_pin(body.pin, principal.actor, now, body.reason, body.broker_id)
            await audit_row(
                request,
                principal,
                "decider.set",
                "ok",
                object_type="decider",
                object_id=body.pin or "judge",
                details={"pin": body.pin, "reason": body.reason, "broker_id": body.broker_id},
            )
        return {
            "pin": body.pin,
            "effective": "at the next maintenance pass, within seconds",
        }

    # -- autonomy ----------------------------------------------------------------------------

    @route.get("/api/autonomy")
    async def get_autonomy(
        broker_id: int | None = None, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """A broker's autonomy — status, settings, history (ADR #514) — or, with no broker, every
        broker's at a glance for the top bar. `viewer+`, scoped by broker: the glance covers the
        brokers the caller sees, and one they cannot see is a 404."""
        scope = await scope_for(principal)
        if broker_id is None:
            visible = await broker_view.visible_brokers(store, scope)
            async with store.reading():
                return await autonomy_view.overall(store, visible)
        await broker_view.require_broker(store, scope, broker_id)
        async with store.reading():
            state = await autonomy_view.status(engine, broker_id)
            settings = autonomy.Settings.from_row(await store.autonomy_setting(broker_id))
            history = await store.autonomy_history(10, broker_id)
        return {**state, "settings": settings.values(), "history": history}

    @route.get("/api/autonomy/decisions", dependencies=guarded)
    async def autonomy_decisions(broker_id: int | None = None) -> dict[str, Any]:
        """Every recent autonomous act with its explanation and verdict — one broker's when
        named. Admin (it names situations across every scope)."""
        async with store.reading():
            rows = await store.autonomy_decisions(limit=100, broker_id=broker_id)
        return {"decisions": rows}

    @route.post("/api/autonomy")
    async def set_autonomy(
        body: AutonomyIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Switch a broker's grades on or off and set its self-suspension trigger. Admin."""
        now = time.time()
        await _broker(body.broker_id)
        values = body.model_dump(exclude={"reason", "broker_id"})
        values = {k: (int(v) if isinstance(v, bool) else v) for k, v in values.items()}
        async with write_txn():
            new_id = await store.set_autonomy(
                values, principal.actor, now, body.reason, body.broker_id
            )
            await audit_row(
                request,
                principal,
                "autonomy.set",
                "ok",
                object_type="autonomy",
                object_id=str(new_id),
                details={**values, "reason": body.reason, "broker_id": body.broker_id},
            )
        return {"id": new_id, "broker_id": body.broker_id, **values}

    @route.post("/api/autonomy/stop")
    async def stop_autonomy(
        request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """**The kill switch.** Every grade off in every broker the caller sees, now, attributed.
        Editor+ (`autonomy.stop`). Idempotent: a broker where nothing is on gets no new row.

        ADR #522: a person limited to some customers stops autonomy in their brokers — not in
        another customer's network, whose brokers they are not even told of."""
        now = time.time()
        stopped: list[int] = []
        visible = await broker_view.visible_brokers(store, await scope_for(principal))
        async with write_txn():
            for broker in await store.brokers():
                broker_id = int(broker["id"])
                if visible is not None and broker_id not in visible:
                    continue
                current = autonomy.Settings.from_row(await store.autonomy_setting(broker_id))
                if not current.enabled:
                    continue
                off = current.values(grouping=0, naming=0, closing=0, severity=0)
                await store.set_autonomy(
                    off, principal.actor, now, "stopped from the console", broker_id
                )
                stopped.append(broker_id)
            if stopped:
                await audit_row(
                    request,
                    principal,
                    "autonomy.stop",
                    "ok",
                    object_type="autonomy",
                    object_id=None,
                    details={"brokers": stopped},
                )
        return {"stopped": stopped, "active": False}

    @route.post("/api/situations/{sid}/severity")
    async def situation_severity(
        sid: int,
        body: SituationSeverityIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, str]:
        """An operator's severity for a situation. Scoped: out of scope and absent are one 404."""
        scope = await scope_for(principal)
        if not await situation_in_scope(sid, scope):
            await audit_scope_denial(
                request, principal, "situation.severity", "situation", str(sid)
            )
            raise HTTPException(404, "no such situation")
        async with write_txn():
            await store.set_situation_severity(sid, body.severity, principal.actor)
            await audit_row(
                request,
                principal,
                "situation.severity",
                "ok",
                object_type="situation",
                object_id=str(sid),
                details={"severity": body.severity},
            )
        return {"severity": body.severity}

    # -- the search --------------------------------------------------------------------------

    @route.get("/api/search")
    async def get_search(
        broker_id: int | None = None, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Recent searches and every trial of the newest. `viewer+`. ``blocked`` is why a search
        cannot start on this build (no shipped model to adapt, #422), else ``None``. `broker_id`
        keeps one broker's (ADR #495); a person limited to brokers names one of theirs, and one
        they cannot see is a 404 — as is naming none, which would be every broker's runs."""
        scope = await scope_for(principal)
        if broker_id is not None:
            await broker_view.require_broker(store, scope, broker_id)
        elif not scope.unrestricted:
            raise HTTPException(404, "no such broker")
        async with store.reading():
            runs = await store.search_runs(10, broker_id)
            trials = await store.search_trials(int(runs[0]["id"])) if runs else []
        return {
            "runs": runs,
            "trials": trials,
            "busy": engine.search_runner.busy,
            "blocked": search_blocked(),
            "defaults": {
                "trials": site_search.DEFAULT_BUDGET.trials,
                "max_rounds": site_search.DEFAULT_BUDGET.max_rounds,
                "minutes": int(site_search.DEFAULT_BUDGET.seconds // 60),
            },
        }

    @route.post("/api/search")
    async def start_search(
        body: SearchIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Start a search. Admin (`search.write`). One at a time: a second is a 409. A search
        adapts the shipped model, so a build that carries none refuses here, with the reason, rather
        than accepting a run the runner would refuse a tick later (#422)."""
        now = time.time()
        blocked = search_blocked()
        if blocked is not None:
            raise HTTPException(409, blocked)
        await _broker(body.broker_id)
        async with write_txn():
            runs = await store.search_runs(1)
            if runs and runs[0]["status"] == "running":
                raise HTTPException(409, "a search is already running; stop it first")
            budget = {
                "trials": body.trials,
                "max_rounds": body.max_rounds,
                "min_rounds": max(10, body.max_rounds // 9),
                "eta": 3,
                "seconds": float(body.minutes * 60),
            }
            run_id = await store.open_search_run(
                by=principal.actor, seed=body.seed, budget=budget, at=now, broker_id=body.broker_id
            )
            await audit_row(
                request,
                principal,
                "search.start",
                "ok",
                object_type="search_run",
                object_id=str(run_id),
                details={**budget, "broker_id": body.broker_id},
            )
        return {"run_id": run_id, "status": "running", "broker_id": body.broker_id}

    @route.post("/api/search/stop")
    async def stop_search(
        request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Stop the running search. Admin. The worker stops at its next round."""
        now = time.time()
        async with write_txn():
            runs = await store.search_runs(1)
            if not runs or runs[0]["status"] != "running":
                raise HTTPException(409, "no search is running")
            run_id = int(runs[0]["id"])
            await store.finish_search_run(run_id, "stopped", now, f"stopped by {principal.actor}")
            await audit_row(
                request,
                principal,
                "search.stop",
                "ok",
                object_type="search_run",
                object_id=str(run_id),
                details={},
            )
        return {"run_id": run_id, "status": "stopped"}

    # -- the judge ---------------------------------------------------------------------------

    @route.get("/api/judge")
    async def get_judge(
        brief: bool = False, broker_id: int = 1, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """The Judge screen: every member's measurements (**generated**), the slow loop's paired
        comparisons on this site's labels (**site**), and the two loops' counters (**live**).

        ``brief`` (v0.29.0) is the Overview's form: who decides, each member's ROC and the live
        shadow — a few KiB and no read of the site's labels, against ~240 KiB for the full body.

        **One broker's** (ADR #495): its judge ranks the league on that network's labels alone,
        and a broker the caller cannot see is the 404 of one that does not exist.
        """
        scope = await scope_for(principal)
        await broker_view.require_broker(store, scope, broker_id)
        lane = engine.lanes.of(broker_id)
        if brief:
            async with store.reading():
                pinned_ref = await store.decider_pin(broker_id)
            league_members = lane.league_members
            return {
                **decider_payload(lane, pinned_ref),
                "broker_id": broker_id,
                "models": []
                if league_members is None
                else [brief_block(m) for m in league_members.members],
                "shadow": finite(lane.league_shadow.snapshot()),
            }
        async with store.reading():
            runs = await store.search_runs(10, broker_id)
            trials = await store.search_trials(int(runs[0]["id"])) if runs else []
            pairs = await site_labels.label_pairs(store, broker_id)
            features = await store.pair_features([int(p["pair_id"]) for p in pairs])
            pinned = await store.decider_pin(broker_id)
            decisions = await store.league_decisions(20, broker_id)
            # Appliance-wide counters (every broker's proposals, every correlator's activations):
            # an unrestricted reader's alone — they are other customers' volume (F32).
            proposals = await store.proposal_stats() if scope.unrestricted else {}
        rows = site.rows_from(pairs, features)
        _train, test = site.split_by_time(rows)
        members = lane.league_members
        latency = lane.latency_us
        return {
            **decider_payload(lane, pinned),
            "broker_id": broker_id,
            "models": []
            if members is None
            else [member_block(m, latency.get(m.ref)) for m in members.members],
            "judgement": finite(lane.league_view),
            "decisions": decisions,
            "site": finite(
                {
                    "dataset": "site",
                    "evidence": site.evidence(rows, test),
                    "proposals": proposals,
                    "runs": runs,
                    "trials": trials,
                    "labelled_pairs_without_features": len(pairs)
                    - sum(1 for p in pairs if int(p["pair_id"]) in features),
                }
            ),
            "shadow": finite(lane.league_shadow.snapshot()),
            "live": {"dataset": "live", **engine.monitor.snapshot()}
            if scope.unrestricted
            else None,
        }
