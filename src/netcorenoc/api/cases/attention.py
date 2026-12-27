"""Operator acknowledgements that change what is shown, never what is known (v0.22.0).

* `GET /api/notices` — the current warnings, each marked security-posture or not and whether THIS
  user has snoozed it; for an admin, also every live snooze of a security warning by anyone, so the
  posture is never invisible to the person responsible for it (item 1, ADR #387).
* `POST /api/notices/snooze`, `DELETE /api/notices/snooze/{digest}` — snooze or restore one
  warning, for oneself. **A security warning's snooze always expires** (24 h or 7 days); only an
  operational one may be snoozed "until it changes". Only a warning currently emitted can be
  snoozed: a digest of text nobody is shown is refused rather than stored.
* `GET /api/me/mentions`, `POST /api/me/mentions/read` — where someone mentioned you on a case's
  feed (ADR #518), under the bell: what you have not read, on a case still being worked, from the
  last fortnight (ADR #589). Only the cases you may open and the posts you may read are listed, so
  a mention never shows a case past your scope. The case keeps every one of them.
* `POST /api/alarms/{aid}/outlived/ack` — the marker on a fault that outlived a maintenance window
  has been seen (item 8, ADR #388). The alarm stays active and stays where it is.

Every write is audited with the actor. None of them is evidence, and none reaches a dataset table.
"""

from __future__ import annotations

import time
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from netcorenoc.api.cases import case_mentions, headlines
from netcorenoc.api.cases.case_view import reader_of
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.crosscutting import rbac
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.process import posture
from netcorenoc.engine.noc import feed
from netcorenoc.store.upkeep.attention import notice_digest

#: ADR #551: whoever manages people, with no recovery address, has no one to send them a link.
NO_RECOVERY = (
    "Your account has no recovery email: if you lose your password, no reset link can reach you."
)


class MentionsReadIn(BaseModel):
    """Mark mentions read: these ``ids``, or (none named) every one."""

    ids: list[int] | None = Field(default=None, max_length=200)


