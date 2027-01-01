"""NOC → Routines (formerly Playbooks): the troubleshooting trees, and how each has run (ADR #463).

**ADR #492: a routine is a customer's and a tier's.** It may be for one customer (it runs only on
that customer's cases, and is chosen before a routine for every customer) and has a tier: the
least tier of agent that may see it, run it and write one like it. A person who reads routines is a
lead (below); an agent reads only those at or below its own tier, and a routine above it answers
404 as one that does not exist. **An agent runs a routine on demand** (`…/{id}/run`, with the
guide and a draft's check in `routine_tools.py`, ADR #533): its read-only checks run and the
conclusion it reaches is handed back — never applied — so a provider's troubleshooting is one call
instead of a session of commands typed one by one.

**Reading, writing and switching one on are a lead's** (ADRs #465, #470): `playbooks.read` or
`playbooks.write` and, on top, `noc_gate.is_lead` — an admin, an editor an admin named a lead, or
an agent (the grant that lets a token use credentials, which is what a playbook does). Switching
one off is a kill switch, so anyone with `playbooks.write` may. **It is active as soon as it is
stored** (the owner's choice), and that is safe because of what a playbook can say: read-only
commands only, checked when it is stored and again when it runs (`engine/noc/commands.py`), four
fixed tests on what came back, and three ways to end.

Every write is a `noc.playbook.*` audit row; every run is a `noc.playbook.run` row and a trace.
"""

from __future__ import annotations

import json
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.cases.routine_access import (
    NO_SUCH,
    RoutineAccess,
    routine_view,
    works_on,
)
from netcorenoc.api.cases.routine_drafts import RoutineDrafts
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.cases import PlaybookEnabledIn, PlaybookIn
from netcorenoc.api.noc.noc_gate import is_lead, require_lead
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import cases, executor, playbook, routine_guide, runbook
from netcorenoc.engine.noc.playbook import PlaybookError

