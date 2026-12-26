"""How one account signs in: through the identity provider, or with a password (ADR #571).

``POST /api/users/{uid}/sign-in``, after a step-up. A sign-in at the provider is **never** tied to
an existing account by its name alone — whoever can pick a username there would pick an
administrator's — so the accounts a company already has are moved here, one by one, by an admin who
knows whose each is. The way back gives a one-time password, as a reset does.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.sso import SignInWayIn
from netcorenoc.crosscutting.identity import administration, auth
from netcorenoc.crosscutting.sso.oidc import usable_name

OWNER = (
    "the super admin always signs in with a password: they are who gets in when the provider "
    "does not answer (ADR #574)"
)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the route on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def _to_provider(uid: int, user: dict[str, Any], username: str | None) -> dict[str, Any]:
        """Inside the write transaction: no password here from now on."""
        if not (await store.sso_config()).enabled:
            raise HTTPException(status_code=409, detail="single sign-on is not switched on")
        name = (username or str(user["username"])).strip()
        if not usable_name(name):
            raise HTTPException(status_code=400, detail="a username has no spaces")
        if set(await store.username_holders(name)) - {uid}:
            raise HTTPException(status_code=409, detail=f"another account is called {name!r}")
        now = time.time()
        if name != user["username"]:
            await store.rename_user(uid, name, now)
        await store.tie_to_provider(uid, "admin", now)
        return {"username": name}

    async def _to_password(uid: int, hashed: str) -> None:
        if (await store.sso_config()).emergency_only:
            raise HTTPException(
                status_code=409,
                detail="only the super admin may use a password now (Settings, Single sign-on)",
            )
        now = time.time()
        user = await store.get_user(uid)
        assert user is not None
        await store.untie_from_provider(uid)
        await store.replace_password(uid, hashed, now)
        await store.set_user_access(uid, str(user["role"]), False, now)

    @route.post("/api/users/{uid}/sign-in")
    async def set_sign_in_way(
        uid: int,
        body: SignInWayIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Move an account to the provider, or back to a password. Its sessions end."""
        if principal.user_id == uid:
            raise HTTPException(status_code=400, detail="another admin changes how you sign in")
        outcome = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="user.update",
            object_type="user",
            object_id=str(uid),
        )
        temporary = auth.temporary_password()
        # scrypt off the event loop, and before the lock the engine's batch waits on.
        hashed = await asyncio.to_thread(auth.hash_password, temporary)
        async with write_txn():
            user = await store.get_user(uid)
            if user is None:
                raise HTTPException(status_code=404, detail="no such user")
            if user.get("is_owner"):
                raise HTTPException(status_code=400, detail=OWNER)
            if not administration.within_grant(request.state.capabilities, str(user["role"])):
                raise HTTPException(status_code=403, detail=administration.BEYOND_GRANT)
            provided = await store.sso_person(uid) is not None
            if provided == (body.through == "provider"):
                raise HTTPException(status_code=409, detail="this account already signs in so")
            answer: dict[str, Any] = {"through": body.through, "username": user["username"]}
            if body.through == "provider":
                answer.update(await _to_provider(uid, user, body.username))
            else:
                await _to_password(uid, hashed)
                answer["temporary_password"] = temporary
            revoked = await store.revoke_user_sessions(uid)
            await audit_row(
                request,
                principal,
                "user.update",
                "ok",
                object_type="user",
                object_id=str(uid),
                details={
                    **outcome.audit(),
                    "field": "sign-in",
                    "through": body.through,
                    "username": answer["username"],
                    "sessions_revoked": revoked,
                },
            )
        return answer
