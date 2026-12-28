"""NOC → Cases → Files: a person puts a file in a case, or takes one out (ADR #602).

**Attaching is the NOC's people's** (`cases.work`, not an agent). The request body is the file, as
for a customer's document, never read whole before the cap; what it is comes from its bytes, its
passwords and keys are hidden before it is kept (`engine/noc/casefiles.py`), and a program is
refused. It goes under a post of the caller's own, which says who may read it, or under a line of
its own.

**Taking one out** is its author's or an admin's: its bytes go for good and the case says who took
it out. Both are audit rows.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.cases.case_files import case_in_scope, file_of, file_view
from netcorenoc.api.cases.case_view import actor_of, reader_of
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import case_ops, casefiles, cases, evidence

PEOPLE_ONLY = "a file is attached by a person signed in"
#: The newest posts among which the one a file goes under is looked for.
SCAN = 200


async def _read_capped(request: Request) -> bytes:
    """The request body, refused as soon as it passes the cap — never read whole first."""
    out = bytearray()
    async for chunk in request.stream():
        out.extend(chunk)
        if len(out) > casefiles.MAX_BYTES:
            most = casefiles.size_of(casefiles.MAX_BYTES)
            raise HTTPException(status_code=413, detail=f"the file is larger than {most}")
    return bytes(out)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the attaching and the taking out of a case's files on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def under(sid: int, post: int, principal: auth.Principal) -> dict[str, Any]:
        """The post of the caller's own that a file goes under."""
        async with store.reading():
            rows = await store.noc_posts(sid, limit=SCAN)
        for row in rows:
            if int(row["id"]) == post and row["author_ref"] == principal.ref:
                return dict(row)
        raise HTTPException(status_code=400, detail="post: not one of yours on this case")

    @route.post("/api/noc/cases/{sid}/files", operation_id="noc_attach_case_file")
    async def attach(
        sid: int,
        name: str,
        request: Request,
        post: int | None = None,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Attach a file to the case: the request body is the file, `name` its name, up to 12 MiB.
        A log, a configuration, a capture, a trace, a picture: any but a program. `post` is a post
        of yours it goes under; without it the file has a line of its own, for the NOC."""
        case, _scope = await case_in_scope(ctx, sid, principal)
        if principal.is_token:
            raise HTTPException(status_code=403, detail=PEOPLE_ONLY)
        if str(case["status"]) in cases.FROZEN:
            raise HTTPException(status_code=409, detail=cases.FROZEN_DETAIL)
        its = None if post is None else await under(sid, post, principal)
        data = await _read_capped(request)
        try:
            # A long text takes a second to be cleaned: not on the loop that receives traps.
            found = await asyncio.to_thread(casefiles.of, name[:250], data)
        except casefiles.FileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        actor, now = actor_of(principal), time.time()
        async with write_txn():
            if full := await evidence.room(store, sid, [found]):
                raise HTTPException(status_code=409, detail=f"{full}: take one out first")
            if its is None:
                text = f"{actor.name} attached {found.name}."
                (file_id,) = await evidence.put(store, sid, text, now, actor, files=[found])
            else:
                file_id = await store.noc_add_case_file(sid, int(its["id"]), found, now)
            await audit_row(
                request,
                principal,
                "noc.case.file.add",
                "ok",
                object_type="noc_case",
                object_id=str(sid),
                details={
                    "file": file_id,
                    "name": found.name,
                    "size": len(found.data),
                    "sha256": found.sha256,
                    "hidden": found.about.get("hidden", 0),
                },
            )
        kept, _case = await file_of(ctx, sid, file_id, request, principal)
        return file_view(kept, reader_of(request, principal))

    @route.post("/api/noc/cases/{sid}/files/{file_id}/remove", operation_id="noc_remove_case_file")
    async def remove(
        sid: int, file_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Take a file out of the case: its bytes are erased, and the case keeps its name and who
        took it out. Whoever attached it, or an admin."""
        found, _case = await file_of(ctx, sid, file_id, request, principal)
        if not file_view(found, reader_of(request, principal))["may_remove"]:
            raise HTTPException(status_code=403, detail="its author's or an admin's to take out")
        actor, now = actor_of(principal), time.time()
        async with write_txn():
            await store.noc_remove_case_file(file_id, actor.name, now)
            await case_ops.event(store, sid, f"{actor.name} took out {found['name']}.", now, actor)
            await audit_row(
                request,
                principal,
                "noc.case.file.remove",
                "ok",
                object_type="noc_case",
                object_id=str(sid),
                details={"file": file_id, "name": found["name"], "sha256": found["sha256"]},
            )
        return {"id": file_id, "removed": True}
