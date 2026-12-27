"""NOC → a case → its ticket in its customer's own desk (ADR #584).

:func:`desks` is the part of a case's detail that shows them: the customer's Jira, ServiceNow or
other, the ticket the case has in each, and what may be done where it has none. One route does it,
`POST …/cases/{sid}/tickets`: with only the plugin's name it asks for a ticket to be opened, which
the outbox does like everything else a plugin is told, so nothing is opened twice; with a ticket's
name or address too, it makes that one the case's.

**The case decides the customer**, as for its plugins (`case_plugins.py`). It is a person's act: an
agent opens one with `noc_use_plugin`, where the plugin was released to do so.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.cases.case_view import actor_of
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.plugins import TicketIn
from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import cases
from netcorenoc.engine.plugins import tickets, values
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.fanout import Owed
from netcorenoc.engine.plugins.live import NotTrustedError
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.outbox import console_address
from netcorenoc.store import Store

NO_SUCH = "no such case"
ASKED = "ticket.asked"
_SHOWN = ("name", "url", "status", "state", "linked_at", "seen_at")


async def desks(
    store: Store, case: dict[str, Any], scope: shaping.Scope, works: bool
) -> list[dict[str, Any]]:
    """The customer's desks as a case shows them, in reading: ``ticket`` is the case's in each, or
    None. Whoever works the case also sees what may be done, ``opens`` and ``links`` (what to type
    to link one), and how the last ticket asked for is going (``asked``)."""
    sid = int(case["situation_id"])
    customer = await store.case_customer(sid)
    if customer is None or not scope.allows_org(customer):
        return []
    found, asked = await store.case_tickets(sid), await store.tickets_asked(sid)
    works = works and str(case["status"]) in cases.LIVE
    out = []
    for row in await store.customer_plugins(customer):
        manifest, its = parse(str(row["document"])), found.get(int(row["id"]))
        if manifest.ticket is None:
            continue
        on = works and row["enabled"] and row["trusted_digest"] == row["digest"]
        if its is None and not on:
            continue
        last, link = asked.get(int(row["id"])), manifest.ticket.link
        typed = manifest.actions[link.do].inputs if link else {}
        out.append(
            {
                "use": row["handle"],
                "name": row["name"],
                "plugin": manifest.id,
                "ticket": None if its is None else {key: its[key] for key in _SHOWN},
                "opens": on and its is None and bool(manifest.rules(ASKED)),
                "links": next((i.about or name for name, i in typed.items()), "") if on else "",
                "asked": None
                if its is not None or last is None or last["status"] not in ("waiting", "failed")
                else {"status": last["status"], "detail": last["detail"]},
            }
        )
    return out


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the act on a case's ticket on `app`."""
    store, security = ctx.store, ctx.security
    route = DeclaredRoutes(app)

    @route.post("/api/noc/cases/{sid}/tickets")
    async def case_ticket(
        sid: int,
        body: TicketIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Open the case's ticket in one of its customer's desks (`use`), or make one there is the
        case's (`ticket`, its name or its address). How each is comes with the case (`desks`)."""
        scope = await ctx.scope_for(principal)
        async with store.reading():
            case = await store.noc_case(sid)
            customer = await store.case_customer(sid)
            row = None
            if customer is not None and scope.allows_org(customer):
                row = await store.customer_plugin_called(customer, body.use)
            address = await console_address(store)
        if case is None or not await ctx.perimeter.situation_in_scope(sid, scope):
            raise HTTPException(status_code=404, detail=NO_SUCH)
        if principal.is_token:
            raise HTTPException(status_code=403, detail="an agent does it with noc_use_plugin")
        if str(case["status"]) not in cases.LIVE:
            raise HTTPException(status_code=409, detail="the case is over")
        manifest = None if row is None else parse(str(row["document"]))
        if row is None or manifest is None or manifest.ticket is None or not row["enabled"]:
            raise HTTPException(status_code=404, detail="this customer has no such desk")
        plugin_id, name = int(row["id"]), ""
        if body.ticket is not None:
            told, actor = values.of_case(case, row, address), actor_of(principal)
            try:
                name = await tickets.link(store, row, sid, body.ticket, told, actor)
            except NotTrustedError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except CallError as exc:
                raise HTTPException(status_code=409 if exc.again else 400, detail=str(exc)) from exc
        async with ctx.write_txn():
            if body.ticket is None:
                now = time.time()
                last = (await store.tickets_asked(sid)).get(plugin_id)
                if plugin_id in await store.case_tickets(sid):
                    raise HTTPException(status_code=409, detail="the case has its ticket there")
                if last is not None and last["status"] == "waiting":
                    raise HTTPException(status_code=409, detail="it is being opened")
                if not manifest.rules(ASKED):
                    raise HTTPException(status_code=400, detail=f"{row['name']} opens no ticket")
                await store.outbox_add([Owed(plugin_id, sid, f"{ASKED}:{now}", (ASKED,), {})], now)
            await ctx.perimeter.audit_row(
                request,
                principal,
                "noc.plugin.ticket",
                "ok",
                object_type="plugin",
                object_id=str(plugin_id),
                details={
                    "customer": customer,
                    "plugin": body.use,
                    "situation": sid,
                    "act": "open" if body.ticket is None else "link",
                    **({"ticket": name} if name else {}),
                },
            )
        async with store.reading():
            return {"desks": await desks(store, case, scope, works=True)}
