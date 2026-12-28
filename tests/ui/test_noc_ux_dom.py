"""The NOC's overview, its case list's filters, the customer update's send, and the vault's AI
providers in the DOM harness (ADRs #470, #471).

Driven against route tables captured from the real server, so what is asserted is what the console
does with what the appliance really sends:

* the Overview counts Queue, Working and Pending from `/api/noc/overview`, and each tile opens the
  cases it counts;
* the case list's severity chips ask the server for exactly those cases, in the address;
* the customer update ends in **Send customer update** (ADR #478), which posts the saved update
  with the version it was read at, and says it went to the case feed — email not connected yet;
  an incomplete update is refused with what it lacks;
* the vault offers a card per AI provider, each opening its own short form; a new device
  credential starts from the kinds' cards;
* an agent's post keeps a name with underscores whole (ADR #534).
"""

from __future__ import annotations

import re
import time
from typing import Any

from netcorenoc.engine.noc import case_loop
from netcorenoc.store import Store

import authutil
import domdriver
import uifixtures
import util
from domdriver import dom_test


async def _tables(store: Store) -> tuple[dict[str, dict[str, Any]], int]:
    """Each role's captured table with one critical case taken by the editor, and its reads."""
    _engine, _queue, app = await authutil.make_env(store)
    async with store.lock:
        sid = await store.create_situation(time.time(), None)
        alarm = await store.ingest(util.event(device="10.0.0.1", ts=time.time()))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.conn.execute("UPDATE situation SET severity='critical' WHERE id=?", (sid,))
        await store.promote_situation(sid, time.time(), "promote")
        await store.noc_case_open(sid, time.time())  # ADR #480
        await store.commit()
    await case_loop.tick(store)
    editor = await authutil.client_as(app, "editor")
    try:
        assert (await editor.post(f"/api/noc/cases/{sid}/take")).status_code == 200
    finally:
        await editor.aclose()
    async with store.lock:
        # ADR #481: the case touches a customer, whose book holds its credentials and email.
        cid = await store.create_organization("Acme", "acme", 1.0)
        await store.set_ne_organization(await store.ne_id("10.0.0.1", 1.0), cid)
        await store.commit()
    tables = {role: await uifixtures.capture(app, role) for role in ("editor", "admin")}
    for role in tables:
        client = await authutil.client_as(app, role)
        try:
            for path in (
                f"/api/noc/cases/{sid}",
                f"/api/noc/cases/{sid}/feed",
                "/api/noc/cases?view=working",
                "/api/noc/cases?view=queue&priority=critical",
                f"/api/noc/customers/{cid}",
                f"/api/noc/customers/{cid}/mail",
                f"/api/noc/secrets?customer_id={cid}",
            ):
                tables[role][path] = {"status": 200, "json": (await client.get(path)).json()}
        finally:
            await client.aclose()
    tables["customer"] = cid  # type: ignore[assignment]
    tables["app"] = app  # type: ignore[assignment]
    return tables, sid


def _render(routes: dict[str, Any], where: str) -> dict[str, Any]:
    return domdriver.run_scenario("render", {"routes": routes, "navigate": where})


def _act(routes: dict[str, Any], where: str, **params: Any) -> dict[str, Any]:
    return domdriver.run_scenario("submitForm", {"routes": routes, "navigate": where, **params})


@dom_test
async def test_the_overview_counts_the_three_states_and_opens_them(store: Store) -> None:
    tables, _sid = await _tables(store)
    seen = _render(tables["editor"], "#/noc")
    assert "GET /api/noc/overview" in seen["requestPaths"]
    for word in ('"Queue"', '"Working"', '"Pending"', '"By tier"', '"NOC team"', '"By priority"'):
        assert word in seen["dump"], word
    assert (
        ".nov-tile.nov-tile-working" in seen["dump"]
        and 'aria-label="Working: 1 case. Open them."' in seen["dump"]
    ), "a tile opens the cases it counts"
    assert '"Who holds what"' in seen["dump"]


@dom_test
async def test_a_severity_filter_in_the_address_asks_the_server_for_those_cases(
    store: Store,
) -> None:
    tables, _sid = await _tables(store)
    seen = _render(tables["editor"], "#/cases?view=queue&priority=critical")
    assert "GET /api/noc/cases?view=queue&priority=critical" in seen["requestPaths"]
    assert '"Severity"' in seen["dump"] and '"Level"' in seen["dump"]
    assert ".cf-chip.cf-critical.on" in seen["dump"], "the chosen chip says it is on"
    assert '"Clear filters"' in seen["dump"]


