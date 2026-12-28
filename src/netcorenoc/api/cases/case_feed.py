"""NOC → Cases → Feed: the case's conversation and history (ADR #461).

Reading a feed is `cases.read` on a case in the caller's scope; each post is then shown only to
those its visibility admits (`engine/noc/feed.py`) — `internal` to the NOC, `specified` to its
author, the people it names and admins, `all` to everyone who may read the case.

Posting is `cases.post`, which a viewer holds: the customer's side of the conversation. Someone who
cannot read `internal` posts cannot write one either. **A person's post on a pending case sends
it back to the NOC queue** in the same transaction — the customer has answered, and nobody should
have to wait for the next update to read it.

**Sending the customer update** (ADR #478) is `cases.work`: the saved update, complete, posted to
everyone who may read the case — the customer included — and an event saying who sent it. Emailing
it is a step of its own since ADR #500 (`case_email.py`): Send email, or Reply all on the thread.

An email on the feed (`kind` ``email``) carries its message — from, to, copies, subject and body,
and its blind copies for who works cases — so a reader sees what was sent and Reply finds it. A
check's line carries the readings it took and the files it brought (`case_files.py`).
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.cases import case_mentions, people_view
from netcorenoc.api.cases.case_email import mail_view
from netcorenoc.api.cases.case_files import file_view, known_to, reading_view
from netcorenoc.api.cases.case_view import actor_of, post_view, reader_of
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.cases import PostIn, SendUpdateIn
from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import case_ops, cases, feed
from netcorenoc.engine.noc.cases import CaseError

NO_SUCH = "no such case"
#: What of a post says who may read the files under it.
_ITS = ("visibility", "author_ref", "readers")
#: The newest posts read before filtering by visibility; a page is cut from what is visible.
SCAN = 500


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the case feed's routes on `app`."""
    store, security, scope_for, governance = ctx.store, ctx.security, ctx.scope_for, ctx.governance
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def visible_case(sid: int, scope: shaping.Scope) -> dict[str, Any]:
        async with store.reading():
            case = await store.noc_case(sid)
        if case is None or not await ctx.perimeter.situation_in_scope(sid, scope):
            raise HTTPException(status_code=404, detail=NO_SUCH)
        return case

    async def offered(case: dict[str, Any], principal: auth.Principal) -> list[dict[str, Any]]:
        """Who this caller may mention on this case (ADRs #518, #522): a person is offered when
        they can open it — a customer in it is theirs."""
        async with store.reading():
            found = await case_mentions.candidates(store, case, principal.role)
        people = [{"id": f["id"], "role": f["title"]} for f in found if f["kind"] == "user"]
        allowed = {
            int(p["id"])
            for p in await people_view.people_seeing(
                store, governance, people, customers=case["customers"]
            )
        }
        return [f for f in found if f["kind"] != "user" or int(f["id"]) in allowed]

    @route.get("/api/noc/cases/{sid}/feed", operation_id="noc_case_feed")
    async def case_feed(
        sid: int,
        request: Request,
        before: int | None = None,
        limit: int = 50,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """The posts you may read, newest first; ``before`` (a post id) pages back. A closed case
        is frozen (ADR #524): nothing may be posted on it, so ``can_post`` is empty."""
        scope = await scope_for(principal)
        case = await visible_case(sid, scope)
        reader = reader_of(request, principal)
        async with store.reading():
            rows = await store.noc_posts(sid, limit=SCAN, before=before)
        shown = [r for r in rows if feed.visible(r, reader)]
        page = shown[: min(max(limit, 1), 200)]
        emails = [int(r["id"]) for r in page if r["kind"] == "email"]
        async with store.reading():
            mails = await store.noc_mails_for_posts(emails)
            files = await store.noc_case_files([int(r["id"]) for r in page])
            read = await store.noc_post_readings([int(r["id"]) for r in page])
            people = await store.list_users()
        names = {f"user:{u['id']}": str(u["display_name"]) for u in people if u["display_name"]}
        faces = {f"user:{u['id']}": str(u["avatar"]) for u in people if u["avatar"]}
        posts = []
        for row in page:
            view = post_view(row, reader, names, faces)
            if int(row["id"]) in mails:  # ADR #500: the message the post shows
                view["mail"] = mail_view(mails[int(row["id"])], works=reader.works)
            its = [{**f, **{k: row[k] for k in _ITS}} for f in files.get(int(row["id"]), ())]
            if kept := [file_view(f, reader) for f in its if known_to(f, reader, scope, case)]:
                view["files"] = kept  # ADRs #595, #602: what was brought or attached with it
            if int(row["id"]) in read:  # ADR #594: the numbers read with it
                view["readings"] = [reading_view(r, reader) for r in read[int(row["id"])]]
            posts.append(view)
        return {
            "posts": posts,
            "more": len(shown) > len(page) or len(rows) == SCAN,
            # Naming readers needs the people list, which is the NOC's (`/api/noc/people`).
            "can_post": []
            if str(case["status"]) in cases.FROZEN
            else sorted(feed.VISIBILITIES)
            if reader.works
            else ["all"],
            "frozen": str(case["status"]) in cases.FROZEN,
        }

    @route.post("/api/noc/cases/{sid}/feed", operation_id="noc_post_to_case")
    async def post_to_case(
        sid: int, body: PostIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Post on the case feed. ``internal`` is the NOC's (`cases.work`); ``specified`` names
        its readers. A person's post on a pending case returns it to the NOC queue. A mention may
        be typed, `@Name`: `mentioned.unmatched` lists the names nobody here has."""
        seen = await visible_case(sid, await scope_for(principal))
        reader = reader_of(request, principal)
        if body.visibility == "internal" and not reader.works:
            raise HTTPException(status_code=403, detail="internal posts are the NOC's")
        if body.visibility == "specified" and not body.readers:
            raise HTTPException(status_code=400, detail="readers: name who a specified post is for")
        readers = body.readers if body.visibility == "specified" else []
        if readers:
            async with store.reading():
                known = [int(p["id"]) for p in await store.noc_people()]
            unknown = feed.unknown_readers(readers, known)
            if unknown:
                raise HTTPException(status_code=400, detail=f"readers: no such person {unknown[0]}")
        actor = actor_of(principal)
        now = time.time()
        text = feed.unescape(body.body) if actor.kind == "agent" else body.body
        unmatched: list[str] = []
        if "@" in text:
            text, unmatched = feed.resolve_typed(  # ADR #568
                text, [(f["kind"], f["id"], f["name"]) for f in await offered(seen, principal)]
            )
        async with store.reading():
            found = await case_mentions.check(store, text, principal.role)  # ADR #518
        async with write_txn():
            case = await store.noc_case(sid)
            assert case is not None
            if str(case["status"]) in cases.FROZEN:  # ADR #524: kept as it was
                raise HTTPException(status_code=409, detail=cases.FROZEN_DETAIL)
            post_id = await store.noc_post(
                sid,
                actor.author(),
                visibility=body.visibility,
                kind="post",
                body=text.strip() or text,
                readers=readers,
                now=now,
            )
            mentioned = await case_mentions.deliver(
                store, case, post_id, found, actor, now, visibility=body.visibility
            )
            requeued = feed.requeues(case, author_kind=actor.kind, author_ref=actor.ref)
            if requeued:
                await case_ops.requeue(
                    store, sid, "customer_post", now, note=f"{actor.name} posted."
                )
            elif case["status"] == "validate" and actor.kind == "person":
                await case_ops.wake_holder(store, sid, now)  # ADR #521: someone is waiting
            await audit_row(
                request,
                principal,
                "noc.case.post",
                "ok",
                object_type="noc_case",
                object_id=str(sid),
                details={
                    "post": post_id,
                    "visibility": body.visibility,
                    "readers": len(readers),
                    "requeued": requeued,
                    "mentions": len(found),
                },
            )
        return {
            "id": post_id,
            "requeued": requeued,
            "mentioned": {**mentioned, "unmatched": unmatched},
        }

    @route.post("/api/noc/cases/{sid}/customer-update", operation_id="noc_send_customer_update")
    async def send_update(
        sid: int,
        request: Request,
        body: SendUpdateIn | None = None,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Send the saved customer update to the customer: a post everyone who may read the case
        reads. Refused while the update is incomplete. To email it, draft it with
        `noc_case_email_draft` (``update``) and send it with `noc_send_case_email` — a reply to the
        case's newest message keeps the customer's thread — then set the case pending on whom it
        waits: a reply by email puts it back in the queue."""
        await visible_case(sid, await scope_for(principal))
        actor = actor_of(principal)
        async with write_txn():
            case = await store.noc_case(sid)
            assert case is not None
            version = body.version if body is not None else None
            if version is not None and version != case["version"]:
                raise HTTPException(
                    status_code=409,
                    detail=f"the case changed since you read it (now version {case['version']})",
                )
            try:
                post_id = await case_ops.send_update(store, case, actor, time.time())
            except CaseError as exc:
                raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
            await audit_row(
                request,
                principal,
                "noc.case.send_update",
                "ok",
                object_type="noc_case",
                object_id=str(sid),
                details={"post": post_id, "version": case["version"]},
            )
        return {"id": post_id, "sent": True}

    @route.get("/api/noc/cases/{sid}/mentionable", operation_id="noc_case_mentionable")
    async def mentionable(
        sid: int, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Who you may mention on this case's feed (ADR #518): its customer's agents, and the
        people — when you may be shown who people are. Write ``@[Name](agent:ID)``, or ``@Name``
        when only one has that name."""
        case = await visible_case(sid, await scope_for(principal))
        return {"mentionable": await offered(case, principal)}

    @route.get("/api/noc/people", operation_id="noc_list_people")
    async def people(principal: auth.Principal = Depends(security)) -> dict[str, Any]:
        """The people a `specified` post may name: id and username — for a person limited to some
        customers, those who share one with them (ADR #522)."""
        async with store.reading():
            everyone = await store.noc_people()
        rows = await people_view.people_seeing(
            store, governance, everyone, reader=await scope_for(principal)
        )
        return {"people": [{"id": r["id"], "username": r["username"]} for r in rows]}
