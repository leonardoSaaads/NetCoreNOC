"""What a broker reads its own devices with, and whether its customer's NOC may (ADRs #612, #613).

**The broker has its own access, apart from the NOC's vault.** An admin writes it here, on the
broker's page: SNMPv1, v2c or v3, or gNMI — to read, never to change a device. A custodian of the
vault sees none of it, and this page none of the vault.

* **It is written and never read back.** No route returns a secret, not even to who wrote it. A
  secret kept through a change is kept for the same address: moved to another one it would be sent
  to a device it was not written for, so it is asked again.
* **Writing takes a step-up**, as in the vault; switching off does not.
* **The NOC reading through it is agreed by two people.** The admin offers it here; a custodian of
  the customer takes it on the customer's page. Either of them ends it alone, at once.

`config.read` to see and `config.write` to change, admin-only. Every act is audited, never with a
secret in it.
"""

from __future__ import annotations

import ipaddress
import time
from secrets import token_hex
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.brokeraccess import AccessTestIn, BrokerAccessIn, SideIn
from netcorenoc.api.models.noc import StepUpOnly
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sealing import brokeraccess
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.watch import access, interfaces
from netcorenoc.engine.watch.reader import Job

#: A broker has as many as its networks have ways in, and no more than a person can keep.
MAX_ACCESSES = 100
#: The devices one test reads, and how long it waits: behind a proxy, for the proxy's next call.
TESTED, TEST_S = 5, 40.0
_SYS_DESCR, _SYS_NAME = "1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.5.0"
_BOUND = ("host", "port", "protocol_version")


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register a broker's access routes on `app`."""
    store, security, guarded = ctx.store, ctx.security, ctx.guarded
    audit_row, write_txn, reader, ports, wiring = (
        ctx.perimeter.audit_row,
        ctx.write_txn,
        ctx.reader,
        ctx.ports,
        ctx.wiring,
    )
    route = DeclaredRoutes(app)

    async def _broker(broker_id: int) -> dict[str, Any]:
        broker = await store.broker(broker_id)
        if broker is None:
            raise HTTPException(status_code=404, detail="no such broker")
        return broker

    async def _access(broker_id: int, access_id: int) -> dict[str, Any]:
        row = await store.broker_access(broker_id, access_id)
        if row is None:
            raise HTTPException(status_code=404, detail="no such access")
        return row

    async def _view(broker_id: int) -> dict[str, Any]:
        share = await store.broker_share(broker_id)
        return {
            "broker_id": broker_id,
            "accesses": await store.broker_accesses(broker_id),
            "share": {
                "customer": share["customer"],
                "offered": share["offered_at"] is not None,
                "offered_by": share["offered_by"],
                "taken": share["taken_at"] is not None,
                "on": share["on"],
            },
            "collector": await store.broker_collector(broker_id),
            **access.describe(),
        }

    def _meta(body: BrokerAccessIn) -> dict[str, Any]:
        """The row as the form gives it, without the secret."""
        try:
            host = access.clean_host(body.host)
        except access.AccessError as exc:
            raise HTTPException(status_code=400, detail=f"host: {exc}") from exc
        kind = access.KINDS[body.kind]
        return {
            "name": body.name.strip() or kind.label,
            "kind": body.kind,
            "host": host,
            "port": body.port or kind.port,
            "protocol_version": body.version.strip() or kind.versions[0],
            "enabled": body.enabled,
        }

    def _fields(body: BrokerAccessIn, meta: dict[str, Any]) -> dict[str, str]:
        try:
            _version, fields = access.clean(body.kind, meta["protocol_version"], body.fields or {})
        except access.AccessError as exc:
            raise HTTPException(status_code=400, detail=f"fields: {exc}") from exc
        meta["about"] = access.about(body.kind, fields)
        return fields

    async def _audited(
        request: Request, principal: auth.Principal, action: str, broker_id: int, **details: Any
    ) -> None:
        await audit_row(
            request,
            principal,
            action,
            "ok",
            object_type="broker",
            object_id=str(broker_id),
            details=details,
        )

    async def _confirmed(
        request: Request, principal: auth.Principal, given: Any, action: str, broker_id: int
    ) -> dict[str, Any]:
        outcome = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            given,
            action=action,
            object_type="broker",
            object_id=str(broker_id),
        )
        return outcome.audit()

    @route.get("/api/brokers/{broker_id}/access", dependencies=guarded)
    async def broker_access(broker_id: int) -> dict[str, Any]:
        """What this broker reads its devices with — for which address, of which kind, how many of
        its elements each is for and when one last answered — and whether its customer's NOC may
        read through it. Never a secret."""
        async with store.reading():
            await _broker(broker_id)
            return await _view(broker_id)

    @route.post("/api/brokers/{broker_id}/access")
    async def add_broker_access(
        broker_id: int,
        body: BrokerAccessIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Give the broker an access. Takes a step-up."""
        async with store.reading():
            await _broker(broker_id)
            if len(await store.broker_accesses(broker_id)) >= MAX_ACCESSES:
                raise HTTPException(
                    status_code=409, detail=f"a broker has at most {MAX_ACCESSES} accesses"
                )
        meta = _meta(body)
        fields = _fields(body, meta)
        proof = await _confirmed(request, principal, body.stepup, "broker.access.create", broker_id)
        row = {**meta, "broker_id": broker_id, "ref": token_hex(12)}
        row["sealed"] = brokeraccess.sealed(row, fields)
        async with write_txn():
            made = await store.add_broker_access(row, time.time(), principal.actor)
            shown = {k: meta[k] for k in ("name", "kind", *_BOUND)}
            await _audited(
                request, principal, "broker.access.create", broker_id, access=made, **shown, **proof
            )
            out = await _view(broker_id)
        ports.stale()
        wiring.ask(broker_id)  # what nobody could read until now, not hours from now
        return {**out, "id": made}

    @route.post("/api/brokers/{broker_id}/access/{access_id}")
    async def change_broker_access(
        broker_id: int,
        access_id: int,
        body: BrokerAccessIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Change one. Its secret is kept when ``fields`` is left out and it stays at the same
        address and port. Takes a step-up, except to switch it off and change nothing else."""
        async with store.reading():
            row = await _access(broker_id, access_id)
        meta = _meta(body)
        if meta["kind"] != row["kind"]:
            raise HTTPException(status_code=400, detail="kind: add another access instead")
        changed = [k for k in ("name", "enabled", *_BOUND) if meta[k] != row[k]]
        rebound = [k for k in _BOUND if k in changed]
        if body.fields is None and any(k != "protocol_version" for k in rebound):
            raise HTTPException(
                status_code=400,
                detail="fields: write the credential again — it was given for another address",
            )
        proof = {}
        if changed != ["enabled"] or meta["enabled"] or body.fields is not None:
            proof = await _confirmed(
                request, principal, body.stepup, "broker.access.update", broker_id
            )
        new = {**row, **meta}
        if body.fields is not None or rebound:
            try:
                kept = None if body.fields is not None else brokeraccess.opened(row)
            except VaultError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            new["sealed"] = brokeraccess.sealed(new, _fields(body, new) if kept is None else kept)
        async with write_txn():
            if not await store.change_broker_access(new, time.time(), principal.actor):
                raise HTTPException(status_code=409, detail="somebody changed it meanwhile")
            await _audited(
                request,
                principal,
                "broker.access.update",
                broker_id,
                access=access_id,
                changed=changed,
                enabled=new["enabled"],
                secret_replaced=body.fields is not None,
                **proof,
            )
            out = await _view(broker_id)
        ports.stale()
        wiring.ask(broker_id)
        return out

    @route.post("/api/brokers/{broker_id}/access/{access_id}/delete")
    async def delete_broker_access(
        broker_id: int,
        access_id: int,
        body: StepUpOnly,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Remove one, and its secret with it. Takes a step-up."""
        async with store.reading():
            row = await _access(broker_id, access_id)
        proof = await _confirmed(request, principal, body.stepup, "broker.access.delete", broker_id)
        async with write_txn():
            await store.drop_broker_access(broker_id, access_id)
            await _audited(
                request,
                principal,
                "broker.access.delete",
                broker_id,
                access=access_id,
                name=row["name"],
                **proof,
            )
            return await _view(broker_id)

    @route.post("/api/brokers/{broker_id}/access/{access_id}/test")
    async def test_broker_access(
        broker_id: int,
        access_id: int,
        body: AccessTestIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Read the name of up to five of the devices it is for, or of ``ip``, with it and no
        other: directly, or through the broker's proxy."""
        async with store.reading():
            broker = await _broker(broker_id)
            row = await _access(broker_id, access_id)
            devices = await store.broker_devices(broker_id)
        if row["kind"] not in access.SNMP:
            raise HTTPException(status_code=409, detail="gNMI is read by the collector, not here")
        if not row["enabled"]:
            raise HTTPException(status_code=409, detail="it is switched off")
        net = ipaddress.ip_network(row["host"])
        if body.ip is not None:
            try:
                asked = [str(ipaddress.ip_address(body.ip.strip()))]
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="ip: not an address") from exc
            if ipaddress.ip_address(asked[0]) not in net:
                raise HTTPException(status_code=400, detail=f"ip: it is for {row['host']}")
        else:
            asked = [ip for ip in devices if ipaddress.ip_address(ip) in net][:TESTED]
            if not asked and net.num_addresses == 1:
                asked = [row["host"]]
        if not asked:
            raise HTTPException(
                status_code=409, detail="ip: none of the broker's elements is in that network yet"
            )
        jobs = [Job(ip, get=(_SYS_NAME, _SYS_DESCR)) for ip in asked]
        came = await reader.read(broker, jobs, within=TEST_S, only=access_id)
        results = [
            {
                "ip": job.ip,
                "ok": not came[job.id].error,
                "name": interfaces.said(came[job.id].values.get(_SYS_NAME)),
                "about": interfaces.said(came[job.id].values.get(_SYS_DESCR)),
                "error": came[job.id].error,
            }
            for job in jobs
        ]
        async with write_txn():
            await _audited(
                request,
                principal,
                "broker.access.test",
                broker_id,
                access=access_id,
                asked=len(results),
                answered=sum(bool(r["ok"]) for r in results),
            )
        return {"results": results}

    @route.post("/api/brokers/{broker_id}/share")
    async def share_broker(
        broker_id: int,
        body: SideIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Let the NOC of this broker's customer read the devices through it, or stop that. It is
        never given the credentials. Nothing is read until a custodian there turns it on too."""
        async with store.reading():
            await _broker(broker_id)
        proof = (
            await _confirmed(request, principal, body.stepup, "broker.share", broker_id)
            if body.on
            else {}
        )
        async with write_txn():
            await store.share_broker(broker_id, "offered", body.on, time.time(), principal.actor)
            await _audited(request, principal, "broker.share", broker_id, on=body.on, **proof)
            out = await _view(broker_id)
        ports.stale()
        return out