@dom_test
async def test_send_customer_update_posts_the_saved_update_and_says_where_it_went(
    store: Store,
) -> None:
    tables, sid = await _tables(store)
    routes = dict(tables["editor"])
    version = routes[f"/api/noc/cases/{sid}"]["json"]["version"]
    routes[f"POST /api/noc/cases/{sid}/customer-update"] = {
        "status": 200,
        "json": {"id": 9, "sent": True, "email": False},
    }
    result = _act(routes, f"#/cases/{sid}", click=["Customer update", "Send customer update"])
    posts = [r for r in result["sent"] if r["method"] == "POST"]
    assert [r["path"] for r in posts] == [f"/api/noc/cases/{sid}/customer-update"]
    assert posts[0]["body"] == {"version": version}, "what is sent is what was read"
    assert ".send-note" in result["dump"] and "posted to the case feed" in result["dump"]
    # The real server refuses an incomplete update, and the form shows its sentence.
    refused = dict(tables["editor"])
    refused[f"POST /api/noc/cases/{sid}/customer-update"] = {
        "status": 409,
        "json": {"detail": "complete the customer update first: title, description"},
    }
    result = _act(refused, f"#/cases/{sid}", click=["Customer update", "Send customer update"])
    assert "complete the customer update first" in result["dump"]


@dom_test
async def test_the_vault_offers_each_ai_provider_and_a_card_per_device_kind(
    store: Store,
) -> None:
    tables, _sid = await _tables(store)
    # ADR #590: the AI providers' keys are set in Config; the tab they had under Agents opens it.
    assert _render(tables["admin"], "#/agents?tab=providers")["hash"] == "#/providers"
    shown = _render(tables["admin"], "#/providers")
    for name in ("Anthropic", "OpenAI", "Google AI Studio", "xAI", "Meta", "Ollama"):
        assert f'"{name}"' in shown["dump"], name
    assert ".brand-tile" in shown["dump"]
    opened = _act(tables["admin"], "#/providers", click=["Connect"])
    assert '"Connect Anthropic"' in opened["dump"] and "Get a key" in opened["dump"]
    assert not [r for r in opened["sent"] if r["method"] == "POST"], "opening it stores nothing"
    # ADR #481: a device credential is stored from its customer's Access tab.
    cid = tables["customer"]
    picker = _act(tables["admin"], f"#/customers/{cid}/access", click=["New credential"])
    assert "What does this credential open?" in picker["dump"]
    for kind in ("SFTP", "Telnet — username and password", "API token"):
        assert f'"{kind}"' in picker["dump"], kind
    assert '"Anthropic — Claude"' not in picker["dump"], "an AI key belongs to no customer"
    # ADR #507: Access holds the hosts' logins; the mailbox is set up on the Email tab.
    for kind in ("SMTP", "IMAP — mailbox"):
        assert f'"{kind}"' not in picker["dump"], kind


@dom_test
async def test_the_overview_says_what_the_agents_still_need(store: Store) -> None:
    """ADR #478, #490: with no AI provider, agent or device credential, the overview shows the
    three panels — a customer, the agents, the cases — each step in words and a link to where it
    is done. ADR #491: until the first case reaches the NOC; after it, no panel at all. ADR #502:
    as the Broker's before its first trap, the panels are the whole screen until then — set up or
    not — and the overview the whole screen after."""
    tables, _sid = await _tables(store)
    routes = dict(tables["admin"])
    overview = routes["/api/noc/overview"]["json"]
    assert overview["setup"]["first_case"], "the fixture's NOC has its case"
    after = _render(routes, "#/noc")
    assert '"Get the NOC working, in three steps"' not in after["dump"], "gone with the first case"
    assert ".nov-states" in after["dump"], "the overview, once there is a case"
    before = {**overview, "setup": {**overview["setup"], "first_case": False}}
    routes["/api/noc/overview"] = {**routes["/api/noc/overview"], "json": before}
    seen = _render(routes, "#/noc")
    assert '"Get the NOC working, in three steps"' in seen["dump"]
    for step in (
        "Add your first customer",
        "Set up the agents",
        "All set — work the cases",
        "An AI provider",
        "An agent hired",
        "One agent is the entry point",
    ):
        assert f'"{step}"' in seen["dump"], step
    assert seen["dump"].count(".fr-cta") == 3, "each step links to where it is done"
    assert ".nov-states" not in seen["dump"], "no empty overview under the panels"
    ready = {**before, "setup": {**before["setup"], "ready": True}}
    routes["/api/noc/overview"] = {**routes["/api/noc/overview"], "json": ready}
    waiting = _render(routes, "#/noc")
    assert '"Ready — waiting for the first case"' in waiting["dump"], "set up, still the panels"
    assert ".nov-states" not in waiting["dump"]


@dom_test
async def test_in_a_container_a_local_ollama_is_proposed_on_the_docker_host(store: Store) -> None:
    """ADR #478: inside a container 127.0.0.1 is the container itself, so the Ollama card proposes
    host.docker.internal (which docker-compose.yml maps to the host) and says why."""
    tables, _sid = await _tables(store)
    routes = dict(tables["admin"])
    vault = routes["/api/noc/secrets"]["json"]
    ollama = [p for p in vault["catalogue"]["providers"] if p["id"] == "ollama"]
    catalogue = {**vault["catalogue"], "providers": ollama, "in_container": True}
    routes["/api/noc/secrets"] = {"status": 200, "json": {**vault, "catalogue": catalogue}}
    seen = _act(routes, "#/providers", click=["Connect"])
    assert '"Connect Ollama"' in seen["dump"] and '"Where it runs"' in seen["dump"]
    assert "host.docker.internal" in seen["dump"], "the Docker host, not the container"
    assert "127.0.0.1 is the container itself" in seen["dump"]
    assert not [r for r in seen["sent"] if r["method"] == "POST"], "opening it stores nothing"


