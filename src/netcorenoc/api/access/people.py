"""People: display names and profile photos (v0.25.0, ADR #401, #402).

* `GET /api/avatars/{uid}` — a photo. Your own always; another person's only for a role that may
  see who other people are (`shaping.sees_people`, the rule the gesture history's names follow).
  Served as the type the bytes were checked to be, `nosniff`, under a closed CSP, with the digest
  as its ETag — the console asks for `?v=<digest>`, so each photo is fetched once per browser.
* `GET /api/people/{uid}` — a person's profile, read-only: name, photo, role, Brief Summary. Your
  own always; another's on the same rule as a photo, and a refusal is the same 404 as no one.
* `POST|DELETE /api/me/avatar`, `POST /api/me/profile` — your own photo, name and Brief Summary.
* `POST|DELETE /api/users/{uid}/avatar`, `POST /api/users/{uid}/profile` — an admin's, for anyone.
* `POST /api/users/{uid}/password-reset` — an admin's one power over a password: replace it with a
  random one shown once (ADR #453). No route returns a password or its hash; the hash is keyed.

A photo is sent as the request body (`image/png`, `image/webp` or `image/jpeg`), read with a hard
cap so an oversized body is refused before it is held, and checked by
`crosscutting/identity/avatar.py` from its own bytes. Every change is audited; the audit row carries
the digest, never the image.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from netcorenoc.api.access import sso_people
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models import ProfileIn
from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.identity import administration, auth, avatar
from netcorenoc.crosscutting.mailing import mail

#: The headers every photo is served with. `sandbox` and `default-src 'none'` mean that even a file
#: crafted to parse as something else too cannot run or load anything if opened directly.
IMAGE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
    "Content-Disposition": 'inline; filename="avatar"',
    # The URL carries the digest, so a cached copy can never be a stale one.
    "Cache-Control": "private, max-age=31536000, immutable",
}


async def _read_capped(request: Request) -> bytes:
    """The request body, refused as soon as it passes the cap — never read whole first."""
    out = bytearray()
    async for chunk in request.stream():
        out.extend(chunk)
        if len(out) > avatar.MAX_BYTES:
            raise HTTPException(
                status_code=413, detail=f"the image is larger than {avatar.MAX_BYTES // 1024} KiB"
            )
    return bytes(out)


def _checked(data: bytes) -> avatar.Avatar:
    try:
        return avatar.validate(data)
    except avatar.AvatarError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _within(request: Request, role: str) -> None:
    """ADR #453: taking over an account — its password, or where its reset link goes — needs
    everything that account could hold; a narrowed admin token cannot reach a full admin."""
    if not administration.within_grant(request.state.capabilities, role):
        raise HTTPException(status_code=403, detail=administration.BEYOND_GRANT)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the people routes on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    def _self(principal: auth.Principal) -> int:
        if principal.user_id is None:
            raise HTTPException(status_code=403, detail="service tokens have no profile")
        return int(principal.user_id)

    # The three writes, each run INSIDE the handler's `write_txn()` — the helpers never open one,
    # so every mutating handler below visibly takes the transaction itself.
    async def _put_avatar(
        uid: int, photo: avatar.Avatar, request: Request, principal: auth.Principal, action: str
    ) -> dict[str, Any]:
        if await store.get_user(uid) is None:
            raise HTTPException(status_code=404, detail="no such user")
        await store.put_avatar(uid, photo, time.time())
        await audit_row(
            request,
            principal,
            action,
            "ok",
            object_type="user",
            object_id=str(uid),
            details={
                "field": "avatar",
                "sha256": photo.sha256,
                "bytes": len(photo.image),
                "mime": photo.mime,
            },
        )
        return {"avatar": photo.sha256}

    async def _drop_avatar(
        uid: int, request: Request, principal: auth.Principal, action: str
    ) -> dict[str, Any]:
        if await store.get_user(uid) is None:
            raise HTTPException(status_code=404, detail="no such user")
        if await store.delete_avatar(uid):
            await audit_row(
                request,
                principal,
                action,
                "ok",
                object_type="user",
                object_id=str(uid),
                details={"field": "avatar", "removed": True},
            )
        return {"avatar": None}

    async def _set_name(
        uid: int, body: ProfileIn, request: Request, principal: auth.Principal, action: str
    ) -> dict[str, Any]:
        """The display name, and — v0.30.0, only when the body carries it — the recovery address.

        The audit row says *that* a name or an address was set, never what it is: the audit log is
        append-only and kept for years, so personal data written into it could never be erased
        (ADR #453). Your own address changes only with your password (``current_password``)."""
        name = (body.display_name or "").strip() or None
        user = await store.get_user(uid)
        if user is None:
            raise HTTPException(status_code=404, detail="no such user")
        sent = body.model_fields_set
        target: dict[str, Any] = {"object_type": "user", "object_id": str(uid)}
        details: dict[str, Any] = {"field": "display_name", "display_name_set": name is not None}
        out: dict[str, Any] = {"display_name": name}
        if "summary" in sent:
            # Said to be set, never what it says: the audit log is kept for years (ADR #453).
            await store.set_summary(uid, body.summary, time.time())
            details["summary_set"], out["summary"] = body.summary is not None, body.summary
        if "email" in body.model_fields_set:
            email = (body.email or "").strip() or None
            if email is not None and not mail.valid_address(email):
                raise HTTPException(status_code=400, detail="that is not an email address")
            if email != user["email"]:
                await sso_people.refuse_by_hand(ctx, uid, "the address is set")
            if action == "user.update" and email != user["email"]:
                _within(request, str(user["role"]))  # the address a reset link would go to
            if action == "profile.update" and email != user["email"]:
                password = body.current_password or ""
                if not auth.verify_password(password, user["password_hash"]):
                    denied = {"field": "email", "reason": "current password incorrect"}
                    await audit_row(request, principal, action, "denied", **target, details=denied)
                    await store.commit()
                    raise HTTPException(
                        status_code=400,
                        detail="enter your current password to change the recovery email",
                    )
            await store.set_user_email(uid, email, time.time())
            details["email_set"], out["email"] = email is not None, email
        # The name changes when it is sent — or when nothing else is, as before the summary.
        if "display_name" in sent or not sent & {"email", "summary"}:
            await store.set_display_name(uid, name, time.time())
        else:
            out["display_name"] = user["display_name"]
        await audit_row(request, principal, action, "ok", **target, details=details)
        return out

    @route.get("/api/avatars/{uid}")
    async def get_avatar(
        uid: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> Response:
        """One photo. Someone else's only for a role that may see who other people are; a
        refusal and an absent photo are the same 404, so this is not a way to list accounts."""
        own = principal.user_id is not None and int(principal.user_id) == uid
        if not own and not shaping.sees_people(principal.role):
            raise HTTPException(status_code=404, detail="no photo")
        async with store.reading():
            row = await store.get_avatar(uid)
        if row is None:
            raise HTTPException(status_code=404, detail="no photo")
        etag = f'"{row["sha256"]}"'
        headers = {**IMAGE_HEADERS, "ETag": etag}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(content=bytes(row["image"]), media_type=row["mime"], headers=headers)

    @route.get("/api/people/{uid}")
    async def get_person(uid: int, principal: auth.Principal = Depends(security)) -> dict[str, Any]:
        """A person's profile, read-only: their name, photo, role, Brief Summary and since when.
        Someone else's only for a role that may see who other people are — the rule their photo
        follows; a refusal and no such person are the same 404. Never their address."""
        own = principal.user_id is not None and int(principal.user_id) == uid
        if not own and not shaping.sees_people(principal.role):
            raise HTTPException(status_code=404, detail="no such person")
        async with store.reading():
            person = await store.person(uid)
        if person is None:
            raise HTTPException(status_code=404, detail="no such person")
        return {
            "id": person["id"],
            "username": person["username"],
            "display_name": person["display_name"],
            "role": person["role"],
            "avatar": person["avatar"],
            "summary": person["summary"],
            "since": person["created_at"],
            "disabled": person["disabled"],
            "you": own,
        }

    @route.post("/api/me/avatar")
    async def set_my_avatar(
        request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        uid, photo = _self(principal), _checked(await _read_capped(request))
        async with write_txn():
            return await _put_avatar(uid, photo, request, principal, "profile.update")

    @route.delete("/api/me/avatar")
    async def drop_my_avatar(
        request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        async with write_txn():
            return await _drop_avatar(_self(principal), request, principal, "profile.update")

    @route.post("/api/me/profile")
    async def set_my_profile(
        body: ProfileIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        async with write_txn():
            return await _set_name(_self(principal), body, request, principal, "profile.update")

    @route.post("/api/users/{uid}/avatar")
    async def set_user_avatar(
        uid: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        photo = _checked(await _read_capped(request))
        async with write_txn():
            return await _put_avatar(uid, photo, request, principal, "user.update")

    @route.delete("/api/users/{uid}/avatar")
    async def drop_user_avatar(
        uid: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        async with write_txn():
            return await _drop_avatar(uid, request, principal, "user.update")

    @route.post("/api/users/{uid}/profile")
    async def set_user_profile(
        uid: int, body: ProfileIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        async with write_txn():
            return await _set_name(uid, body, request, principal, "user.update")

    @route.post("/api/users/{uid}/password-reset")
    async def reset_user_password(
        uid: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Replace a person's password with a random one, shown here once (ADR #453).

        An administrator never reads a password: the store holds a keyed hash and nothing returns
        it. What they may do is this — the person must choose their own at the next sign-in, every
        session of theirs ends now, and any reset link already sent stops working. Your own
        password is changed under Account, with the current one.
        """
        if principal.user_id is not None and int(principal.user_id) == uid:
            raise HTTPException(status_code=400, detail="change your own password under Account")
        temporary = auth.temporary_password()
        # scrypt is a fraction of a second of CPU: off the event loop, and before the store lock,
        # which the engine's batch waits on.
        hashed = await asyncio.to_thread(auth.hash_password, temporary)
        async with write_txn():
            user = await store.get_user(uid)
            if user is None:
                raise HTTPException(status_code=404, detail="no such user")
            _within(request, str(user["role"]))
            await sso_people.refuse_by_hand(ctx, uid, "the password is changed")
            await store.replace_password(uid, hashed, time.time())
            revoked = await store.revoke_user_sessions(uid)
            await audit_row(
                request,
                principal,
                "user.update",
                "ok",
                object_type="user",
                object_id=str(uid),
                details={"field": "password", "temporary": True, "sessions_revoked": revoked},
            )
        return {"temporary_password": temporary, "must_change_password": True}  # nosec B105