class SnoozeIn(BaseModel):
    """Snooze one warning, named by the digest `GET /api/notices` served for it."""

    digest: str = Field(min_length=8, max_length=64, pattern=r"^[0-9a-f]+$")
    mode: Literal["24h", "7d", "change"]


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the acknowledgement routes on `app`."""
    store, security, scope_for = ctx.store, ctx.security, ctx.scope_for
    audit_row, write_txn, governance = ctx.perimeter.audit_row, ctx.write_txn, ctx.governance
    all_warnings = ctx.all_warnings
    audit_scope_denial = ctx.perimeter.audit_scope_denial
    route = DeclaredRoutes(app)

    async def current(principal: auth.Principal, everyone: bool) -> dict[str, str]:
        """The warnings this caller is shown, by digest; in a reading block.

        The appliance's own — its receiver, its host, its security posture — are about every
        customer's traffic at once, so they are for whoever sees ``everyone`` (ADR #522). Their
        account's is theirs: whoever manages people and has no address for a reset link."""
        texts = list(all_warnings()) if everyone else []
        if principal.user_id is not None:
            uid = int(principal.user_id)
            person = await store.person(uid)
            manages = "users.manage" in rbac.resolve_capabilities(
                principal.role, principal.ref, governance.capability
            )
            if manages and person and not person["email"] and not await store.sso_person(uid):
                texts.append(NO_RECOVERY)
        return {notice_digest(text): text for text in texts}

    @route.get("/api/notices")
    async def notices(principal: auth.Principal = Depends(security)) -> dict[str, Any]:
        """The warnings as this user sees them: which are snoozed, which are security posture."""
        now = time.time()
        everyone = (await scope_for(principal)).unrestricted
        async with store.reading():
            mine = await store.snoozes_for(principal.user_id, now) if principal.user_id else {}
            await governance.load()
            shown = await current(principal, everyone)
            admin = everyone and "config.read" in rbac.resolve_capabilities(
                principal.role, principal.ref, governance.capability
            )
            others = await store.security_snoozes(now) if admin else None
        out = []
        for digest, text in shown.items():
            snooze = mine.get(digest)
            out.append(
                {
                    "digest": digest,
                    "text": text,
                    **headlines.headline(text)._asdict(),
                    "security": posture.is_security_posture(text),
                    "snoozed": (
                        {"mode": snooze["mode"], "until": snooze["until"]} if snooze else None
                    ),
                }
            )
        return {"notices": out, "security_snoozes": others}

    @route.post("/api/notices/snooze")
    async def snooze(
        body: SnoozeIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Snooze a warning this user is shown."""
        everyone = (await scope_for(principal)).unrestricted
        async with store.reading():
            await governance.load()
            text = (await current(principal, everyone)).get(body.digest)
        if text is None:
            raise HTTPException(status_code=404, detail="no such warning is being shown")
        if principal.user_id is None:
            raise HTTPException(
                status_code=409, detail="only a signed-in user can snooze a warning"
            )
        is_security = posture.is_security_posture(text)
        if is_security and body.mode == "change":
            raise HTTPException(
                status_code=422,
                detail="a security warning can be snoozed for 24h or 7d, not until it changes",
            )
        now = time.time()
        async with write_txn():
            snoozed = await store.snooze_notice(
                user_id=principal.user_id, text=text, security=is_security, mode=body.mode, now=now
            )
            await audit_row(
                request,
                principal,
                "notice.snooze",
                "ok",
                object_type="notice",
                object_id=body.digest,
                details={"mode": body.mode, "security": is_security, "until": snoozed["until"]},
            )
        return snoozed

    @route.delete("/api/notices/snooze/{digest}")
    async def unsnooze(
        digest: str, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, str]:
        if principal.user_id is None:
            raise HTTPException(status_code=404, detail="no such snooze")
        async with write_txn():
            if not await store.unsnooze_notice(principal.user_id, digest[:64]):
                raise HTTPException(status_code=404, detail="no such snooze")
            await audit_row(
                request, principal, "notice.unsnooze", "ok", object_type="notice", object_id=digest
            )
        return {"status": "restored"}

    @route.get("/api/me/mentions")
    async def my_mentions(
        request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Where someone mentioned you on a case's feed, not yet looked at (ADRs #518, #589)."""
        if principal.user_id is None:
            return {"mentions": [], "unread": 0}
        scope = await scope_for(principal)
        reader = reader_of(request, principal)
        async with store.reading():
            rows = await store.noc_notifications(principal.user_id, time.time())
        out = []
        for row in rows:
            sid = row["situation_id"]
            if row["visibility"] is None or not feed.visible(row, reader):
                continue
            if sid is None or not await ctx.perimeter.situation_in_scope(int(sid), scope):
                continue
            out.append(
                {k: row[k] for k in ("id", "situation_id", "post_id", "created_at")}
                | case_mentions.line(row, principal.role)
            )
        return {"mentions": out, "unread": len(out)}

    @route.post("/api/me/mentions/read")
    async def read_mentions(
        body: MentionsReadIn, principal: auth.Principal = Depends(security)
    ) -> dict[str, int]:
        """Mark your mentions read: those ``ids`` name, or every one. Your own rows only."""
        if principal.user_id is None:
            return {"read": 0}
        async with write_txn():
            changed = await store.noc_notifications_read(principal.user_id, body.ids, time.time())
        return {"read": changed}

    @route.post("/api/alarms/{aid}/outlived/ack")
    async def acknowledge_outlived(
        aid: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, str]:
        scope = await scope_for(principal)
        async with store.reading():
            exists, ne_id = await store.alarm_ne(aid)
        # Nonexistent and out of scope take the same branch (DECISIONS #60).
        if not exists or not scope.allows_ne(ne_id):
            await audit_scope_denial(request, principal, "alarm.outlived.ack", "alarm", str(aid))
            raise HTTPException(status_code=404, detail="no such alarm")
        async with write_txn():
            if not await store.acknowledge_outlived(aid, principal.actor, time.time()):
                raise HTTPException(status_code=409, detail="that alarm carries no such marker")
            await audit_row(
                request,
                principal,
                "alarm.outlived.ack",
                "ok",
                object_type="alarm",
                object_id=str(aid),
            )
        return {"status": "acknowledged"}