#: A routine for the DOM test below: one SSH check, then the queue or a resolve.
ROUTINE: dict[str, Any] = {
    "name": "Port down",
    "match": {"trap_oids": ["1.3.6.1.4.1"]},
    "start": "port",
    "steps": {
        "port": {
            "do": {"ssh": {"command": "show interfaces"}},
            "next": [{"if": {"contains": "up"}, "go": "clear"}, {"go": "noc"}],
        },
        "clear": {"end": "resolve", "cause": "cleared_before_isolation", "solution": "Up."},
        "noc": {"end": "queue", "note": "Still down."},
    },
}


@dom_test
async def test_a_customer_has_its_routines_beside_its_book(store: Store) -> None:
    """ADR #501: a customer's page has a Routines tab — its routines and the shared ones, one
    opened with its versions (who wrote each, why, how its runs ended) — and a lead writes a new
    one for that customer from there."""
    tables, _sid = await _tables(store)
    cid = tables["customer"]
    admin = await authutil.client_as(tables["app"], "admin")
    try:
        made = await admin.post(
            "/api/noc/playbooks", json={"document": ROUTINE, "customer_id": cid}
        )
        assert made.status_code == 200, made.text
        pid = made.json()["id"]
        better = await admin.post(
            f"/api/noc/playbooks/{pid}",
            json={"document": ROUTINE, "customer_id": cid, "note": "Checks the port first"},
        )
        assert better.status_code == 200, better.text
        routes = dict(tables["admin"])
        for path in (f"/api/noc/playbooks?customer_id={cid}", f"/api/noc/playbooks/{pid}"):
            routes[path] = {"status": 200, "json": (await admin.get(path)).json()}
    finally:
        await admin.aclose()
    seen = _render(routes, f"#/customers/{cid}/routines/{pid}")
    for words in (
        "Routines",
        "Acme's routines",
        "Shared with every customer",
        "Port down",
        "How it improved",
        "Checks the port first",
        "First version",
    ):
        assert f'"{words}"' in seen["dump"], words
    assert "New routine" in seen["dump"], "a lead writes one for this customer from here"
    assert '"Running now"' in seen["dump"], "the newest version is the one that runs"


@dom_test
async def test_an_agents_name_with_underscores_is_not_read_as_emphasis(store: Store) -> None:
    """ADR #534, seen live: an agent wrote `noc_check_playbook` bare, and its post read "noc
    *check* playbook". An underscore emphasises only outside a word, as in CommonMark."""
    tables, sid = await _tables(store)
    editor = await authutil.client_as(tables["app"], "editor")
    said = "Checked with noc_check_playbook and saved it: the routine is _valid_."
    try:
        body = {"body": said, "visibility": "internal"}
        posted = await editor.post(f"/api/noc/cases/{sid}/feed", json=body)
        assert posted.status_code == 200, posted.text
        feed = (await editor.get(f"/api/noc/cases/{sid}/feed")).json()
    finally:
        await editor.aclose()
    post = next(p for p in feed["posts"] if p["body"] == said)
    post["author"] = {"kind": "agent", "name": "Gemini", "agent_id": 1}  # drawn as an agent's
    routes = dict(tables["editor"])
    routes[f"/api/noc/cases/{sid}/feed"] = {"status": 200, "json": feed}
    dump = _render(routes, f"#/cases/{sid}")["dump"]
    assert '"Checked with noc_check_playbook and saved it: the routine is"' in dump
    body = dump[dump.index("Checked with") :]
    assert body.split("<em>", 1)[1].split('"')[1] == "valid", "emphasis outside a word still is"


@dom_test
async def test_an_address_that_names_no_record_says_so_and_leads_to_the_list(store: Store) -> None:
    """ADR #591: an old link — a case, a customer or a broker that is gone — was a line of red text
    or a server's 404 with *Try again*, and a situation's was nothing at all."""
    tables, _sid = await _tables(store)
    routes = tables["admin"]
    for where, api, detail, back in (
        ("#/cases/999", "/api/noc/cases/999", "no such case", "All cases"),
        ("#/customers/999", "/api/noc/customers/999", "no such customer", "All customers"),
        ("#/agents/999", "/api/noc/agents/999?days=14", "no such agent", "All agents"),
        ("#/brokers/999", "/api/brokers/999", "no such broker", "All brokers"),
    ):
        gone = {**routes, api: {"status": 404, "json": {"detail": detail}}}
        dump = _render(gone, where)["dump"]
        assert ".state.state-empty" in dump and f'"{back}"' in dump, where
        assert "No such" in dump and "Try again" not in dump, where
    lost = {"status": 404, "json": {"detail": "no such situation"}}
    dump = _render({**routes, "/api/situations/999": lost}, "#/situations/999")["dump"]
    words = " ".join(re.findall(r'"([^"]*)"', dump))
    assert re.search(r"Situation # ?999 is not here", words)
