"""Each broker's own SNMP policy: what its devices' traps may be (ADR #525).

The SNMP versions, communities and SNMPv3 users a network's equipment uses are that network's: one
customer's community is not another's, and an admin narrows one broker without touching the rest.
So SNMP lives on a broker's page, not in the global Settings.

* **The Default broker's policy is the appliance's** (`config.snmp`, `settings/snmp.py`): reading or
  saving it here is the same as `/api/snmp`.
* **Any other broker follows the Default broker's** until an admin gives it its own — so an install
  that narrowed SNMP before brokers had their own stays exactly as narrow. Its own is stored under
  `config.snmp.broker.<id>`; "follow the Default's again" removes it.
* The receiver decodes with what *any* broker accepts; the engine applies the broker's own part
  once the trap's broker is known (`engine/operate/snmp_gate.py`), and counts what it refused.

`config.read` to see and `config.write` to change, admin-only like `/api/snmp`. Every change is
audited with names and protocols, never a secret; a community is stored as its keyed hash and a
passphrase as its RFC 3414 master key, exactly as the Default broker's are.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models import SnmpIn
from netcorenoc.api.settings import snmp as shared
from netcorenoc.crosscutting.identity import auth
from netcorenoc.ingest.wire import snmpconf


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register a broker's SNMP routes on `app`."""
    store, engine, security, guarded = ctx.store, ctx.engine, ctx.security, ctx.guarded
    runtime, audit_row, write_txn = ctx.runtime, ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def _broker(broker_id: int) -> dict[str, Any]:
        broker = await store.broker(broker_id)
        if broker is None:
            raise HTTPException(status_code=404, detail="no such broker")
        return broker

    async def _default() -> snmpconf.SnmpPolicy:
        stored = await store.get_meta(snmpconf.META_KEY)
        return snmpconf.from_document(stored)[0] if stored else snmpconf.DEFAULT_POLICY

    async def _own(broker_id: int) -> tuple[snmpconf.SnmpPolicy | None, list[str]]:
        """A broker's own policy and what is wrong with the stored one; (None, []) when it has
        none. A broken stored one is not applied — the broker follows the Default's meanwhile."""
        text = await store.get_meta(snmpconf.broker_meta_key(broker_id))
        if not text:
            return None, []
        policy, problems = snmpconf.from_document(text)
        return (None, problems) if problems else (policy, [])

    async def _own_policies() -> dict[int, snmpconf.SnmpPolicy]:
        if runtime is not None:
            return dict(runtime.broker_snmp)
        from netcorenoc.engine.operate.snmp_gate import stored_broker_policies

        return await stored_broker_policies(store)

    @route.get("/api/brokers/{broker_id}/snmp", dependencies=guarded)
    async def get_broker_snmp(broker_id: int) -> dict[str, Any]:
        """What this broker accepts, whose policy that is, and what it refused since start."""
        async with store.reading():
            broker = await _broker(broker_id)
            default = await _default()
            own, problems = (None, []) if broker["is_default"] else await _own(broker_id)
            names = {int(b["id"]): str(b["name"]) for b in await store.brokers()}
        effective = default if broker["is_default"] or own is None else own
        refused = dict(engine.lanes.snmp.refused.get(broker_id, {}))
        if broker["is_default"] and runtime is not None:
            refused = {**runtime.refusals(), **refused}  # the receiver's own refusals are its
        return {
            **shared.view(effective),
            **shared.protocols(),
            "broker_id": broker_id,
            "is_default": bool(broker["is_default"]),
            "own": bool(broker["is_default"]) or own is not None,
            "follows": None if broker["is_default"] or own is not None else names.get(1, "Default"),
            "problems": problems,
            "refusals": refused,
        }

    @route.post("/api/brokers/{broker_id}/snmp")
    async def set_broker_snmp(
        broker_id: int,
        body: SnmpIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Give this broker its own policy (or change it). A community or user kept is one the
        page showed: its own, or the Default broker's while it followed that one."""
        shared.check_body(body)
        async with store.reading():
            broker = await _broker(broker_id)
            own = None if broker["is_default"] else (await _own(broker_id))[0]
            current = own if own is not None else await _default()
        users = await shared.hashed_users(body, current)
        key = snmpconf.META_KEY if broker["is_default"] else snmpconf.broker_meta_key(broker_id)
        if not broker["is_default"]:
            appliance_wide = {"time_window": current.time_window, "forwarders": []}
            body = body.model_copy(update=appliance_wide)  # the Default broker's (ADR #546)
        async with write_txn():
            policy = await shared.compose(store, body, current, users)
            await shared.clashes(store, policy, broker_id, await _own_policies())
            await store.set_meta(key, snmpconf.to_document(policy))
            await audit_row(
                request,
                principal,
                "snmp.config.change",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details={**shared.audit_details(policy), "own": True},
            )
            await engine.lanes.snmp.load(store)
        if runtime is not None:
            if broker["is_default"]:
                runtime.apply_snmp(policy)
            else:
                runtime.apply_broker_snmp(broker_id, policy)
        return {"status": "saved", "own": True, "follows": None, **shared.view(policy)}

    @route.post("/api/brokers/{broker_id}/snmp/follow")
    async def follow_default_snmp(
        broker_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Drop this broker's own policy: it follows the Default broker's again."""
        async with store.reading():
            broker = await _broker(broker_id)
        if broker["is_default"]:
            raise HTTPException(
                status_code=409, detail="the Default broker's policy is the one the others follow"
            )
        async with write_txn():
            await store.del_meta(snmpconf.broker_meta_key(broker_id))
            await audit_row(
                request,
                principal,
                "snmp.config.change",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details={"own": False},
            )
            await engine.lanes.snmp.load(store)
            default = await _default()
        if runtime is not None:
            runtime.apply_broker_snmp(broker_id, None)
        return {"status": "saved", "own": False, "follows": "Default", **shared.view(default)}
