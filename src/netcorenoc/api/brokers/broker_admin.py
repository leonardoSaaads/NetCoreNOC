"""A broker's irreversible acts: a new proxy token, and removing it (ADR #511).

Each one cannot be taken back, so each asks the person to prove who they are — username, password
and the authenticator's current code (`stepup_gate.py`) — after the console asked the question in
plain words; a refused confirmation is in the audit log before the refusal. Both are
`brokers.write`, which only an admin with every broker holds (a limited admin has none, ADR #508).

* **A new token** replaces the only thing kept of the old one, its SHA-256: from that moment the
  old token opens nothing — not a batch its proxy kept on disk, not a proxy switched back on.
* **Removing** is for a broker that never received anything; one with history is switched off
  instead. Removed, its row stays — its lane's decider settings and league decisions reference it
  and are append-only — but nothing lists it or routes to it, and its name and port are free.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.brokers.broker_token import issue_token
from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.noc import StepUpOnly
from netcorenoc.crosscutting.identity import auth
from netcorenoc.ingest.wire import snmpconf

_HELD = "it has history — switch it off instead, so its map and its situations stay readable: "


def _what(held: dict[str, int]) -> str:
    """``3 elements, 1 situation`` — what a broker holds, in words."""
    words = [f"{n} {k[:-1] if n == 1 else k}" for k, n in held.items() if n]
    return ", ".join(words)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register a broker's step-up acts on `app`."""
    store, engine, security = ctx.store, ctx.engine, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def _load(broker_id: int) -> dict[str, Any]:
        async with store.reading():
            broker = await store.broker(broker_id)
        if broker is None:
            raise HTTPException(status_code=404, detail="no such broker")
        return broker

    @route.post("/api/brokers/{broker_id}/token")
    async def rotate_token(
        broker_id: int,
        body: StepUpOnly,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """A new token for a proxy broker, after a step-up (ADR #511). Only its SHA-256 was ever
        kept, and it is replaced: from this moment the old token opens nothing — not a batch its
        proxy kept on disk, not a proxy switched back on — and the new one is shown once."""
        broker = await _load(broker_id)
        if broker["intake"] != "proxy":
            raise HTTPException(status_code=409, detail="only a proxy broker has a token")
        outcome = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="token.create",
            object_type="broker_proxy",
            object_id=str(broker_id),
        )
        token, digest, hint = issue_token()
        async with write_txn():
            await store.set_broker_token(broker_id, digest, hint, principal.actor, time.time())
            await audit_row(
                request,
                principal,
                "token.create",
                "ok",
                object_type="broker_proxy",
                object_id=str(broker_id),
                details={
                    "hint": hint,
                    "rotated": True,
                    "previous": broker.get("proxy_token_hint"),
                    **outcome.audit(),
                },
            )
        return {"rotated": True, "token": token, "proxy_token_hint": hint}

    @route.post("/api/brokers/{broker_id}/delete")
    async def delete_broker(
        broker_id: int,
        body: StepUpOnly,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Remove a broker that never received anything, after a step-up (ADR #511); one with
        history is switched off instead, so its map and its situations stay readable. Removed,
        it is listed nowhere, routed to by nothing, and its name and port are free again."""
        broker = await _load(broker_id)
        if broker["is_default"]:
            raise HTTPException(
                status_code=409, detail="the Default broker takes every unclaimed trap: it stays"
            )
        async with store.reading():
            held = await store.broker_history(broker_id)
        if any(held.values()):
            raise HTTPException(status_code=409, detail=_HELD + _what(held))
        outcome = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="config.change",
            object_type="broker",
            object_id=str(broker_id),
        )
        async with write_txn():
            removed = await store.remove_broker(broker_id, actor=principal.actor, now=time.time())
            if not removed:  # it received something meanwhile
                raise HTTPException(status_code=409, detail=_HELD.rstrip(": ") + ".")
            await store.del_meta(snmpconf.broker_meta_key(broker_id))  # ADR #525: its own SNMP
            await audit_row(
                request,
                principal,
                "config.change",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details={"removed": True, "name": broker["name"], **outcome.audit()},
            )
            await engine.load_scorer_config()
        if ctx.runtime is not None:
            ctx.runtime.apply_broker_snmp(broker_id, None)
        return {"deleted": True, "id": broker_id}
