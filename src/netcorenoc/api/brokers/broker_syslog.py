"""Syslog, beside the traps (ADR #606): what a broker's devices wrote, and what of it is an alarm.

A line that is no alarm is kept for the history's retention beside the element that wrote it. Three
readers want one: an admin on the broker's page, who can turn a line into an alarm by writing the
message with `{port}` where it names what is down; an operator on an element; and an operator on a
situation, who reads what its devices logged around the time it began.

A device logs addresses and user names, so an element's lines need `syslog.read`, which begins at
editor: below it an address is coarsened everywhere, and free text cannot promise that. The rows
are the reader's own: an element out of scope is the 404 of one that does not exist.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.brokers import SyslogMessageIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.operate import syslog_gate
from netcorenoc.ingest.vocabulary import syslogpack

#: The newest lines an admin's message is tried on.
TRIED = 2000
_SHOWN = 8


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the syslog routes on `app`."""
    store, engine, security, guarded = ctx.store, ctx.engine, ctx.security, ctx.guarded
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    scope_for, situation_in_scope = ctx.scope_for, ctx.perimeter.situation_in_scope
    route = DeclaredRoutes(app)

    async def _settings(broker_id: int) -> syslog_gate.Settings:
        if await store.broker(broker_id) is None:
            raise HTTPException(status_code=404, detail="no such broker")
        return syslog_gate.Settings.stored(await store.get_meta(syslog_gate.meta_key(broker_id)))

    async def _save(broker_id: int, settings: syslog_gate.Settings) -> None:
        await store.set_meta(syslog_gate.meta_key(broker_id), settings.document())

    def _build(row: dict[str, Any]) -> syslogpack.Message:
        fault, clear = syslog_gate.oids(row["id"])
        try:
            return syslogpack.build(fault, clear, row)
        except syslogpack.TemplateError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None

    @route.get("/api/brokers/{broker_id}/syslog", dependencies=guarded)
    async def broker_syslog(broker_id: int) -> dict[str, Any]:
        """This broker's newest lines that are no alarm, and its own messages."""
        async with store.reading():
            settings = await _settings(broker_id)
            lines = await store.syslog_recent(broker_id)
        return {"messages": list(settings.messages), "lines": lines}

    @route.post("/api/brokers/{broker_id}/syslog/try", dependencies=guarded)
    async def try_message(broker_id: int, body: SyslogMessageIn) -> dict[str, Any]:
        """Which of the lines kept a message would have raised or cleared. Nothing is saved."""
        message = _build(body.row(body.id or 1))
        async with store.reading():
            await _settings(broker_id)
            lines = await store.syslog_recent(broker_id, TRIED)
        found = []
        for line in lines:
            hit = syslog_gate.read([message], line["text"])
            if hit is not None:
                found.append({"id": line["id"], "kind": hit[1], "named": hit[2], "n": line["n"]})
        return {
            "tried": len(lines),
            "raise": sum(1 for f in found if f["kind"] == "raise"),
            "clear": sum(1 for f in found if f["kind"] == "clear"),
            "found": found[:_SHOWN],
        }

    @route.post("/api/brokers/{broker_id}/syslog/messages")
    async def save_message(
        broker_id: int,
        body: SyslogMessageIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Make a syslog message an alarm of this broker, or change one."""
        async with write_txn():
            settings = await _settings(broker_id)
            held = {int(m["id"]): m for m in settings.messages}
            if body.id is not None and body.id not in held:
                raise HTTPException(status_code=404, detail="no such message")
            if body.id is None and len(held) >= syslog_gate.MAX_MESSAGES:
                raise HTTPException(
                    status_code=409,
                    detail=f"at most {syslog_gate.MAX_MESSAGES} messages for one broker",
                )
            # One counter for every broker, never used twice: the number is the alarm's OID.
            message_id = body.id or await store.next_syslog_message()
            row = body.row(message_id)
            message = _build(row)
            held[message_id] = row
            await _save(broker_id, settings.having(held.values()))
            for oid, name, severity in syslogpack.notifications([message]):
                await store.put_class_rule(
                    oid=oid,
                    subtree=False,
                    name=name,
                    severity=severity,
                    vendor=None,
                    source="declared",
                    origin=None,
                    actor=principal.actor,
                )
            await audit_row(
                request,
                principal,
                "ingest.syslog.message",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details={"message": message_id, "name": row["name"], "severity": row["severity"]},
            )
            await engine.lanes.syslog.load(store, engine.lanes.routing)
        return row

    @route.delete("/api/brokers/{broker_id}/syslog/messages/{message_id}")
    async def delete_message(
        broker_id: int,
        message_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, str]:
        """The message raises no more alarms; the ones it raised stay."""
        async with write_txn():
            settings = await _settings(broker_id)
            left = [m for m in settings.messages if int(m["id"]) != message_id]
            if len(left) == len(settings.messages):
                raise HTTPException(status_code=404, detail="no such message")
            await _save(broker_id, settings.having(left))
            await audit_row(
                request,
                principal,
                "ingest.syslog.message.delete",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details={"message": message_id},
            )
            await engine.lanes.syslog.load(store, engine.lanes.routing)
        return {"status": "deleted"}

    @route.get("/api/elements/{ne_id}/syslog")
    async def element_syslog(
        ne_id: int, principal: auth.Principal = Depends(security)
    ) -> list[dict[str, Any]]:
        """What this element wrote that is no alarm, newest first."""
        scope = await scope_for(principal)
        async with store.reading():
            ne = await store.get_ne(ne_id) if scope.allows_ne(ne_id) else None
            if ne is None:
                raise HTTPException(status_code=404, detail="no such NE")
            return await store.syslog_of([(int(ne["broker_id"]), str(ne["ip"]))])

    @route.get("/api/situations/{sid}/syslog")
    async def situation_syslog(
        sid: int, principal: auth.Principal = Depends(security)
    ) -> list[dict[str, Any]]:
        """What the situation's elements wrote while it happened, oldest first."""
        scope = await scope_for(principal)
        if not await situation_in_scope(sid, scope):
            raise HTTPException(status_code=404, detail="no such situation")
        async with store.reading():
            lines = await store.syslog_around(sid, scope.allows_ne, time.time())
        if lines is None:
            raise HTTPException(status_code=404, detail="no such situation")
        return lines
