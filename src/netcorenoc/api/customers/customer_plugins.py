"""NOC → a customer → its plugins: listed, added and changed (ADRs #579-#583).

**A plugin is one customer's.** Every route names the customer, every read and write carries its
number (`store/plugins/plugins.py`), and one outside the caller's scope is the 404 of one that does
not exist. Who may do what is `plugin_desk.py`'s; trusting and running one, `plugin_runs.py`'s.

A secret goes in and never comes out: no answer, audit row or log line holds one.
"""

from __future__ import annotations

import asyncio
import secrets as entropy
import time
from collections.abc import Mapping
from typing import Any

from fastapi import Depends, FastAPI, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.customers import plugin_view as view
from netcorenoc.api.customers.customer_view import visible_customer
from netcorenoc.api.customers.plugin_desk import PluginDesk, Row, refuse
from netcorenoc.api.models.plugins import (
    PluginCheckIn,
    PluginIn,
    PluginPatchIn,
)
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.plugins import live, official, settings, trust, use
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import Manifest
from netcorenoc.engine.plugins.yamldoc import DocumentError

#: The most plugins one customer has.
MOST = 40


def _parsed(document: str) -> Manifest:
    try:
        return parse(document)
    except DocumentError as exc:
        refuse(400, f"line {exc.line}: {exc}" if exc.line else str(exc))


def _settled(
    row: Row, manifest: Manifest, given: Mapping[str, Any] | None
) -> tuple[dict[str, Any], dict[str, str]]:
    """The settings and secrets a change leaves: what was given over what was there, and nothing
    of a field the document no longer has."""
    try:
        held = live.secrets_of(row)
    except VaultError:
        held = {}  # under a key no longer held: every secret is typed again
    old: dict[str, Any] = {**row["config"], **held}
    kept: dict[str, Any] = {}
    for name, value in old.items():
        try:
            plain, secret = settings.clean(manifest, {name: value})
        except settings.SettingError:
            continue  # the document asks for something else there now
        kept |= plain | secret
    try:
        settings.clean(manifest, given or {})
        return settings.clean(manifest, {**kept, **(given or {})})
    except settings.SettingError as exc:
        refuse(400, str(exc))


def _handle(manifest: Manifest, others: list[Row]) -> str:
    """What routines and agents call it: its document's id, numbered when another has that one."""
    taken = {str(p["handle"]) for p in others}
    names = [manifest.id, *(f"{manifest.id[:36]}-{n}" for n in range(2, MOST + 2))]
    return next(name for name in names if name not in taken)


