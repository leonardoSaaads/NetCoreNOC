"""What the routes of a customer's plugins share: who may do what, and one in hand (ADR #581).

Who may do what, beyond the capability each route requires:

* **Trusting one is an admin's, in person** (`plugins.trust`; never a token's): an admin limited to
  this customer, or one of the whole appliance. Switching one on again is the same yes.
* **An editor** drafts one, tries what NetCoreNOC ships, and switches one off: a stop is cheap to
  grant. One that was trusted is changed by an editor only when its ``editors`` switch says so, and
  a change to what was trusted stops it until an admin says yes again.
* **A document nobody has trusted runs for nobody who could not trust it.** Trying one sends its
  secrets where it says.
* ``inside``, reaching a private address, is the appliance's network: an admin of all of it.
"""

from __future__ import annotations

import asyncio
from typing import Any, NoReturn

from fastapi import HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.customers import plugin_view as view
from netcorenoc.api.customers.customer_view import visible_customer
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.plugins import live, official
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.manifest import parse

#: The deliveries a plugin's page shows.
HISTORY = 40
NO_SUCH = "no such plugin"
NOT_TRUSTED = "an admin of this customer trusts it first"
Row = dict[str, Any]


def refuse(status: int, why: str) -> NoReturn:
    raise HTTPException(status_code=status, detail=why)


class PluginDesk:
    """A customer's plugins as one caller may see and use them."""

    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.store = ctx, ctx.store

    def may(self, request: Request, principal: auth.Principal, row: Row | None) -> dict[str, bool]:
        holds = request.state.capabilities
        trusts = "plugins.trust" in holds and not principal.is_token
        writes = "plugins.write" in holds
        draft = row is None or row["trusted_digest"] is None
        return {
            "trust": trusts,
            "change": trusts or (writes and (draft or bool(row and row["editors"]))),
            "remove": trusts or (writes and draft),
            "stop": writes,
            "inside": trusts and "config.write" in holds,
        }

    async def found(self, customer_id: int, plugin_id: int, principal: auth.Principal) -> Row:
        await visible_customer(self.ctx, principal, customer_id)
        async with self.store.reading():
            row = await self.store.customer_plugin(customer_id, plugin_id)
        if row is None:
            refuse(404, NO_SUCH)
        return row

    async def audited(
        self,
        request: Request,
        principal: auth.Principal,
        act: str,
        customer_id: int,
        plugin_id: int | None,
        outcome: str = "ok",
        **details: Any,
    ) -> None:
        """One row in the caller's transaction; never a secret, nor an address that holds one."""
        await self.ctx.perimeter.audit_row(
            request,
            principal,
            f"noc.plugin.{act}",
            outcome,
            object_type="plugin",
            object_id=None if plugin_id is None else str(plugin_id),
            details={"customer": customer_id, **details},
        )

    async def shown(self, request: Request, principal: auth.Principal, row: Row) -> Row:
        """The plugin, whole, as this caller sees it; what it was told, about the cases they may."""
        plugin_id, customer_id = int(row["id"]), int(row["organization_id"])
        scope = await self.ctx.scope_for(principal)
        async with self.store.reading():
            now = await self.store.customer_plugin(customer_id, plugin_id)
            waiting = await self.store.deliveries_waiting(customer_id)
            told = await self.store.deliveries(plugin_id, HISTORY)
        if now is None:
            refuse(404, NO_SUCH)
        seen: dict[int, bool] = {}
        for sid in {int(d["situation_id"]) for d in told if d["situation_id"] is not None}:
            seen[sid] = await self.ctx.perimeter.situation_in_scope(sid, scope)
        told = [d for d in told if d["situation_id"] is None or seen[int(d["situation_id"])]]
        return view.detail(now, waiting.get(plugin_id, 0), self.may(request, principal, now), told)

    def runs(self, request: Request, principal: auth.Principal, row: Row) -> live.Live:
        """The plugin, ready, for a person to try: what they may trust, what is trusted already, or
        what NetCoreNOC ships."""
        manifest = parse(str(row["document"]))
        free = self.may(request, principal, row)["trust"] or (
            self.may(request, principal, row)["change"] and official.is_official(manifest)
        )
        try:
            return live.opened(row, untrusted=free)
        except live.NotTrustedError:
            refuse(403, NOT_TRUSTED)
        except CallError as exc:
            refuse(409, str(exc))

    async def asked(self, row: Row, what: Any, *given: Any) -> Any:
        """Something that touches the network; the other side's refusal is the answer."""
        try:
            return await asyncio.to_thread(what, *given)
        except CallError as exc:
            if exc.moved:
                async with self.ctx.write_txn():
                    config = {**row["config"], **exc.moved}
                    await self.store.plugin_moved(int(row["id"]), int(row["version"]), config)
                refuse(409, "it moved there, and its new address is kept: try again")
            refuse(502, str(exc))
