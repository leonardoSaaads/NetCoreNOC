"""A customer's plugins, as the console draws them (ADRs #579, #581, #583).

The screen comes from a document, so each test hands the console what the server makes of a real
one — a shipped plugin or a customer's own — and reads what a person would see and send.
"""

from __future__ import annotations

import time
from typing import Any

from netcorenoc.api.customers import plugin_view as view
from netcorenoc.engine.plugins import official, trust
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.store import Store

import domdriver
import uifixtures
from domdriver import dom_test

API = "/api/noc/customers/1/plugins"
HERE = "#/customers/1"
ADMIN = dict.fromkeys(("trust", "change", "remove", "stop", "inside"), True)
EDITOR = {"trust": False, "change": True, "remove": True, "stop": True, "inside": False}
OWN = """
plugin: 1
id: panel
name: Panel
version: "1.0"
about: Shows <img src=x> cases on the wall.
for: [communications]
fields:
  url: {label: Address, type: url}
  key: {label: Key, secret: true}
  html: {label: HTML formatting, type: switch, default: true}
actions:
  tell:
    label: Tell it
    inputs: {text: What to say}
    offer: true
    request: {url: "{url}", headers: {X-Key: "{key}"}, json: {text: "{text}"}}
on:
  case.opened:
    - {do: tell, with: {text: "{case.title}"}}
test: {do: tell, with: {text: hello}}
"""


def _row(document: str, **over: Any) -> dict[str, Any]:
    manifest = parse(document)
    return {
        "id": 7,
        "ref": "plg_0",
        "organization_id": 1,
        "place": manifest.places[0],
        "handle": manifest.id,
        "name": manifest.name,
        "document": document,
        "config": {},
        "tools": {},
        "released": [],
        "inside": False,
        "editors": False,
        "digest": "d1",
        "trusted_digest": None,
        "trusted_at": None,
        "trusted_by": None,
        "enabled": False,
        "error": None,
        "error_at": None,
        "next_at": None,
        "used_at": None,
        "stock": None,
        "version": 1,
        "updated_at": 0.0,
        "updated_by": "admin",
        "sealed": None,
    } | over


NETBOX = {"address": "https://netbox.acme.example"}
ON = {"trusted_digest": "d1", "trusted_at": 1.0, "enabled": True}


async def _routes(
    store: Store, row: dict[str, Any], *, may: dict[str, bool] = ADMIN, role: str = "admin"
) -> dict[str, Any]:
    """The captured routes, with one plugin on the first customer's shelf."""
    manifest = parse(row["document"])
    routes = dict((await uifixtures.all_routes(store))[role])
    detail = view.detail(row, 0, may, [])
    usable = [
        {"use": row["handle"], "plugin": row["name"], **offer}
        for offer in trust.offers(manifest, {})
        if row["enabled"]
    ]
    routes[API] = {
        "plugins": [view.summary(row, 0)],
        "usable": usable,
        "catalogue": view.catalogue(),
        "starter": official.starter(),
        "may": may,
    }
    routes[f"{API}/7"] = detail
    routes[f"POST {API}"] = detail
    routes[f"POST {API}/7"] = {**detail, "missing": []}
    routes[f"POST {API}/check"] = {
        "valid": True,
        **view.described(manifest),
        "hosts": [],
        "offers": [],
    }
    routes[f"POST {API}/7/look"] = {
        "digest": "d1",
        "tools": "t1",
        "hosts": ["panel.example"],
        "facts": trust.facts(manifest),
        "offers": trust.offers(manifest, {}),
        "official": official.is_official(manifest),
        "missing": [],
    }
    routes[f"POST {API}/7/trust"] = view.detail(row | ON, 0, may, [])
    return routes


def _run(routes: dict[str, Any], *steps: list[Any], at: str) -> dict[str, Any]:
    params = {"routes": routes, "at": f"{HERE}/{at}", "steps": list(steps)}
    return domdriver.run_scenario("plugins", params)


def _telegram() -> str:
    return official.shipped()["telegram"][0]


