"""NOC → Integrations: the systems the NOC tells about its cases (ADRs #579-#582).

`config.read` to see them and `config.write` to change them, as every other setting of the
appliance. Three rules:

* **What cannot be reached is not stored.** A new destination, and one whose address or token
  changes, gets a test message first; if it is refused, the answer is that system's reason and
  nothing is saved.
* **A secret goes in and never comes out.** It is sealed for its own destination
  (`catalogue.binding`); no answer, audit row or log line holds it.
* **The network is touched outside ``store.lock``**, in a worker thread.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from typing import Any, NoReturn

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.integrations import (
    IntegrationFindIn,
    IntegrationIn,
    IntegrationPatchIn,
    IntegrationSwitchIn,
)
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.integrations import catalogue, notice, outbox
from netcorenoc.engine.integrations.model import (
    Connection,
    IntegrationError,
    Kind,
    SendError,
    Sent,
)

#: The notices the history shows.
HISTORY = 50
NO_SUCH = "no such integration"
_SHOWN = (
    "id",
    "kind",
    "name",
    "config",
    "place",
    "events",
    "min_priority",
    "customers",
    "names",
    "enabled",
    "version",
    "sent_at",
    "error",
    "error_at",
    "next_at",
    "updated_at",
    "updated_by",
)
_HEARD = ("events", "min_priority", "customers", "names")


def _refuse(status: int, why: str) -> NoReturn:
    raise HTTPException(status_code=status, detail=why)


def _kind(kind_id: str) -> Kind:
    kind = catalogue.KINDS.get(kind_id)
    if kind is None:
        _refuse(400, "that kind of integration does not exist")
    return kind


def _config(kind: Kind, given: Mapping[str, str]) -> dict[str, str]:
    try:
        return catalogue.clean_config(kind, given)
    except IntegrationError as exc:
        _refuse(400, str(exc))


def _secrets(kind: Kind, given: Mapping[str, str]) -> dict[str, str]:
    try:
        return catalogue.clean_secrets(kind, given)
    except IntegrationError as exc:
        _refuse(400, str(exc))


def _opened(row: Mapping[str, Any]) -> Connection:
    try:
        return outbox.opened(row)
    except VaultError:
        _refuse(409, "its secret does not open with the keys in use: type it again")


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the integrations' routes on `app`."""
    store, security, guarded = ctx.store, ctx.security, ctx.guarded
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def audited(
        request: Request,
        principal: auth.Principal,
        act: str,
        integration_id: int | None,
        outcome: str = "ok",
        **details: Any,
    ) -> None:
        """One row in the caller's transaction; never a secret, nor an address holding one."""
        await audit_row(
            request,
            principal,
            f"noc.integration.{act}",
            outcome,
            object_type="integration",
            object_id=None if integration_id is None else str(integration_id),
            details=details,
        )

    async def found(integration_id: int) -> dict[str, Any]:
        async with store.reading():
            row = await store.integration(integration_id)
        if row is None:
            _refuse(404, NO_SUCH)
        return row

    async def shown(integration_id: int) -> dict[str, Any]:
        row = await found(integration_id)
        return {k: row[k] for k in _SHOWN}

    async def checked(name: str, customers: list[int] | None, but: int | None = None) -> None:
        """The name is free and the customers exist."""
        async with store.reading():
            holder = await store.integration_named(name)
            known = {int(o["id"]) for o in await store.list_organizations()}
        if holder not in (None, but):
            _refuse(409, "another integration has that name")
        if customers is not None and set(customers) - known:
            _refuse(400, "customers: no such customer")

    async def tried(
        request: Request,
        principal: auth.Principal,
        kind: Kind,
        connection: Connection,
        name: str,
        integration_id: int | None = None,
    ) -> Sent:
        """Send the test message; the other side's refusal is the answer, and is audited."""
        error: str | None = None
        sent = Sent()
        try:
            sent = await asyncio.to_thread(kind.send, connection, notice.test(name, time.time()))
        except SendError as exc:
            error = str(exc)
        async with write_txn():
            await audited(
                request,
                principal,
                "test",
                integration_id,
                "ok" if error is None else "error",
                kind=kind.id,
                name=name,
                error=error,
            )
        if error is not None:
            _refuse(502, error)
        return sent

    @route.get("/api/noc/integrations", dependencies=guarded)
    async def integrations() -> dict[str, Any]:
        """Every destination and how it is doing, the kinds there are, and the customers to choose
        from. ``address`` is the console's own, which a notice links to; empty when none is set."""
        async with store.reading():
            rows = await store.integrations()
            waiting = await store.deliveries_waiting()
            organizations = await store.list_organizations()
            address = await outbox.console_address(store)
        return {
            "integrations": [
                {**{k: row[k] for k in _SHOWN}, "waiting": waiting.get(int(row["id"]), 0)}
                for row in rows
            ],
            **catalogue.describe(),
            "customers": [{"id": o["id"], "name": o["name"]} for o in organizations],
            "address": address,
        }

    @route.post("/api/noc/integrations")
    async def add_integration(
        body: IntegrationIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Add a destination, once it has taken a test message."""
        kind = _kind(body.kind)
        config, secrets = _config(kind, body.config), _secrets(kind, body.secrets)
        await checked(body.name, body.customers)
        ref = catalogue.new_ref()
        sent = await tried(request, principal, kind, Connection(ref, config, secrets), body.name)
        sealed = secretbox.current().seal(catalogue.binding(ref, kind.id), secrets)
        fields = {
            "name": body.name,
            "config": dict(sent.config or config),
            "place": sent.place,
            **{k: getattr(body, k) for k in _HEARD},
        }
        async with write_txn():
            if await store.integration_named(body.name) is not None:
                _refuse(409, "another integration has that name")
            new = await store.integration_add(
                ref, kind.id, sealed, fields, time.time(), principal.actor
            )
            heard = {k: getattr(body, k) for k in _HEARD}
            what = {"kind": kind.id, "name": body.name, "place": sent.place}
            await audited(request, principal, "create", new, **what, **heard)
        return await shown(new)

    @route.post("/api/noc/integrations/find")
    async def find_places(
        body: IntegrationFindIn, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Where the destination could write: the chats a Telegram bot is in."""
        kind = _kind(body.kind)
        if kind.find is None:
            _refuse(400, f"{kind.label} cannot list where to write")
        if body.integration_id is not None and body.secrets is None:
            row = await found(body.integration_id)
            if row["kind"] != kind.id:
                _refuse(404, NO_SUCH)
            secrets = _opened(row).secrets
        else:
            secrets = _secrets(kind, body.secrets or {})
        try:
            places = await asyncio.to_thread(kind.find, Connection("", {}, secrets))
        except SendError as exc:
            _refuse(502, str(exc))
        link = places.link
        return {
            "found": [{"value": p.value, "label": p.label} for p in places.found],
            "link": None if link is None else {"label": link[0], "url": link[1]},
        }

    @route.post("/api/noc/integrations/{integration_id}")
    async def change_integration(
        integration_id: int,
        body: IntegrationPatchIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Change a destination. A new address or token is tried first; what it hears is not."""
        row = await found(integration_id)
        kind = _kind(str(row["kind"]))
        config, place, sealed = _config(kind, body.config), str(row["place"]), None
        await checked(body.name, body.customers, but=integration_id)
        if config != row["config"] or body.secrets:
            typed = body.secrets or {}
            every = {f.name for f in kind.fields if f.secret} <= set(typed)
            held = _secrets(kind, typed if every else {**_opened(row).secrets, **typed})
            connection = Connection(str(row["ref"]), config, held)
            sent = await tried(request, principal, kind, connection, body.name, integration_id)
            config, place = dict(sent.config or config), sent.place
            sealed = secretbox.current().seal(catalogue.binding(connection.ref, kind.id), held)
        fields = {
            "name": body.name,
            "config": config,
            "place": place,
            **{k: getattr(body, k) for k in _HEARD},
        }
        async with write_txn():
            if await store.integration_named(body.name) not in (None, integration_id):
                _refuse(409, "another integration has that name")
            if not await store.integration_change(
                integration_id, body.version, fields, sealed, time.time(), principal.actor
            ):
                _refuse(409, "someone else changed it meanwhile: reload and try again")
            changed = [k for k, v in fields.items() if v != row[k]]
            await audited(
                request,
                principal,
                "update",
                integration_id,
                name=body.name,
                changed=changed,
                secret_changed=bool(body.secrets),
                **{k: fields[k] for k in _HEARD if k in changed},
            )
        return await shown(integration_id)

    @route.post("/api/noc/integrations/{integration_id}/enabled")
    async def switch_integration(
        integration_id: int,
        body: IntegrationSwitchIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Switch a destination on or off. On, it hears what happens from now."""
        row = await found(integration_id)
        async with write_txn():
            if await store.integration_switch(
                integration_id, body.enabled, time.time(), principal.actor
            ):
                act = "enable" if body.enabled else "disable"
                await audited(request, principal, act, integration_id, name=row["name"])
        return await shown(integration_id)

    @route.post("/api/noc/integrations/{integration_id}/delete")
    async def remove_integration(
        integration_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, str]:
        """Remove a destination, with its secret and its history."""
        row = await found(integration_id)
        async with write_txn():
            await store.integration_remove(integration_id)
            await audited(
                request, principal, "delete", integration_id, kind=row["kind"], name=row["name"]
            )
        return {"status": "deleted"}

    @route.post("/api/noc/integrations/{integration_id}/test")
    async def test_integration(
        integration_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, str]:
        """Send a test message there now, and say what the other side answered. One that arrives
        ends a wait: what the destination is owed goes at once."""
        row = await found(integration_id)
        kind = _kind(str(row["kind"]))
        await tried(request, principal, kind, _opened(row), str(row["name"]), integration_id)
        async with write_txn():
            await store.integration_did_well(integration_id)
        return {"status": "sent"}

    @route.get("/api/noc/integrations/{integration_id}/deliveries", dependencies=guarded)
    async def integration_deliveries(integration_id: int) -> dict[str, Any]:
        """The last notices of a destination: what each was about, and how it ended."""
        await found(integration_id)
        async with store.reading():
            return {"deliveries": await store.deliveries(integration_id, HISTORY)}

    @route.post("/api/noc/integrations/{integration_id}/deliveries/{delivery_id}/again")
    async def send_again(
        integration_id: int,
        delivery_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, str]:
        """Put a notice that was given up on back in the outbox."""
        async with write_txn():
            if not await store.outbox_again(integration_id, delivery_id, time.time()):
                _refuse(409, "that notice is not one that failed")
            await audited(request, principal, "resend", integration_id, delivery=delivery_id)
        return {"status": "waiting"}
