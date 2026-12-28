"""NOC → Routines as tools: how to write one, a draft checked, a run asked for (ADRs #492, #533).

Split from `cases/playbooks.py` at the 400-line guard, on the seam ADR #533 drew: that module
keeps the routines (list, read, write, switch); this one is what an agent does **with** them.

* `GET …/playbooks/guide` — everything a routine may say, built from the validator's own tables,
  and four examples that pass it (`engine/noc/routine_guide.py`): read before writing one.
* `POST …/playbooks/check` — a draft validated as a write would be, the routines it calls
  included, and its contract (inputs, results). Nothing is stored as a routine; ADR #539: the
  tree checked is kept as the caller's draft (`routine_drafts.py`), so the next check sends only
  what changes and the write names the draft.
* `POST …/playbooks/{id}/run` — run one now and read back its result, summary and values: on a
  case (its element is ``{ip}``, its customer's credentials) or with its inputs alone (no case:
  only credentials that are no customer's, or the routine's own customer's). **Nothing is
  applied**: the leaf is advice, and with a case a line on its feed. ``wait: false`` lets it run
  on without the request (ADR #596). One run at a time per case (per caller without one), at
  most :data:`MAX_ON_DEMAND` at once.

The two literal paths are registered before `…/{playbook_id}` (`app.py`), which would otherwise
read `check` and `guide` as ids.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Mapping
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.cases.routine_access import RoutineAccess
from netcorenoc.api.cases.routine_drafts import RoutineDrafts
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.cases import RoutineCheckIn, RoutineRunIn
from netcorenoc.api.noc.noc_gate import require_lead
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import (
    case_ops,
    playbook,
    routine_advice,
    routine_eval,
    routine_guide,
    runbook,
)
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.noc.playbook import PlaybookError
from netcorenoc.engine.noc.routine_walk import base_values
from netcorenoc.engine.plugins import use as plugin_use

#: ADR #492: what is running because somebody asked — a case, or a caller without one — and the
#: most at once, so a burst of asks never becomes a burst of sessions on the customers' devices.
_ON_DEMAND: set[str] = set()
MAX_ON_DEMAND = 8
#: Held here, or the loop may drop a task nobody waits for.
_RUNNING: set[asyncio.Task[dict[str, Any]]] = set()
#: ADR #596: the longest a run nobody waits for may take; a routine's own `timeout_s` is shorter.
MAX_ALONE_S = 1800


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the routine tool routes on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)
    access = RoutineAccess(ctx)
    drafts = RoutineDrafts(ctx, access)

    async def answered(
        request: Request,
        principal: auth.Principal,
        key: str,
        row: Mapping[str, Any],
        walk: Awaitable[dict[str, Any]],
        *,
        sid: int | None,
        invoker: Actor,
        inputs: Mapping[str, str],
        alone: bool,
    ) -> dict[str, Any]:
        """The run to its end: its answer, its row closed and its audit row written — also when
        whoever asked is gone, so a case never shows a run that nothing is running."""
        try:
            report = await walk
            trace = report.pop("trace")
            async with write_txn():
                now = time.time()
                await store.noc_run_end(
                    report["run_id"],
                    now,
                    "advised",
                    json.dumps(trace, separators=(",", ":"))[:60000],
                )
                if alone and invoker.kind == "agent" and sid is not None:
                    await case_ops.wake_holder(store, sid, now)  # it asked, and went on
                await audit_row(
                    request,
                    principal,
                    "noc.playbook.run",
                    "ok",
                    object_type="noc_case" if sid is not None else "noc_playbook",
                    object_id=str(sid if sid is not None else row["id"]),
                    # The same exact identity as each check's `noc.exec` row (the engine's `ref`).
                    actor=invoker.ref,
                    details={
                        "playbook": row["id"],
                        "version": row["version"],
                        "outcome": "advised",
                        "result": report["result"],
                        "inputs": inputs,
                        "steps": len(trace),
                    },
                )
            return report
        finally:
            _ON_DEMAND.discard(key)

    @route.get("/api/noc/playbooks/guide", operation_id="noc_routine_guide")
    async def routine_guide_view(
        request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """How to write a routine: its shape, every action (ping and trace need no credential;
        ssh, snmp_get and reach use the vault's for the host), the values a step saves and
        reports, the tests, the ends, the rules — and four examples that pass the validator: the
        Zayo port check, a ping before SSH, two devices compared, a routine reused as a step.
        Read it before `noc_check_playbook` and `noc_create_playbook`."""
        await require_lead(ctx, request, principal)
        return routine_guide.guide()

    @route.post("/api/noc/playbooks/check", operation_id="noc_check_playbook")
    async def check_playbook(
        body: RoutineCheckIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Check a routine before storing it — the same checks `noc_create_playbook` makes —
        and keep it as your draft (`draft_id`, yours alone, kept a day). Send the tree once as
        `document`; fix it with `draft_id` and a `patch` — a JSON merge patch, only what changes:
        `null` removes a member, an array is replaced whole (`{"steps": {"read": {"next": […]}}}`);
        store it with `noc_create_playbook` and `draft_id`, the tree not sent again. To change a
        routine: `playbook_id` and a `patch`, then `noc_update_playbook` with `draft_id`. Answers
        `valid` and, when it is not, `error`: the path to the first thing wrong
        (`steps.read.do.ssh.command: …`); when it is, its `contract` — the inputs a caller gives
        and the results it may answer — the routines it calls, and `warnings`: what is valid but
        almost surely not meant (a test on an SSH step's `detail`, its status line)."""
        await require_lead(ctx, request, principal)
        draft = await drafts.checked(body, principal)
        kept: dict[str, Any] = {"draft_id": draft.draft_id} if draft.draft_id else {}
        if draft.playbook_id is not None:
            kept["playbook_id"] = draft.playbook_id
        try:
            document = playbook.validate(draft.tree)
        except PlaybookError as exc:
            return {"valid": False, "error": str(exc), **kept}
        if draft.playbook_id is not None and draft.playbook_id in playbook.callees(document):
            return {"valid": False, "error": "a routine may not call itself", **kept}
        try:
            await access.callees_or_400(document, draft.tier, draft.customer_id, principal)
        except HTTPException as exc:
            return {"valid": False, "error": str(exc.detail), **kept}
        return {
            "valid": True,
            **kept,
            "contract": playbook.contract(document),
            "calls": playbook.callees(document),
            # ADR #533: valid, and almost surely not meant — said before it is stored.
            "warnings": routine_guide.lint(document),
        }

    @route.post("/api/noc/playbooks/{playbook_id}/run", operation_id="noc_run_playbook")
    async def run_playbook(
        playbook_id: int,
        body: RoutineRunIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Run a routine now and read its answer (ADRs #492, #533): `result` (a short code),
        `summary`, `recommend`, the `values` it read, and each step's answer.

        Give `situation_id` to run it on a case — `{ip}` is the case's element and the case's
        customer's credentials are used — and/or its `inputs` (its `contract`, from
        `noc_list_playbooks`). ``wait`` false, on a case: it answers at once and runs on; its
        conclusion is a post on the case's feed. Without a case only its own customer's
        credentials, or those that are no customer's, are used. ping and trace need no credential.
        Each check is a line on the case's feed (with a case) and an audit row under the caller.
        **Nothing is applied**:
        the end (resolve, wait, queue, report) is advice you act on. A routine above the
        caller's tier, or another customer's, is refused."""
        await require_lead(ctx, request, principal)
        row = await access.visible(playbook_id, principal)
        if not row["enabled"]:
            raise HTTPException(status_code=409, detail="that routine is switched off")
        sid = body.situation_id
        facts: dict[str, Any] = {}
        customer = row["organization_id"]
        if sid is not None:
            facts = await access.case_facts(sid, principal)
            if facts["case"]["status"] in ("resolved", "closed"):
                raise HTTPException(status_code=409, detail="that case is over")
            if not runbook.applies(row, facts):
                raise HTTPException(
                    status_code=409,
                    detail="that routine does not apply to this case: it is for another "
                    "customer or matches other alarms",
                )
            customer = facts.get("organization_id")
        document = json.loads(row["document"])
        facts = playbook.located(document, facts)
        try:
            inputs = routine_eval.inputs(
                document.get("inputs") or {}, body.inputs, base_values(facts)
            )
        except routine_eval.InputError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        load, customers = await access.loader(principal, customer)
        _top, agent = await access.ceiling(principal)
        invoker = (
            Actor(str(principal.ref), str(agent["name"]), "agent", None)
            if agent
            else Actor(str(principal.ref), principal.actor, "person", principal.role)
        )
        key = f"case:{sid}" if sid is not None else f"caller:{principal.ref}"
        if key in _ON_DEMAND:
            raise HTTPException(
                status_code=409,
                detail="a routine is already running on this case"
                if sid is not None
                else "you are already running a routine; wait for its answer",
            )
        if len(_ON_DEMAND) >= MAX_ON_DEMAND:
            raise HTTPException(
                status_code=429,
                detail=f"{MAX_ON_DEMAND} routines are running already; try again in a minute",
                headers={"Retry-After": "30"},
            )
        _ON_DEMAND.add(key)
        started = False
        try:
            # The run is opened and closed here, each in the transaction helper; the walk between
            # them is the engine's, outside any transaction, since it waits on devices (ADR #462).
            async with write_txn():
                run_id = await store.noc_run_start(
                    int(row["id"]), int(row["version"]), sid, time.time(), invoker.name[:120]
                )
            alone = sid is not None and not body.wait
            running = asyncio.create_task(
                answered(
                    request,
                    principal,
                    key,
                    row,
                    runbook.advise(
                        store,
                        row,
                        sid,
                        run_id,
                        facts,
                        invoker,
                        inputs=inputs,
                        customers=customers,
                        load=load,
                        use=plugin_use.step,
                        lend=ctx.lend,
                        longest_s=MAX_ALONE_S if alone else routine_advice.ON_DEMAND_S,
                    ),
                    sid=sid,
                    invoker=invoker,
                    inputs=inputs,
                    alone=alone,
                )
            )
            started = True
        finally:
            if not started:
                _ON_DEMAND.discard(key)
        _RUNNING.add(running)
        running.add_done_callback(_RUNNING.discard)
        if alone:
            name = {"id": row["id"], "name": row["name"], "version": row["version"]}
            return {"run_id": run_id, "routine": name, "running": True}
        return await asyncio.shield(running)
