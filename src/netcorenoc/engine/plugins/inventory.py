"""A customer's own inventory — NetBox, or any other — read into its network and its book (#608).

**Within the customer.** A device there is an element here only when it has the address, or the
name, of one element **of the plugin's customer**; whatever else the other side lists, another
customer's network is not touched, nor told of. The names of elements nobody named, the cables
between them and the circuits are what is taken; a name, a cable or a circuit a person wrote is
left as it is.

**Read whole, or not at all.** The lists are asked for page by page and nothing is kept until the
last one came: half an inventory would take out the other half's cables. One that lists no device
is a refusal of some kind — a token that sees nothing answers with an empty list — and changes
nothing. A circuit that is no longer there is not removed: its status says so.
"""

from __future__ import annotations

import asyncio
import ipaddress
import time
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.engine.noc import circuits as circuitry
from netcorenoc.engine.plugins import call, live, template
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.live import Live
from netcorenoc.engine.plugins.model import INVENTORY

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["due", "read_once"]

#: Pages and items of one list: a customer's whole network, and an end to a list that has none.
MAX_PAGES, MAX_ITEMS = 1000, 100_000

Rows = list[dict[str, str]]


def due(row: Mapping[str, Any], every: float, now: float) -> bool:
    return now - float((row["stock"] or {}).get("at") or 0.0) >= every


def _page(plugin: Live, name: str, asked: str) -> tuple[Rows, str]:
    """One page of a list, and what the next one is asked with; empty when there is none. Of the
    address the other side gives for it only that is taken: where it is asked for, with the
    customer's token, stays the document's."""
    assert plugin.manifest.inventory is not None
    listing = plugin.manifest.inventory.lists[name]
    data = plugin.ask(listing.request, listing.reading, asked)
    items = call.dig(data, listing.items)
    if not isinstance(items, list):
        raise CallError(f"its {name} are not where the document says")
    rows = [
        {key: _line(call.dig(item, path)) for key, path in listing.take.items()} for item in items
    ]
    needed = [key for key, (must, _about) in INVENTORY[name].items() if must]
    after = urlsplit(template.written(call.dig(data, listing.next))).query if listing.next else ""
    return [row for row in rows if all(row[key] for key in needed)], after


def _line(value: Any) -> str:
    return " ".join(template.written(value).split())[:300]


async def _listed(plugin: Live, name: str) -> Rows:
    """One of its lists, whole."""
    rows: Rows = []
    asked = ""
    seen: set[str] = set()
    for _ in range(MAX_PAGES):
        some, asked = await asyncio.to_thread(_page, plugin, name, asked)
        rows += some
        if not asked or asked in seen:
            return rows
        if len(rows) > MAX_ITEMS:
            break
        seen.add(asked)
        await asyncio.sleep(plugin.manifest.pace)
    raise CallError(f"its {name} are more than {MAX_ITEMS}: ask for fewer")


def _address(text: str) -> str:
    """An address as an inventory writes it, with or without its network's length."""
    try:
        return str(ipaddress.ip_interface(text).ip)
    except ValueError:
        return ""


def _alone(pairs: Sequence[tuple[str, int]]) -> dict[str, int]:
    out: dict[str, set[int]] = {}
    for key, ne_id in pairs:
        if key:
            out.setdefault(key, set()).add(ne_id)
    return {key: min(ids) for key, ids in out.items() if len(ids) == 1}


