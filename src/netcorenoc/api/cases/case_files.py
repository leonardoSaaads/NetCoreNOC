"""NOC → Cases → Feed: the files a check brought and the numbers it read (ADRs #594, #595).

Each belongs to a post and **is read by whoever reads that post**: the case in the caller's scope,
then the post's own visibility (`engine/noc/feed.py`), and otherwise the same 404 as a file that
does not exist. The bytes are served as the documents are — never sniffed, never run, never kept
by a proxy or a browser — and only under the types `engine/noc/casefiles.py` gave them.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import Response

from netcorenoc.api.cases.case_view import reader_of
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import casefiles, feed
from netcorenoc.engine.noc.readings import Reading

NO_FILE = "no such file"
#: The points one reading's history gives: a day of a check that runs every quarter of an hour.
HISTORY = 96


def file_view(row: Mapping[str, Any]) -> dict[str, Any]:
    """A file as a list shows it, without its bytes."""
    kept = {k: row[k] for k in ("id", "kind", "name", "size")}
    return {**kept, "about": json.loads(str(row["about"]))}


def reading_view(row: Mapping[str, Any], reader: feed.Reader) -> dict[str, Any]:
    """A reading with whether it is within its limits (`engine/noc/readings.py`)."""
    fields = ("name", "label", "value", "unit", "low", "high")
    host = str(row["host"])
    read = Reading(**{k: row[k] for k in fields}, host=host)
    masked = host if reader.works else feed.mask_addresses(host)
    shown = {k: row[k] for k in fields}
    return {**shown, "host": masked, "state": read.state, "taken_at": row["taken_at"]}


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the routes of a case's files and readings on `app`."""
    store, security = ctx.store, ctx.security
    route = DeclaredRoutes(app)

    async def in_scope(sid: int, principal: auth.Principal) -> None:
        async with store.reading():
            case = await store.noc_case(sid)
        scope = await ctx.scope_for(principal)
        if case is None or not await ctx.perimeter.situation_in_scope(sid, scope):
            raise HTTPException(status_code=404, detail="no such case")

    async def file_of(
        sid: int, file_id: int, request: Request, principal: auth.Principal
    ) -> dict[str, Any]:
        await in_scope(sid, principal)
        async with store.reading():
            found = await store.noc_case_file(sid, file_id)
        if found is None or not feed.visible(found, reader_of(request, principal)):
            raise HTTPException(status_code=404, detail=NO_FILE)
        return found

    @route.get("/api/noc/cases/{sid}/files/{file_id}")
    async def case_file(
        sid: int, file_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> Response:
        """The file as it came: a picture to show, a trace (`.sor`) to open in an OTDR viewer."""
        found = await file_of(sid, file_id, request, principal)
        how = "inline" if found["kind"] == "image" else "attachment"
        # `casefiles.of` left a name of letters, digits and `. _ -` alone.
        name = quote(str(found["name"]), safe=" ")
        return Response(
            content=bytes(found["content"]),
            media_type=str(found["mime"]),
            headers={
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "Content-Disposition": f'{how}; filename="{name}"',
                "Cache-Control": "private, no-store",
            },
        )

    @route.get("/api/noc/cases/{sid}/files/{file_id}/trace")
    async def case_trace(
        sid: int, file_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """An OTDR trace as the screen draws it: the curve (km, dB) and its events."""
        found = await file_of(sid, file_id, request, principal)
        if found["kind"] != "otdr":
            raise HTTPException(status_code=404, detail="that file is not a trace")
        return casefiles.drawn(bytes(found["content"]))

    @route.get("/api/noc/cases/{sid}/readings")
    async def case_readings(
        sid: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """The newest of each number read for the case, with its limits and how it moved."""
        await in_scope(sid, principal)
        reader = reader_of(request, principal)
        async with store.reading():
            rows = await store.noc_readings(sid)
        newest: dict[tuple[str, str], dict[str, Any]] = {}
        for row in rows:
            if not feed.visible(row, reader):
                continue
            one = newest.setdefault(
                (str(row["host"]), str(row["name"])),
                {
                    **reading_view(row, reader),
                    # What the NOC calls the device; a customer's reader sees no name of it.
                    "element": row["element"] if reader.works else None,
                    "post": row["post_id"],
                    "history": [],
                },
            )
            if len(one["history"]) < HISTORY:
                one["history"].insert(0, [row["taken_at"], row["value"]])
        return {"readings": list(newest.values())}