def _where(row: Row) -> list[str]:
    """The hosts a plugin reaches as it is stored; none when its secrets do not open."""
    try:
        held = live.secrets_of(row)
    except VaultError:
        return []
    return view.reached(parse(str(row["document"])), row["config"], held)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register these routes on `app`."""
    store, security, write_txn = ctx.store, ctx.security, ctx.write_txn
    route, desk = DeclaredRoutes(app), PluginDesk(ctx)
    base = "/api/noc/customers/{customer_id}/plugins"

    @route.get(base)
    async def plugins(
        customer_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """A customer's plugins and how each is doing; what routines and agents may use of them;
        the ones NetCoreNOC ships to choose from, and the document "Create your own" opens with."""
        await visible_customer(ctx, principal, customer_id)
        async with store.reading():
            rows = await store.customer_plugins(customer_id)
            waiting = await store.deliveries_waiting(customer_id)
            usable = await use.available(store, customer_id)
        return {
            "plugins": [view.summary(r, waiting.get(int(r["id"]), 0)) for r in rows],
            "usable": usable,
            "catalogue": view.catalogue(),
            "starter": official.starter(),
            "may": desk.may(request, principal, None),
        }

    @route.post(base)
    async def add_plugin(
        customer_id: int,
        body: PluginIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Add one as a draft: it does nothing until an admin trusts it."""
        await visible_customer(ctx, principal, customer_id)
        if (body.shipped is None) == (body.document is None):
            refuse(400, "give one of shipped and document")
        document = body.document
        if body.shipped is not None:
            known = official.shipped().get(body.shipped)
            if known is None:
                refuse(400, "NetCoreNOC ships no such plugin")
            document = known[0]
        manifest = _parsed(str(document))
        if body.place not in manifest.places:
            refuse(400, f"this plugin is for {' and '.join(manifest.places)} (its `for`)")
        now, actor = time.time(), principal.actor
        fields: Row = {
            "ref": f"plg_{entropy.token_hex(8)}",
            "place": body.place,
            "name": manifest.name,
            "document": document,
            "config": {},
            "tools": {},
            "digest": trust.digest(manifest, view.reached(manifest, {}, {})),
        }
        async with write_txn():
            others = await store.customer_plugins(customer_id)
            if len(others) >= MOST:
                refuse(409, f"a customer has at most {MOST} plugins")
            fields["handle"] = _handle(manifest, others)
            new = await store.plugin_add(customer_id, fields, now, actor)
            if new is None:
                refuse(409, "someone else added one meanwhile: try again")
            await desk.audited(
                request,
                principal,
                "create",
                customer_id,
                new,
                plugin=manifest.id,
                handle=fields["handle"],
                official=official.is_official(manifest),
            )
        return await desk.shown(request, principal, {"id": new, "organization_id": customer_id})

    @route.post(f"{base}/check")
    async def check_plugin(
        customer_id: int, body: PluginCheckIn, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Check a document without storing it: the screen it draws and what it does, or what is
        wrong and on which line."""
        await visible_customer(ctx, principal, customer_id)
        try:
            manifest = await asyncio.to_thread(parse, body.document)
        except DocumentError as exc:
            return {"valid": False, "error": str(exc), "line": exc.line}
        return {
            "valid": True,
            **view.described(manifest),
            "hosts": view.reached(manifest, {}, {}),
            "offers": trust.offers(manifest, {}),
        }

    @route.get(f"{base}/{{plugin_id}}")
    async def plugin(
        customer_id: int,
        plugin_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """One plugin: its document, the screen it draws, what it reaches and does, which secrets
        are set (never what they hold), and the last things it was told."""
        return await desk.shown(
            request, principal, await desk.found(customer_id, plugin_id, principal)
        )

    @route.post(f"{base}/{{plugin_id}}")
    async def change_plugin(
        customer_id: int,
        plugin_id: int,
        body: PluginPatchIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Change its document, its settings or its name. A change to what was trusted — what the
        document says, or a host it sends to — switches it off until an admin trusts it again."""
        row = await desk.found(customer_id, plugin_id, principal)
        allowed = desk.may(request, principal, row)
        if not allowed["change"]:
            refuse(403, "an admin of this customer changes it, or lets editors do it")
        if body.editors is not None and not allowed["trust"]:
            refuse(403, "whether editors may change it is an admin's to say")
        if body.inside is not None and body.inside != row["inside"] and not allowed["inside"]:
            refuse(403, "reaching a private address is for an admin of the whole appliance")
        document = body.document
        if body.shipped:
            known = official.shipped().get(parse(str(row["document"])).id)
            if known is None or document is not None:
                refuse(400, "shipped is for a plugin NetCoreNOC ships, without a document")
            document = known[0]
        manifest = _parsed(document or str(row["document"]))
        config, held = _settled(row, manifest, body.settings)
        where = view.reached(manifest, config, held)
        fields: Row = {
            "config": config,
            "sealed": secretbox.current().seal(settings.binding(customer_id, str(row["ref"])), held)
            if held
            else None,
            "digest": trust.digest(manifest, where),
        }
        if document is not None:
            fields["document"] = document
            if row["name"] == parse(str(row["document"])).name:
                fields["name"] = manifest.name  # nobody gave it another here
        if manifest.mcp is None:
            fields["tools"] = {}
        if row["inside"] and not allowed["inside"] and where != _where(row):
            # An address inside was allowed for the hosts it had, and those are not these.
            fields["inside"] = False
        for name in ("name", "editors", "inside"):
            if (value := getattr(body, name)) is not None:
                fields[name] = value
        async with write_txn():
            if row["trusted_digest"] is None and document is not None:
                # Nobody was let use it yet, so nothing calls it by what the draft was called.
                others = await store.customer_plugins(customer_id)
                fields["handle"] = _handle(manifest, [p for p in others if p["id"] != plugin_id])
            if not await store.plugin_change(
                customer_id, plugin_id, body.version, fields, time.time(), principal.actor
            ):
                refuse(409, "someone else changed it meanwhile: reload and try again")
            plain = {k: v for k, v in (body.settings or {}).items() if k in manifest.fields}
            await desk.audited(
                request,
                principal,
                "update",
                customer_id,
                plugin_id,
                name=fields.get("name", row["name"]),
                changed=[k for k in ("name", "document", "editors", "inside") if k in fields],
                settings=sorted(plain),
                stopped=bool(row["enabled"]) and fields["digest"] != row["trusted_digest"],
            )
        return await desk.shown(request, principal, row)

    @route.post(f"{base}/{{plugin_id}}/remove")
    async def remove_plugin(
        customer_id: int,
        plugin_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, str]:
        """Remove it, with its secrets and its history."""
        row = await desk.found(customer_id, plugin_id, principal)
        if not desk.may(request, principal, row)["remove"]:
            refuse(403, "an admin of this customer removes it")
        async with write_txn():
            await store.plugin_remove(customer_id, plugin_id)
            await desk.audited(
                request, principal, "remove", customer_id, plugin_id, name=row["name"]
            )
        return {"status": "removed"}