def _here(devices: Rows, elements: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Which element each device there is; the ones that are none are left out."""
    by_address = _alone([(str(e["ip"]), int(e["id"])) for e in elements])
    names = [(str(e[key] or "").casefold(), int(e["id"])) for e in elements
             for key in ("label", "sys_name")]  # fmt: skip
    by_name = _alone(names)
    out = {}
    for device in devices:
        ne_id = by_address.get(_address(device.get("address", "")))
        if ne_id is None:
            ne_id = by_name.get(device.get("name", "").casefold())
        if ne_id is not None:
            out[device["id"]] = ne_id
    return out


def _cables(links: Rows, here: Mapping[str, int]) -> list[tuple[Any, ...]]:
    out = set()
    for link in links:
        a, z = here.get(link["a"]), here.get(link["z"])
        if a is None or z is None or a == z:
            continue
        ends = sorted([(a, link.get("a_port", "")[:120]), (z, link.get("z_port", "")[:120])])
        out.add((*ends[0], None, *ends[1], None))
    return sorted(out)


def _circuits(lists: Mapping[str, Rows], here: Mapping[str, Mapping[str, Any]]) -> Rows:
    """Its circuits as the book keeps them, each with the hops where it ends."""
    ends: dict[str, Rows] = {}
    names = {d["id"]: d.get("name", "") for d in lists["devices"]}
    for end in lists.get("ends", []):
        ends.setdefault(end["circuit"], []).append(end)
    out = {}
    for one in lists.get("circuits", []):
        path = []
        for end in sorted(ends.get(one["id"], []), key=lambda e: e.get("side", "")):
            element = here.get(end.get("device", ""))
            coordinates = {
                "Device": names.get(end.get("device", ""), ""),
                "Address": str(element["ip"]) if element else "",
                "Port": end.get("port", ""),
            }
            path.append({"site": "", "segment": end.get("side", ""), "fields": coordinates})
        shape = {**{k: v for k, v in one.items() if k != "id"}, "path": path}
        try:
            out[one["designation"]] = circuitry.clean(shape)
        except circuitry.CircuitError:
            continue  # it has no name there: nothing to file it under
    return list(out.values())


async def read_once(store: Store, plugin_id: int) -> int:
    """Read the inventory of one plugin and keep what it says; how many cables it has."""
    async with store.reading():
        row = await store.plugin_live(plugin_id)
        if row is None:
            return 0
        customer = int(row["organization_id"])
        elements = await store.elements_owned([customer])
    plugin = live.opened(row)
    wanted = plugin.manifest.inventory
    if wanted is None:
        return 0
    lists = {name: await _listed(plugin, name) for name in wanted.lists}
    if not lists["devices"]:
        raise CallError("it lists no device: see what its account may read, and what is asked for")
    here = _here(lists["devices"], elements)
    owned = {int(e["id"]): e for e in elements}
    cables = _cables(lists.get("links", []), here)
    book = _circuits(lists, {there: owned[ne_id] for there, ne_id in here.items()})
    named = [
        (here[d["id"]], d["name"][:120])
        for d in lists["devices"]
        if d.get("name") and d["id"] in here and not owned[here[d["id"]]]["label"]
    ]
    now, source, actor = time.time(), f"plugin:{plugin_id}", f"plugin:{row['handle']}"
    async with store.lock:
        # Changed or switched off while it was read: what came is of a document nobody trusts now.
        again = await store.plugin_live(plugin_id)
        if again is None or again["version"] != row["version"]:
            await store.rollback()
            return 0
        kept = await store.cables_said(source, cables, now)
        await store.cables_unsaid(source, now)
        for ne_id, name in dict(named).items():
            await store.set_label("ne", ne_id, name, now)
        filed = await store.circuits_listed(
            customer,
            source,
            [(c, circuitry.search_text(c)) for c in book],
            f"Not in {row['name']}"[:40],
            now,
            actor,
        )
        stock = {
            "at": now,
            "devices": len(lists["devices"]),
            "here": len(set(here.values())),
            "cables": kept,
            "circuits": filed,
        }
        await store.plugin_stocked(plugin_id, stock, now)
        await audit.write_event(
            store,
            ts=now,
            actor=actor,
            role=None,
            source_ip=None,
            action="noc.plugin.inventory",
            outcome="ok",
            object_type="organization",
            object_id=str(customer),
            details={**stock, "named": len(named), "name": row["name"]},
        )
        await store.commit()
    return kept
