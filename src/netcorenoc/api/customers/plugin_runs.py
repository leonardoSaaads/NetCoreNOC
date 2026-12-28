"""A customer's plugin, trusted and at work: read before it is trusted, switched, tried (ADR #581).

Trusting one is saying yes to exactly what was read: the caller sends back the digests `…/look`
answered, and anything that changed meanwhile is a refusal. The network is touched in a worker
thread, outside ``store.lock``.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.customers import plugin_view as view
from netcorenoc.api.customers.plugin_desk import NOT_TRUSTED, PluginDesk, Row, refuse
from netcorenoc.api.models.plugins import (
    PluginAgainIn,
    PluginFindIn,
    PluginSwitchIn,
    PluginTrustIn,
)
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.plugins import live, official, settings, template, trust, values
from netcorenoc.engine.plugins.manifest import parse


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register these routes on `app`."""
    store, security, write_txn = ctx.store, ctx.security, ctx.write_txn
    route, desk = DeclaredRoutes(app), PluginDesk(ctx)
    base = "/api/noc/customers/{customer_id}/plugins"

    @route.post(f"{base}/{{plugin_id}}/find")
    async def find_choices(
        customer_id: int,
        plugin_id: int,
        body: PluginFindIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """What a field accepts, asked of the other side: the groups a Telegram bot is in."""
        row = await desk.found(customer_id, plugin_id, principal)
        plugin = desk.runs(request, principal, row)
        if body.field not in plugin.manifest.find:
            refuse(400, "that field has nothing to look for")
        choices, empty = await desk.asked(row, plugin.choices, body.field)
        return {"found": [{"value": v, "label": words} for v, words in choices], "empty": empty}

    async def offered(row: Row, plugin: live.Live) -> tuple[Row, dict[str, Any]]:
        """``(its MCP server's tools now, what a yes to it would allow)``."""
        manifest = plugin.manifest
        tools = await desk.asked(row, plugin.server_tools)
        where = view.reached(manifest, row["config"], plugin.secrets)
        return tools, {
            "digest": trust.digest(manifest, where),
            "tools": view.tools_digest(tools),
            "hosts": where,
            "facts": trust.facts(manifest),
            "offers": trust.offers(manifest, tools),
            "official": official.is_official(manifest),
            "missing": settings.missing(manifest, row["config"], set(plugin.secrets)),
        }

    @route.post(f"{base}/{{plugin_id}}/look")
    async def look_plugin(
        customer_id: int,
        plugin_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """What trusting it now would allow: the hosts it sends to, what it learns of a case, and
        what routines and agents could use — the tools of its MCP server asked for now."""
        row = await desk.found(customer_id, plugin_id, principal)
        _tools, answer = await offered(row, desk.runs(request, principal, row))
        return answer

    @route.post(f"{base}/{{plugin_id}}/trust")
    async def trust_plugin(
        customer_id: int,
        plugin_id: int,
        body: PluginTrustIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Trust exactly what `…/look` answered, and switch it on. ``released`` names what routines
        and agents may use; refused when anything changed since it was read."""
        row = await desk.found(customer_id, plugin_id, principal)
        if principal.is_token:
            refuse(403, "a plugin is trusted by a person, signed in")
        tools, now = await offered(row, desk.runs(request, principal, row))
        if now["missing"]:
            refuse(409, f"fill in {', '.join(now['missing'])} first")
        if (body.digest, body.tools) != (now["digest"], now["tools"]):
            refuse(409, "it changed since you read it: read it again")
        released = [o["name"] for o in now["offers"] if o["name"] in body.released]
        if len(released) != len(set(body.released)):
            refuse(400, "released: it offers no such action")
        async with write_txn():
            if not await store.plugin_trust(
                customer_id,
                plugin_id,
                body.digest,
                tools,
                released,
                time.time(),
                principal.actor,
            ):
                refuse(409, "it changed since you read it: read it again")
            await desk.audited(
                request,
                principal,
                "trust",
                customer_id,
                plugin_id,
                name=row["name"],
                digest=body.digest,
                hosts=now["hosts"],
                official=now["official"],
                released=released,
            )
        return await desk.shown(request, principal, row)

    @route.post(f"{base}/{{plugin_id}}/switch")
    async def switch_plugin(
        customer_id: int,
        plugin_id: int,
        body: PluginSwitchIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Switch it off, or on again: on, it is told what happens from now."""
        row = await desk.found(customer_id, plugin_id, principal)
        if body.enabled and not desk.may(request, principal, row)["trust"]:
            refuse(403, "an admin of this customer switches it on")
        if body.enabled and trust.state(row) in ("new", "changed"):
            refuse(409, NOT_TRUSTED)
        async with write_txn():
            if await store.plugin_switch(
                customer_id, plugin_id, body.enabled, time.time(), principal.actor
            ):
                act = "enable" if body.enabled else "disable"
                await desk.audited(
                    request, principal, act, customer_id, plugin_id, name=row["name"]
                )
        return await desk.shown(request, principal, row)

    @route.post(f"{base}/{{plugin_id}}/try")
    async def try_plugin(
        customer_id: int,
        plugin_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Run its test now and say what the other side answered. One that works ends a wait."""
        row = await desk.found(customer_id, plugin_id, principal)
        plugin = desk.runs(request, principal, row)
        manifest, now = plugin.manifest, time.time()
        lacking = settings.missing(manifest, row["config"], set(plugin.secrets))
        if lacking:
            refuse(409, f"fill in {', '.join(lacking)} first")
        if manifest.test is None and manifest.mcp is None:
            refuse(400, "this plugin says no way to try it (its `test`)")
        said, error = "", None
        try:
            if manifest.test is None:
                said = f"{len(await desk.asked(row, plugin.server_tools))} tools"
            else:
                more = values.of_test(str(row["name"]), now)
                taken, _saved = await desk.asked(row, plugin.do, manifest.test, more)
                said = template.written(taken.text)[:400]
        except HTTPException as exc:
            error = exc
        async with write_txn():
            if error is None and row["enabled"]:
                await store.plugin_did_well(plugin_id, now)
            await desk.audited(
                request,
                principal,
                "try",
                customer_id,
                plugin_id,
                "ok" if error is None else "error",
                name=row["name"],
                error=None if error is None else str(error.detail),
            )
        if error is not None:
            raise error
        return {"ok": True, "text": said}

    @route.post(f"{base}/{{plugin_id}}/again")
    async def deliver_again(
        customer_id: int,
        plugin_id: int,
        body: PluginAgainIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Put something it could not deliver back in its queue, from where it stopped; or, with no
        delivery, read its inventory now instead of at its next hour."""
        row = await desk.found(customer_id, plugin_id, principal)
        async with write_txn():
            if body.delivery_id is None:
                if parse(str(row["document"])).inventory is None or trust.state(row) == "off":
                    refuse(409, "it has no inventory to read now")
                await store.plugin_stock_again(plugin_id)
            elif not await store.outbox_again(plugin_id, body.delivery_id, time.time()):
                refuse(409, "that one is not one it gave up on")
            await desk.audited(
                request,
                principal,
                "again",
                customer_id,
                plugin_id,
                name=row["name"],
                delivery=body.delivery_id,
            )
        return await desk.shown(request, principal, row)
