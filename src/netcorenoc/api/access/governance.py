"""The v0.7.0 governance surface: the capability policy and the visibility scope.

Two kinds, one shape. Each GET returns the active document, the resolved effect and the immutable
history; each POST does exactly one of apply / rollback / clear through `_write_policy`, the single
write path for both kinds, and every one of the three is audited with before and after.

Nothing written here can escalate. The resolver intersects with the compiled ceiling, so the worst
a hostile document achieves is taking capabilities away — and never from a person with the admin
role, whom the resolver does not narrow (DECISIONS #53, #443). The 400 on an above-ceiling entry, or
on an entry narrowing an admin, is a usability affordance, not the control.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.access import scope_subject, sso_people
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models import PolicyIn, SubjectAccessIn
from netcorenoc.api.models.brokers import ScopeSubjectIn
from netcorenoc.crosscutting import rbac, shaping
from netcorenoc.crosscutting.identity import auth

MAX_POLICY_HISTORY = 50


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the governance routes on `app`."""
    store, security, guarded, governance = ctx.store, ctx.security, ctx.guarded, ctx.governance
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    # -- admin: governance (v0.7.0) ----------------------------------------------------
    #
    # Two kinds, one shape. Each GET returns the active document, the resolved effect, and the
    # immutable history; each POST does exactly one of apply / rollback / clear, and every one of
    # the three is audited with before and after.

    def _policy_row(row: dict[str, Any]) -> dict[str, Any]:
        """One history row, projected. A policy is not a secret — it *is* the perimeter."""
        return {
            "id": int(row["id"]),
            "kind": row["kind"],
            "document": row["document"],
            "doc_hash": row["doc_hash"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
            "note": row["note"],
            "active": bool(row.get("active")),
        }

    async def _active_policy(kind: str) -> dict[str, Any] | None:
        active = await store.active_governance_ids()
        policy_id = active.get(kind)
        if policy_id is None:
            return None
        return await store.get_governance_policy(policy_id)

    def _canonical(document: dict[str, Any]) -> tuple[str, str]:
        """Canonical JSON plus its sha256 — the exact bytes `doc_hash` commits to."""
        text = json.dumps(document, sort_keys=True, separators=(",", ":"))
        return text, hashlib.sha256(text.encode("utf-8")).hexdigest()

    async def _write_policy(
        kind: str,
        body: PolicyIn,
        request: Request,
        principal: auth.Principal,
        action: str,
        problems: Callable[[str], list[str]],
    ) -> dict[str, Any]:
        """Apply, roll back, or clear one policy kind. The single write path for both kinds."""
        now = time.time()
        async with write_txn():
            before = await _active_policy(kind)
            before_summary = (
                {"policy_id": int(before["id"]), "doc_hash": before["doc_hash"]} if before else None
            )
            if body.clear:
                await store.clear_active_governance_policy(kind)
                after_summary: dict[str, Any] | None = None
                outcome = "cleared"
                policy_id = None
            elif body.policy_id is not None:
                target = await store.get_governance_policy(body.policy_id)
                if target is None or target["kind"] != kind:
                    raise HTTPException(status_code=404, detail="no such policy version")
                await store.set_active_governance_policy(kind, body.policy_id, principal.actor, now)
                after_summary = {"policy_id": body.policy_id, "doc_hash": target["doc_hash"]}
                outcome = "rolled back"
                policy_id = body.policy_id
            else:
                if body.document is None:
                    raise HTTPException(
                        status_code=400, detail="provide `document`, `policy_id`, or `clear`"
                    )
                text, doc_hash = _canonical(body.document)
                # Usability, NOT the security control: the resolver's intersection already makes
                # an above-ceiling entry inert. Rejecting here only means an admin finds out
                # immediately that a line will do nothing (DECISIONS #53).
                found = problems(text)
                if found:
                    raise HTTPException(status_code=400, detail="; ".join(found))
                policy_id = await store.insert_governance_policy(
                    kind, text, doc_hash, principal.actor, now, body.note
                )
                await store.set_active_governance_policy(kind, policy_id, principal.actor, now)
                after_summary = {"policy_id": policy_id, "doc_hash": doc_hash}
                outcome = "applied"
            await audit_row(
                request,
                principal,
                action,
                "ok",
                object_type="governance_policy",
                object_id=str(policy_id) if policy_id is not None else None,
                details={
                    "kind": kind,
                    "action": outcome,
                    "before": before_summary,
                    "after": after_summary,
                    "note_len": len(body.note),
                },
            )
        return {"status": outcome, "policy_id": policy_id}

    async def _refuse_narrowing_an_admin(principals: Any) -> None:
        """400 when a whole document narrows a person whose role is fixed (#443). Usability only:
        the resolver ignores such an entry anyway, so an admin is told now rather than surprised."""
        if not isinstance(principals, dict):
            return
        async with store.reading():
            users = {f"user:{u['id']}": u["role"] for u in await store.list_users()}
        if any(users.get(ref) in rbac.FIXED_ROLES for ref in principals):
            raise HTTPException(status_code=400, detail=rbac.FIXED_ROLE_REFUSAL)

    async def _refuse_scoping_the_owner(principals: Any) -> None:
        """400 when a visibility document names the super admin (ADR #508): they reach everything,
        and a policy that says otherwise is refused rather than ignored. Any other admin may be
        limited to brokers and customers, as a viewer or an editor is."""
        if not isinstance(principals, dict):
            return
        async with store.reading():
            owners = {f"user:{u['id']}" for u in await store.list_users() if u.get("is_owner")}
        if owners & set(principals):
            raise HTTPException(status_code=400, detail=scope_subject.OWNER_REFUSAL)

    def _capability_problems(text: str) -> list[str]:
        return rbac.capability_policy_errors(rbac.parse_capability_policy(text))

    def _scope_problems(text: str) -> list[str]:
        return shaping.scope_policy_errors(shaping.parse_scope_policy(text))

    @route.get("/api/rbac", dependencies=guarded)
    async def get_rbac_policy() -> dict[str, Any]:
        """The capability policy, what it resolves to per role, and the immutable history.

        `ceiling` is shipped alongside `resolved` so an admin can see the wall as well as where
        they are standing: a capability in `ceiling` but not in `resolved` was taken away by
        policy, and one absent from `ceiling` can never be granted at all.
        """
        async with store.reading():
            await governance.load()
            history = await store.list_governance_policies("rbac", MAX_POLICY_HISTORY)
            active = await _active_policy("rbac")
        policy = governance.capability
        named = policy if policy is not None and not policy.malformed else None
        return {
            "kind": "rbac",
            "active": _policy_row(active) if active else None,
            "configured": active is not None,
            "malformed": bool(policy is not None and policy.malformed),
            "malformed_reason": policy.reason if policy is not None and policy.malformed else "",
            "ceiling": {role: sorted(rbac.ceiling(role)) for role in rbac.ROLE_RANK},
            "resolved": {
                role: sorted(rbac.resolve_capabilities(role, None, policy))
                for role in rbac.ROLE_RANK
            },
            # v0.30.0 (#443): the roles no policy narrows, so the console draws their grids as
            # facts rather than controls — without comparing a role name itself (F28).
            "fixed_roles": sorted(rbac.FIXED_ROLES),
            "all_capabilities": sorted(rbac.PERMISSIONS),
            # v0.25.0 (ADR #403): the minimum role of each capability, and every subject the policy
            # names — so a console can draw each role's and each person's grid without parsing
            # the document itself.
            "minimum_role": dict(sorted(rbac.PERMISSIONS.items())),
            "subjects": {
                "roles": {k: sorted(v) for k, v in (named.roles if named else {}).items()},
                "principals": {
                    k: sorted(v) for k, v in (named.principals if named else {}).items()
                },
            },
            "history": [_policy_row(row) for row in history],
        }

    @route.post("/api/rbac")
    async def set_rbac_policy(
        body: PolicyIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Apply, roll back, or clear the capability policy. Audited; reversible in one call.

        Nothing written here can escalate: the resolver intersects with the compiled ceiling, so
        the worst a hostile document achieves is taking capabilities away — and never from an
        admin person (DECISIONS #443), so this endpoint stays reachable to undo it.
        """
        if body.document is not None:
            await _refuse_narrowing_an_admin(body.document.get("principals"))
        return await _write_policy(
            "rbac", body, request, principal, "rbac.policy.update", _capability_problems
        )

    @route.post("/api/rbac/subject")
    async def set_subject_access(
        body: SubjectAccessIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Set or clear ONE subject's entry — a role's baseline, or one user's or token's set.

        A new version of the whole policy, through `_write_policy`: versioned, audited with before
        and after, and reversible from the history like any other. `capabilities: null` removes
        the entry, so the subject inherits again. What it can express is still only a narrowing:
        the resolver intersects every entry with the compiled ceiling (DECISIONS #53).
        """
        kind, key = body.subject.split(":", 1)
        if kind == "role" and key in rbac.FIXED_ROLES and body.capabilities is not None:
            raise HTTPException(status_code=400, detail=rbac.FIXED_ROLE_REFUSAL)
        async with store.reading():
            user = await store.get_user(int(key)) if kind == "user" else None
            if kind == "user" and user is None:
                raise HTTPException(status_code=404, detail="no such user")
            fixed = user is not None and user["role"] in rbac.FIXED_ROLES
            if fixed and body.capabilities is not None:
                raise HTTPException(status_code=400, detail=rbac.FIXED_ROLE_REFUSAL)
            if kind == "token" and not any(
                int(t["id"]) == int(key) for t in await store.list_tokens()
            ):
                raise HTTPException(status_code=404, detail="no such token")
            await governance.load()
            active = await _active_policy("rbac")
        if governance.capability is not None and governance.capability.malformed:
            raise HTTPException(
                status_code=409, detail="the stored policy is malformed; clear or repair it first"
            )
        document: dict[str, Any] = json.loads(active["document"]) if active else {}
        section, name = ("roles", key) if kind == "role" else ("principals", body.subject)
        entries = dict(document.get(section) or {})
        if body.capabilities is None:
            entries.pop(name, None)
        else:
            entries[name] = sorted(set(body.capabilities))
        document = {**document, "version": 1, section: entries}
        return await _write_policy(
            "rbac",
            PolicyIn(document=document, note=body.note or f"access: {body.subject}"),
            request,
            principal,
            "rbac.policy.update",
            _capability_problems,
        )

    @route.get("/api/scope", dependencies=guarded)
    async def get_scope_policy() -> dict[str, Any]:
        async with store.reading():
            await governance.load()
            history = await store.list_governance_policies("scope", MAX_POLICY_HISTORY)
            active = await _active_policy("scope")
            nes = await store.list_ne_for_scope()
        policy = governance.scope
        resolved = {
            role: sorted(shaping.visible_nes(role, None, policy, nes).ne_ids)
            for role in rbac.ROLE_RANK
            if role != "admin"
        }
        return {
            "kind": "scope",
            "active": _policy_row(active) if active else None,
            "configured": active is not None,
            "malformed": bool(policy is not None and policy.malformed),
            "malformed_reason": policy.reason if policy is not None and policy.malformed else "",
            "ne_count": len(nes),
            "resolved_ne_ids": resolved,
            # ADR #508: only the super admin is never scoped; any other admin may be limited.
            "admin_is_never_scoped": False,
            "owner_is_never_scoped": True,
            "not_tenant_isolation": (
                "Visibility scoping is a presentation control, NOT tenant isolation. Correlation "
                "learns per broker; within a broker a situation may still form across a boundary "
                "a principal cannot see — its members are then hidden from them, not prevented "
                "from correlating."
            ),
            "history": [_policy_row(row) for row in history],
        }

    @route.post("/api/scope/subject")
    async def set_subject_scope(
        body: ScopeSubjectIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Set or clear which brokers and NOC customers ONE person or token reaches (ADR #508).

        `brokers` (the Broker plane) and `customers` (the NOC plane), each None for every one and
        [] for none, written as `broker:`/`noc:` selectors in that subject's entry of the
        visibility policy — so a person may reach a customer's NOC and none of its brokers, or the
        reverse. The older `organizations` (ADR #499: a customer on both planes) still works when
        neither is sent. A new version of the whole policy, audited with before and after and
        reversible from its history. Any person may be limited — an admin too — except the super
        admin, whose reach nobody can take away.
        """
        kind, key = body.subject.split(":", 1)
        async with write_txn():
            if kind == "user":
                user = await store.get_user(int(key))
                if user is None:
                    raise HTTPException(status_code=404, detail="no such user")
                if user.get("is_owner"):
                    raise HTTPException(status_code=400, detail=scope_subject.OWNER_REFUSAL)
                await sso_people.refuse_by_hand(ctx, int(key), "the reach follows their groups")
            elif not any(int(t["id"]) == int(key) for t in await store.list_tokens()):
                raise HTTPException(status_code=404, detail="no such token")
            if body.planes_sent():
                details = await scope_subject.set_access(
                    store,
                    body.subject,
                    body.brokers,
                    body.customers,
                    principal.actor,
                    body.note or f"access: {body.subject}",
                )
            else:
                details = await scope_subject.set_organizations(
                    store,
                    body.subject,
                    body.organizations,
                    principal.actor,
                    body.note or f"customers: {body.subject}",
                )
            await audit_row(
                request,
                principal,
                "scope.policy.update",
                "ok",
                object_type="governance_policy",
                object_id=str(details["after"]["policy_id"]),
                details=details,
            )
        return details

    @route.post("/api/scope")
    async def set_scope_policy(
        body: PolicyIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Apply, roll back, or clear the visibility scope. Audited; reversible in one call."""
        if body.document is not None:
            await _refuse_scoping_the_owner(body.document.get("principals"))
        return await _write_policy(
            "scope", body, request, principal, "scope.policy.update", _scope_problems
        )