@dom_test
async def test_a_tab_offers_what_ships_for_it_ones_own_and_a_file(store: Store) -> None:
    routes = await _routes(store, _row(_telegram()))
    shown = _run(
        routes,
        ["see", "tab"],
        ["press", "Add plugin"],
        ["see", "adding"],
        ["press", "Slack"],
        at="communications",
    )
    assert "Email" in shown["tab"]["screen"], "email stays the tab's own"
    assert len(shown["tab"]["shelf"]) == 1 and "Not switched on yet" in shown["tab"]["shelf"][0]
    here = [m["name"] for m in view.catalogue() if "communications" in m["places"]]
    assert shown["adding"]["choices"] == [*here, "Create your own", "Import a file"]
    assert {"Telegram", "Slack"} <= set(here) and "MCP server" not in here
    assert shown["posts"] == [
        {"path": API, "body": {"place": "communications", "shipped": "slack"}}
    ]


@dom_test
async def test_the_screen_is_the_documents_and_a_yes_is_to_what_was_read(store: Store) -> None:
    routes = await _routes(store, _row(OWN))
    shown = _run(
        routes,
        ["see", "form"],
        ["type", "Address", "https://panel.example/in"],
        ["type", "Key", "s3cret-key"],
        ["submit", ".plg-form"],
        ["see", "asked"],
        ["submit", ".plg-trust"],
        ["see", "on"],
        at="communications/p7",
    )
    assert shown["form"]["fields"] == ["Address", "Key", "HTML formatting", "Name here"]
    assert "It does nothing yet" in shown["form"]["screen"]
    assert shown["form"]["pictures"] == 0, "a document's words are words"
    asked = shown["asked"]["trust"]
    assert "Do you trust this plugin?" in asked and "Panel is not official." in asked
    assert "panel.example" in asked and "it sees no other customer" in asked and "Tell it" in asked
    saved, _look, yes = shown["posts"]
    assert saved["body"]["settings"]["url"] == "https://panel.example/in"
    assert saved["body"]["settings"]["key"] == "s3cret-key" and saved["body"]["version"] == 1
    assert yes == {
        "path": f"{API}/7/trust",
        "body": {"digest": "d1", "tools": "t1", "released": ["tell"]},
    }
    assert shown["on"]["trust"] is None and "Trusted and on." in shown["on"]["screen"]


@dom_test
async def test_one_that_ships_is_asked_about_too(store: Store) -> None:
    row = _row(_telegram(), config={"chat": "-100"}, trusted_at=1.0, trusted_digest="d0")
    routes = await _routes(store, row)
    routes[f"{API}/7"] = {**routes[f"{API}/7"], "missing": []}
    shown = _run(routes, ["press", "Review"], ["see", "asked"], at="communications/p7")
    assert "It changed since it was trusted" in shown["asked"]["screen"]
    assert "ships with NetCoreNOC" in shown["asked"]["trust"]


@dom_test
async def test_an_inventory_shows_what_it_brought_and_is_read_again(store: Store) -> None:
    """How much of it is here, in figures; and one press reads it now (ADR #608)."""
    document = official.shipped()["netbox"][0]
    stock = {"at": time.time() - 60, "devices": 5, "here": 3, "cables": 4, "circuits": 1}
    routes = await _routes(store, _row(document, **ON, config=NETBOX, stock=stock))
    routes[f"POST {API}/7/again"] = routes[f"{API}/7"]
    shown = _run(routes, ["see", "page"], ["press", "Read now"], at="access/p7")
    said = " ".join(shown["page"]["screen"].split())
    assert "3 of its 5 devices" in said and "4 cables" in said and "1 circuit " in said
    assert shown["posts"] == [{"path": f"{API}/7/again", "body": {}}]


@dom_test
async def test_an_editor_fills_it_in_and_an_admin_says_yes(store: Store) -> None:
    row = _row(OWN, config={"url": "https://panel.example/in"})
    routes = await _routes(store, row, may=EDITOR, role="editor")
    routes[f"{API}/7"] = {**routes[f"{API}/7"], "missing": []}
    shown = _run(routes, ["see", "it"], at="communications/p7")["it"]
    assert "An admin of Default reviews it" in shown["screen"]
    assert not [b for b in shown["buttons"] if "switch on" in b or "review" in b]
    # What was trusted and is not theirs to change says whose it is.
    shut = await _routes(store, row | ON, may=EDITOR | {"change": False}, role="editor")
    shown = _run(shut, ["see", "it"], at="communications/p7")["it"]
    assert "An admin of Default changes this, or lets editors do it." in shown["screen"]