NOT_AUTHOR = (
    "a playbook acts with the credentials agents may use: it is written, or switched on, by an "
    "agent the NOC hired, an admin, or an editor an admin named a NOC lead"
)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the playbook routes on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)
    access = RoutineAccess(ctx)
    drafts = RoutineDrafts(ctx, access)
    ceiling, visible, case_facts = access.ceiling, access.visible, access.case_facts
    reaches, readable = RoutineAccess.reaches, RoutineAccess.readable

    async def require_author(request: Request, principal: auth.Principal) -> None:
        if not await is_lead(ctx, request, principal):
            raise HTTPException(status_code=403, detail=NOT_AUTHOR)

    def checked(document: Any) -> dict[str, Any]:
        try:
            return playbook.validate(document)
        except PlaybookError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    async def owner_or_400(body: PlaybookIn, principal: auth.Principal) -> None:
        """The customer must be one, and an agent writes only at or below its own tier."""
        if body.customer_id is not None:
            async with store.reading():
                customer = await store.noc_customer(body.customer_id)
            if customer is None:
                raise HTTPException(status_code=400, detail="customer_id: no such customer")
        if not (await ctx.scope_for(principal)).allows_org(body.customer_id):
            # ADR #499: a scoped author writes for its own customers, never a shared routine.
            raise HTTPException(status_code=400, detail="customer_id: not a customer you serve")
        top, _agent = await ceiling(principal)
        if body.tier > top:
            raise HTTPException(
                status_code=403,
                detail=f"a tier-{top} agent writes routines of tier {top} or below",
            )

    @route.get("/api/noc/playbooks", operation_id="noc_list_playbooks")
    async def list_playbooks(
        request: Request,
        customer_id: int | None = None,
        situation_id: int | None = None,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Every routine the caller may see: its customer, tier, match, state and runs. With
        `customer_id`, that customer's and every customer's; with `situation_id`, only the enabled
        ones that apply to that case, each with the element and interface it `works_on` — the
        question an agent asks before it acts."""
        await require_lead(ctx, request, principal)
        top, _agent = await ceiling(principal)
        facts = await case_facts(situation_id, principal) if situation_id is not None else None
        scope = await ctx.scope_for(principal)
        async with store.reading():
            rows = [
                r
                for r in await store.noc_playbooks()
                if int(r["tier"]) <= top and reaches(r, scope)
            ]
            customers = await store.noc_customers(None if scope.unrestricted else scope.orgs)
        if customer_id is not None:
            rows = [r for r in rows if r["organization_id"] in (None, customer_id)]
        if facts is not None:
            rows = [r for r in rows if r["enabled"] and runbook.applies(r, facts)]
        return {
            "playbooks": [{**routine_view(r), **works_on(r, facts)} for r in rows],
            # ADR #492: whom a routine may be for, and the tiers it may have.
            "customers": [{"id": c["id"], "name": c["name"]} for c in customers],
            "tiers": [t for t in (1, 2, 3, 4) if t <= top],
            "actions": list(playbook.ACTIONS),
            "input_types": list(playbook.INPUT_TYPES),
            "ends": list(playbook.ENDS),
            # What a `resolve` leaf's cause and a `pending` leaf's status may be, with their labels.
            "causes": cases.CAUSES,
            "pending": {s: cases.STATUSES[s] for s in sorted(cases.PENDING)},
            # Whether SSH steps can run here at all (the optional `noc` extra, ADR #462).
            "ssh_available": executor.available(),
        }

    @route.post("/api/noc/playbooks", operation_id="noc_create_playbook")
    async def create_playbook(
        body: PlaybookIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Store a playbook — active at once. Read-only commands only; refused with the path to
        the first thing wrong. Give the tree as `draft_id` — the draft `noc_check_playbook` kept,
        not sent again (ADR #539) — or whole as `document`. The answer carries `warnings`, as
        `noc_check_playbook`'s does."""
        await require_author(request, principal)
        tree, draft = await drafts.tree(body, principal)
        document = checked(tree)
        await owner_or_400(body, principal)
        await access.callees_or_400(document, body.tier, body.customer_id, principal)
        text = playbook.canonical(document)
        async with write_txn():
            if body.source_case is not None and await store.noc_case(body.source_case) is None:
                raise HTTPException(status_code=400, detail="source_case: no such case")
            now = time.time()
            playbook_id = await store.noc_create_playbook(
                document["name"].strip(),
                text,
                body.source_case,
                now,
                principal.actor,
                organization_id=body.customer_id,
                tier=body.tier,
            )
            await store.noc_playbook_keep_version(playbook_id, now, principal.actor, body.note)
            await audit_row(
                request,
                principal,
                "noc.playbook.create",
                "ok",
                object_type="noc_playbook",
                object_id=str(playbook_id),
                details={
                    "source_case": body.source_case,
                    "customer": body.customer_id,
                    "tier": body.tier,
                    **drafts.audited(body),
                },
            )
            await drafts.done(draft, principal)
            row = await store.noc_playbook(playbook_id)
            versions = await store.noc_playbook_versions(playbook_id)
        assert row is not None
        # ADR #533 (F170): the warnings a check gives, in the write's answer too — the agent that
        # met a refusal at the check stored its routine without checking again.
        return {
            **routine_view(row, runs=[], versions=versions),
            "warnings": routine_guide.lint(document),
        }

    @route.get("/api/noc/playbooks/{playbook_id}", operation_id="noc_get_playbook")
    async def get_playbook(
        playbook_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """One routine, its whole tree, its last twenty runs with their traces, and (ADR #501)
        its versions — newest first, each with who wrote it, why (`note`) and how its runs ended
        (`outcomes`): how the routine has improved, and whether the last change helped."""
        await require_lead(ctx, request, principal)
        row = await visible(playbook_id, principal)
        scope = await ctx.scope_for(principal)
        top, _agent = await ceiling(principal)
        async with store.reading():
            runs = await store.noc_runs(playbook_id=playbook_id)
            versions = await store.noc_playbook_versions(playbook_id)
        if not scope.unrestricted:  # a shared routine's runs on another customer's cases
            runs = [
                r
                for r in runs
                if (
                    await ctx.perimeter.situation_in_scope(r["situation_id"], scope)
                    if r["situation_id"] is not None
                    # ADR #533: a run with no case is seen with its customer's routine only.
                    else row["organization_id"] is not None
                )
            ]
        return routine_view(
            row, runs=runs, versions=[v for v in versions if readable(v, top, scope)]
        )

    @route.get(
        "/api/noc/playbooks/{playbook_id}/versions/{version}",
        operation_id="noc_get_playbook_version",
    )
    async def get_playbook_version(
        playbook_id: int,
        version: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """One earlier version of a routine, whole (ADR #501): its tree as it was, who wrote it and
        why. A version above the caller's tier, or for a customer they do not serve, is a 404 —
        as is one the routine never had."""
        await require_lead(ctx, request, principal)
        await visible(playbook_id, principal)
        scope = await ctx.scope_for(principal)
        top, _agent = await ceiling(principal)
        async with store.reading():
            found = await store.noc_playbook_version(playbook_id, version)
        if found is None or not readable(found, top, scope):
            raise HTTPException(status_code=404, detail="no such version")
        return {
            "version": found["version"],
            "name": found["name"],
            "tier": found["tier"],
            "customer_id": found["organization_id"],
            "written_at": found["written_at"],
            "written_by": found["written_by"],
            "note": found["note"],
            "document": json.loads(found["document"]),
        }

    @route.post("/api/noc/playbooks/{playbook_id}", operation_id="noc_update_playbook")
    async def update_playbook(
        playbook_id: int,
        body: PlaybookIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Replace a routine's tree as a new version, validated as a new one is. Give the tree
        as `draft_id` — the draft `noc_check_playbook` kept from `playbook_id` and a `patch`
        (ADR #539); a routine changed since that draft was taken is refused (409) — or whole as
        `document`. Say in `note` what changed and why, naming the case that taught it: every
        version is kept with its note and how its runs end (ADR #501). `customer_id` and `tier`
        left out are kept; `"customer_id": null` makes it every customer's. The answer carries
        `warnings`."""
        await require_author(request, principal)
        stored = await visible(playbook_id, principal)
        tree, draft = await drafts.tree(body, principal, playbook_id)
        document = checked(tree)
        # ADR #533 (F170): what a write leaves out it keeps. An agent that replaced the tree alone
        # made one customer's routine every customer's — its credentials and its cases — and one
        # without `tier` would have lowered a Tier 2 routine to Tier 1.
        kept = {"customer_id": stored["organization_id"], "tier": int(stored["tier"])}
        body = body.model_copy(
            update={k: v for k, v in kept.items() if k not in body.model_fields_set}
        )
        await owner_or_400(body, principal)
        if playbook_id in playbook.callees(document):
            raise HTTPException(status_code=400, detail="a routine may not call itself")
        await access.callees_or_400(document, body.tier, body.customer_id, principal)
        async with write_txn():
            current = await store.noc_playbook(playbook_id)
            if current is None:
                raise HTTPException(status_code=404, detail=NO_SUCH)
            drafts.current_or_409(draft, current)
            now = time.time()
            await store.noc_update_playbook(
                playbook_id,
                document["name"].strip(),
                playbook.canonical(document),
                now,
                principal.actor,
                organization_id=body.customer_id,
                tier=body.tier,
            )
            await store.noc_playbook_keep_version(playbook_id, now, principal.actor, body.note)
            row = await store.noc_playbook(playbook_id)
            assert row is not None
            await audit_row(
                request,
                principal,
                "noc.playbook.update",
                "ok",
                object_type="noc_playbook",
                object_id=str(playbook_id),
                details={"version": row["version"], "note": body.note, **drafts.audited(body)},
            )
            await drafts.done(draft, principal)
            versions = await store.noc_playbook_versions(playbook_id)
        # ADR #533 (F170): the warnings a check gives, in the write's answer too — the agent that
        # met a refusal at the check stored its routine without checking again.
        return {
            **routine_view(row, runs=[], versions=versions),
            "warnings": routine_guide.lint(document),
        }

    @route.post("/api/noc/playbooks/{playbook_id}/enabled", operation_id="noc_enable_playbook")
    async def enable_playbook(
        playbook_id: int,
        body: PlaybookEnabledIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Switch a routine on or off. Off takes effect for every case not already running it."""
        if body.enabled:
            await require_author(request, principal)
        await visible(playbook_id, principal)
        async with write_txn():
            if await store.noc_playbook(playbook_id) is None:
                raise HTTPException(status_code=404, detail=NO_SUCH)
            await store.noc_enable_playbook(playbook_id, body.enabled, time.time(), principal.actor)
            await audit_row(
                request,
                principal,
                "noc.playbook.update",
                "ok",
                object_type="noc_playbook",
                object_id=str(playbook_id),
                details={"enabled": body.enabled},
            )
            row = await store.noc_playbook(playbook_id)
        assert row is not None
        return routine_view(row)
