"""The identity provider's configuration (ADRs #570-#574).

`config.read` to see it, `config.write` to test or change it, like every other setting — and a
**step-up to change it**: whoever decides which provider is trusted decides who is an administrator
here. The client secret and the provisioning token are write-only.

* **Nothing untested is switched on.** A test is a whole sign-in at the provider with the draft,
  in a window beside the form; the save carries its handle, and is refused unless every field that
  can break a sign-in is what the test used (`config.fingerprint`).
* **A stored secret goes only where it was given for**: with another issuer it must be typed
  again, so a borrowed session cannot have the appliance send it to a server of its choosing.
* **The screen says what a save did** to people: whose role changed, and who lost their access.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from netcorenoc.api.access import sso_flow, sso_people
from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.noc import StepUpOnly
from netcorenoc.api.models.sso import SsoIn, SsoSaveIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sso.config import (
    SsoConfig,
    fingerprint,
    problems,
    public_view,
)
from netcorenoc.crosscutting.sso.rules import GroupRule

#: So a leaked one is recognised by whoever finds it, a secret scanner included.
SCIM_TOKEN_PREFIX = "ncscim_"  # nosec B105 - a prefix, not a secret
UNTESTED = "test the sign-in first: what is switched on is what a test signed in with"
NOT_READY = (
    "the super admin could not get in: they must sign in once, choose their password and set up "
    "an authenticator before passwords are kept for emergencies"
)
LOCKED_OUT = "with these groups you would lose your own admin access: keep one of yours an admin"


def drafted(body: SsoIn, stored: SsoConfig) -> SsoConfig:
    """The configuration a body describes, over what is not the form's to say."""
    fields = body.model_dump(exclude={"client_secret", "rules", "tested", "stepup"})
    same_issuer = body.issuer.strip() == stored.issuer
    kept = stored.client_secret if same_issuer else SsoConfig().client_secret
    secret = kept if body.client_secret is None else body.client_secret
    rules = tuple(
        GroupRule(
            rule.group.strip(),
            rule.role,
            None if rule.brokers is None else tuple(sorted(set(rule.brokers))),
            None if rule.customers is None else tuple(sorted(set(rule.customers))),
        )
        for rule in body.rules
    )
    clean: dict[str, Any] = {k: v.strip() if isinstance(v, str) else v for k, v in fields.items()}
    return replace(stored, **clean, client_secret=secret, rules=rules)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the single sign-on settings on `app`."""
    store, security, guarded = ctx.store, ctx.security, ctx.guarded
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def checked(config: SsoConfig) -> SsoConfig:
        """400 for a configuration that cannot work, whatever it is wanted for."""
        found = problems(config)
        known = {
            "broker": {int(b["id"]) for b in await store.brokers()},
            "customer": {int(c["id"]) for c in await store.noc_customers()},
        }
        named = {
            "broker": {b for rule in config.rules for b in rule.brokers or ()},
            "customer": {c for rule in config.rules for c in rule.customers or ()},
        }
        for kind, ids in known.items():
            if unknown := sorted(named[kind] - ids):
                found.append(f"no such {kind}: {unknown}")
        if found:
            raise HTTPException(status_code=400, detail="; ".join(found))
        return config

    async def view(config: SsoConfig) -> dict[str, Any]:
        """The settings screen: the configuration, who it signs in, the groups it can offer."""
        people = await store.sso_people()
        claimed: Iterable[str] = {g for p in people for g in p["claimed_groups"] or ()}
        access = await store.emergency_access()
        return {
            **public_view(config),
            "people": len(people),
            "without_access": sum(1 for p in people if p["disabled"]),
            "pushed_groups": [
                {"name": g["display_name"], "members": int(g["members"])}
                for g in await store.list_sso_groups()
            ],
            "seen_groups": sorted(claimed),
            "emergency": access,
        }

    @route.get("/api/sso", dependencies=guarded)
    async def get_sso() -> dict[str, Any]:
        """The provider's configuration, without its secret or the provisioning token."""
        async with store.reading():
            return await view(await store.sso_config())

    @route.post("/api/sso/test")
    async def test_sso(
        body: SsoIn,
        request: Request,
        response: Response,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Begin a test sign-in with this draft: where to send the new window, and the handle
        `POST /api/me/sso/flow` answers for. Nobody is signed in by it and nothing is saved."""
        async with store.reading():
            config = await checked(drafted(body, await store.sso_config()))
        begun = await sso_flow.begin(
            ctx, request, response, config, "test", principal=principal, again=True
        )
        async with write_txn():
            await audit_row(
                request,
                principal,
                "sso.test",
                "ok",
                object_type="config",
                details={"issuer": config.issuer, "client_id": config.client_id},
            )
        return begun

    async def proven(
        config: SsoConfig, stored: SsoConfig, body: SsoSaveIn, request: Request, uid: int
    ) -> str:
        """The fingerprint of the connection when a sign-in was tested with exactly it."""
        wanted = fingerprint(config)
        if stored.proven == wanted or body.tested is None:
            return stored.proven if stored.proven == wanted else ""
        flow = await store.sso_flow_outcome(
            auth.hash_token(body.tested), uid, sso_flow.session_hash(request), time.time()
        )
        outcome = (flow or {}).get("outcome") or {}
        return wanted if outcome.get("fingerprint") == wanted else ""

    @route.post("/api/sso")
    async def set_sso(
        body: SsoSaveIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Keep a configuration. Switching it on — or changing the connection while it is on —
        takes a test that signed in with it."""
        async with store.reading():
            await checked(drafted(body, await store.sso_config()))
        confirmed = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="sso.config.change",
            object_type="config",
            object_id="sso",
        )
        uid = int(principal.user_id or 0)
        async with write_txn():
            stored = await store.sso_config()
            config = drafted(body, stored)
            config = replace(config, proven=await proven(config, stored, body, request, uid))
            if config.enabled and not config.proven:
                raise HTTPException(status_code=409, detail=UNTESTED)
            if config.emergency_only and not (await store.emergency_access())["ready"]:
                raise HTTPException(status_code=409, detail=NOT_READY)
            await store.set_sso_config(config)
            ended = 0
            if (config.issuer, config.client_id) != (stored.issuer, stored.client_id):
                await store.forget_provider()
            if stored.enabled and not config.enabled:
                ended += await store.end_sso_sessions()
            if config.emergency_only and not stored.emergency_only:
                ended += await store.end_password_sign_ins()
            by = sso_people.By(request, principal.actor, principal)
            settled = await sso_people.settle(ctx, by, config)
            if principal.actor in settled.lost + settled.changed:
                me = await store.get_user(uid)
                if me is None or me["disabled"] or me["role"] != "admin":
                    raise HTTPException(status_code=409, detail=LOCKED_OUT)
            await audit_row(
                request,
                principal,
                "sso.config.change",
                "ok",
                object_type="config",
                object_id="sso",
                details={
                    **confirmed.audit(),
                    "enabled": config.enabled,
                    "issuer": config.issuer,
                    "client_id": config.client_id,
                    "secret_changed": config.client_secret != stored.client_secret,
                    "second_factor_from": config.second_factor,
                    "passwords": config.passwords,
                    "groups": {rule.group: rule.role for rule in config.rules},
                    "sessions_ended": ended,
                },
            )
            answer = await view(config)
        return {"status": "saved", **answer, "people_moved": settled.public()}

    @route.post("/api/sso/scim-token")
    async def new_scim_token(
        body: StepUpOnly, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """A new provisioning token, shown once; the one before stops working now (ADR #572)."""
        confirmed = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="sso.token",
            object_type="config",
            object_id="scim",
        )
        token = SCIM_TOKEN_PREFIX + secrets.token_urlsafe(32)
        async with write_txn():
            config = await store.sso_config()
            if not config.issuer:
                raise HTTPException(status_code=409, detail="save the provider first")
            await store.set_sso_config(
                replace(config, scim_hash=auth.hash_token(token), scim_since=time.time())
            )
            await audit_row(
                request,
                principal,
                "sso.token",
                "ok",
                object_type="config",
                object_id="scim",
                details={**confirmed.audit(), "replaced": bool(config.scim_hash)},
            )
        return {"token": token}

    @route.delete("/api/sso/scim-token")
    async def drop_scim_token(
        request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, str]:
        """Stop provisioning now. No step-up: the off switch is the one that must be reached."""
        async with write_txn():
            config = await store.sso_config()
            await store.set_sso_config(replace(config, scim_hash="", scim_since=0.0))
            await audit_row(
                request,
                principal,
                "sso.token",
                "ok",
                object_type="config",
                object_id="scim",
                details={"removed": bool(config.scim_hash)},
            )
        return {"status": "removed"}