@dom_test
async def test_a_stored_secret_is_never_on_the_screen(store: Store) -> None:
    routes = await _routes(store, _row(OWN, **ON))
    routes[f"{API}/7"] = {**routes[f"{API}/7"], "secrets": ["key"], "missing": []}
    shown = _run(routes, ["see", "it"], at="communications/p7")["it"]
    assert "Saved. Type another to replace it." in shown["screen"]
    assert shown["values"] == ["Panel"]


@dom_test
async def test_a_document_is_checked_and_drawn_while_it_is_written(store: Store) -> None:
    routes = await _routes(store, _row(OWN))
    wrong = {"valid": False, "error": "fields.url.type: one of text, url", "line": 9}
    shown = _run(
        routes,
        ["press", "Document"],
        ["type", "The plugin's document", OWN + "\n"],
        ["tick", 500],
        ["see", "right"],
        ["answer", f"POST {API}/check", wrong],
        ["type", "The plugin's document", OWN.replace("type: url", "type: urll")],
        ["tick", 500],
        ["see", "wrong"],
        at="communications/p7",
    )
    assert shown["right"]["verdict"].startswith("Valid · 3 fields")
    assert shown["right"]["preview"][:2] == ["Address", "Key"]
    assert shown["wrong"]["verdict"] == "Line 9 fields.url.type: one of text, url."


@dom_test
async def test_a_routines_step_uses_a_plugin_and_the_editor_opens_it_again(store: Store) -> None:
    routes = await _routes(store, _row(OWN, **ON))
    routes["POST /api/noc/playbooks"] = {"id": 3}
    shown = _run(
        routes,
        ["press", "New routine"],
        ["choose", "What it does", "plugin"],
        ["see", "step"],
        ["choose", "Plugin and action", "panel tell"],
        ["type", "text", "Checking {ip}"],
        ["type", "Name", "Panel first"],
        ["press", "Add a step"],
        ["submit", ".rt-form"],
        at="routines",
    )
    assert "Panel: Tell it" in shown["step"]["options"]
    made = next(p["body"] for p in shown["posts"] if p["path"] == "/api/noc/playbooks")
    steps = made["document"]["steps"]
    assert steps["step_1"]["do"] == {
        "plugin": {"use": "panel", "action": "tell", "inputs": {"text": "Checking {ip}"}}
    }

    stored = {
        "id": 3,
        "name": "Panel first",
        "customer_id": 1,
        "customer": "Default",
        "tier": 1,
        "version": 1,
        "enabled": True,
        "match": None,
        "timeout_s": 300,
        "description": "",
        "document": made["document"],
        "contract": {"inputs": {}, "results": []},
        "recent_runs": [],
        "versions": [],
    }
    routes["/api/noc/playbooks/3"] = stored
    shown = _run(routes, ["see", "tree"], ["press", "Edit"], ["see", "form"], at="routines/3")
    assert "panel: tell text=Checking {ip}" in shown["tree"]["screen"]
    assert "its plugins act for real" in shown["tree"]["screen"]
    assert "Add a step" in shown["form"]["screen"], "as the form, not as JSON"


@dom_test
async def test_a_read_the_appliance_put_off_is_asked_again(store: Store) -> None:
    routes = await _routes(store, _row(OWN))
    late = {"status": 429, "json": {"detail": "rate limit exceeded"}}
    shown = _run(
        routes | {API: late},
        ["see", "before"],
        ["answer", API, routes[API]],
        ["tick", 1000],
        ["see", "after"],
        at="communications",
    )
    assert shown["before"]["shelf"] == [] and len(shown["after"]["shelf"]) == 1
    assert shown["reads"].count(API) == 2
