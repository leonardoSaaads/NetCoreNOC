"""What a broker hears besides traps (ADRs #605, #606, #608).

Traps are what a device decides to say. A broker can also ask its elements whether they are there
— a device that is switched off sends no trap — and an admin says here how often, after how many
lost answers its silence is an alarm, or not at all; for one element alone, on that element. And it
can take their syslog, on the port their traps come to: whether, how serious a line has to be, and
how many a second (the lines and the messages themselves are `broker_syslog.py`'s). And it can read,
over SNMP, which of its elements are wired to which.

`config.read` to see and `config.write` to change, admin-only: switching this off can hide an
outage. Every change is audited.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.brokers import ElementWatchIn, SignalsIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import wiring as cabling
from netcorenoc.engine.operate import syslog_gate
from netcorenoc.engine.watch import reach
from netcorenoc.store.network.reach import STATES


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register a broker's signal routes on `app`."""
    store, engine, security = ctx.store, ctx.engine, ctx.security
    guarded, watch, wiring = ctx.guarded, ctx.watch, ctx.wiring
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def _broker(broker_id: int) -> dict[str, Any]:
        broker = await store.broker(broker_id)
        if broker is None:
            raise HTTPException(status_code=404, detail="no such broker")
        return broker

    async def _syslog(broker_id: int) -> syslog_gate.Settings:
        return syslog_gate.Settings.stored(await store.get_meta(syslog_gate.meta_key(broker_id)))

    async def _wiring(broker: dict[str, Any]) -> dict[str, Any] | None:
        """How its wiring is read; ``None`` when nothing here can: its devices are behind a proxy
        and no credential leaves the appliance."""
        broker_id = int(broker["id"])
        if broker["intake"] == "proxy":
            return None
        elements = await store.wiring_elements(broker_id, cabling.KINDS)
        last = json.loads(await store.get_meta(cabling.last_key(broker_id)) or "{}")
        return {
            "on": cabling.on(await store.get_meta(cabling.meta_key(broker_id))),
            "waiting": wiring.waiting(broker_id),
            "elements": len(elements),
            "readable": sum(bool(e["readable"]) for e in elements),
            "cables": await store.cable_count(broker_id, cabling.SOURCE),
            "at": last.get("at"),
            "read": last.get("read", 0),
            "strangers": last.get("strangers", []),
            "failed": [
                {"ne_id": e["id"], "device": e["label"] or e["ip"], "why": why}
                for e in elements
                if (why := last.get("failed", {}).get(str(e["id"])))
            ],
        }

    async def _view(broker: dict[str, Any]) -> dict[str, Any]:
        broker_id = int(broker["id"])
        policy = reach.Policy.stored(await store.get_meta(reach.meta_key(broker_id)))
        syslog = await _syslog(broker_id)
        states = Counter(e["state"] for e in (await store.reach_of(broker_id)).values())
        return {
            "broker_id": broker_id,
            "watch": {
                "on": policy.on,
                "every_s": policy.every_s,
                "after": policy.after,
                **{state: states[state] for state in STATES},
            },
            "syslog": {
                "on": syslog.on,
                "level": syslog.level,
                "per_s": syslog.per_s,
                "messages": len(syslog.messages),
                "counts": engine.lanes.syslog.counts(broker_id),
            },
            "wiring": await _wiring(broker),
        }

    @route.get("/api/brokers/{broker_id}/signals", dependencies=guarded)
    async def broker_signals(broker_id: int) -> dict[str, Any]:
        """How this broker's elements are asked, and how many answer."""
        async with store.reading():
            return await _view(await _broker(broker_id))

    @route.post("/api/brokers/{broker_id}/signals")
    async def set_broker_signals(
        broker_id: int,
        body: SignalsIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Change what is given, down to each field; the rest stays as it is."""
        given: dict[str, dict[str, Any]] = body.model_dump(exclude_none=True, exclude_unset=True)
        async with write_txn():
            broker = await _broker(broker_id)
            if "watch" in given:
                kept = reach.Policy.stored(await store.get_meta(reach.meta_key(broker_id)))
                policy = replace(kept, **given["watch"])
                await store.set_meta(reach.meta_key(broker_id), policy.document())
            if "syslog" in given:
                settings = replace(await _syslog(broker_id), **given["syslog"])
                await store.set_meta(syslog_gate.meta_key(broker_id), settings.document())
                await engine.lanes.syslog.load(store, engine.lanes.routing)
            if "wiring" in given:
                if broker["intake"] == "proxy":
                    raise HTTPException(status_code=409, detail="its devices are behind a proxy")
                key = cabling.meta_key(broker_id)
                reads = given["wiring"].get("on", cabling.on(await store.get_meta(key)))
                await store.set_meta(key, json.dumps({"lldp": reads}))
                if reads and given["wiring"].get("now"):
                    wiring.ask(broker_id)
            await audit_row(
                request,
                principal,
                "ingest.signals",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details=given,
            )
            out = await _view(broker)
        watch.stale()
        return out

    @route.post("/api/elements/{ne_id}/watch")
    async def watch_element(
        ne_id: int,
        body: ElementWatchIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Whether this element's silence is an alarm; what is raised already stays to be closed."""
        async with write_txn():
            if await store.get_ne(ne_id) is None:
                raise HTTPException(status_code=404, detail="no such NE")
            await store.reach_watch(ne_id, body.on)
            await audit_row(
                request,
                principal,
                "ingest.watch",
                "ok",
                object_type="ne",
                object_id=str(ne_id),
                details={"on": body.on},
            )
        watch.stale()
        return {"ne_id": ne_id, "on": body.on}
