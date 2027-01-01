"""ADR #515 — an AI agent serves the customers it was hired for, and reads what a person released.

* an agent hired for Claro sees Claro's side of the NOC and Claro's network — Vivo's book, cases,
  situations and brokers are the same 404 as a record that does not exist;
* a case is routed only to an agent that serves its customer: Vivo's waits for another agent or a
  person, and assigning it to Claro's agent by hand is refused;
* within its customer an agent reads a contact, a document or a circuit only once a person released
  it; an agent cannot release one, and closing it again hides it at once;
* changing the agent's customers changes its token's reach in the same commit.
"""

from __future__ import annotations

from typing import Any

import httpx
from test_customer_access import _estate, _person

from netcorenoc.engine.noc import agent_loop, case_loop
from netcorenoc.store import Store

import authutil

#: What a person does to an agent from its page.
ACTS = ("pause", "resume", "invoke")


def _as(app: Any, token: str) -> httpx.AsyncClient:
    client = authutil.new_client(app)
    client.headers["Authorization"] = f"Bearer {token}"
    return client


async def _cases_by_customer(admin: httpx.AsyncClient, store: Store) -> dict[str, int]:
    """Open a case on one situation of each customer; ``{customer name: situation id}``."""
    out: dict[str, int] = {}
    for situation in (await admin.get("/api/situations")).json():
        sid = int(situation["id"])
        async with store.lock:
            await store.promote_situation(sid, 1.0, "promote")
            await store.noc_case_open(sid, 1.0)
            await store.commit()
        case = (await admin.get(f"/api/noc/cases/{sid}")).json()
        out.setdefault(case["customer"]["name"], sid)
    return out


async def test_an_agent_serves_its_customers_and_reads_what_was_released(store: Store) -> None:
    env = await _estate(store)
    app, admin, orgs = env["app"], env["admin"], env["orgs"]
    claro, vivo = orgs["Claro"], orgs["Vivo"]
    hired = await admin.post(
        "/api/noc/agents",
        json={
            "name": "Claro L1",
            "role": "engineer",
            "adapter": "external",
            "entry": True,
            "customers": [claro],
        },
    )
    assert hired.status_code == 200, hired.text
    agent = _as(app, hired.json()["token"])
    assert hired.json()["agent"]["customers"] == [claro]

    names = [c["name"] for c in (await agent.get("/api/noc/customers")).json()["customers"]]
    assert names == ["Claro"]
    assert (await agent.get(f"/api/noc/customers/{vivo}")).status_code == 404
    brokers = {b["name"] for b in (await agent.get("/api/brokers")).json()["brokers"]}
    assert brokers <= {"Claro Nordeste", "Claro Sul"}, brokers

    cases = await _cases_by_customer(admin, store)
    assert set(cases) == {"Claro", "Vivo"}
    await case_loop.tick(store)
    await agent_loop.tick(store)
    claro_case = (await admin.get(f"/api/noc/cases/{cases['Claro']}")).json()
    vivo_case = (await admin.get(f"/api/noc/cases/{cases['Vivo']}")).json()
    assert claro_case["agent"]["name"] == "Claro L1"
    assert vivo_case["agent"] is None, "Vivo's case waits: its only agent serves Claro"
    refused = await admin.post(
        f"/api/noc/cases/{cases['Vivo']}/assign", json={"agent_id": hired.json()["agent"]["id"]}
    )
    assert refused.status_code in (400, 409) and "does not serve" in refused.json()["detail"]
    assert (await agent.get(f"/api/noc/cases/{cases['Vivo']}")).status_code == 404

    contact = await admin.post(
        f"/api/noc/customers/{claro}/contacts",
        json={
            "party": "Claro",
            "party_kind": "customer",
            "escalation_level": 1,
            "name": "Ana NOC",
            "email": "ana@claro.example",
        },
    )
    assert contact.status_code == 200, contact.text
    contact_id = int(contact.json()["id"])
    assert contact.json()["agent_visible"] is False, "closed to agents until a person opens it"

    def reads(book: dict[str, Any]) -> list[str]:
        return [c["name"] for party in book["workbook"] for c in party["contacts"]]

    assert "Ana NOC" not in reads((await agent.get(f"/api/noc/customers/{claro}")).json())
    release = f"/api/noc/customers/{claro}/release"
    body = {"kind": "contact", "item_id": contact_id, "visible": True}
    assert (await agent.post(release, json=body)).status_code == 403, "an agent never releases"
    opened = await admin.post(release, json=body)
    assert opened.status_code == 200 and opened.json()["agent_visible"] is True
    assert "Ana NOC" in reads((await agent.get(f"/api/noc/customers/{claro}")).json())
    await admin.post(release, json={**body, "visible": False})
    assert "Ana NOC" not in reads((await agent.get(f"/api/noc/customers/{claro}")).json())
    elsewhere = await admin.post(
        f"/api/noc/customers/{vivo}/release", json={**body, "visible": True}
    )
    assert elsewhere.status_code == 404, "an item is released by its own customer only"

    # Every customer again: its token reaches Vivo in the same commit.
    changed = await admin.post(
        f"/api/noc/agents/{hired.json()['agent']['id']}",
        json={"version": hired.json()["agent"]["version"], "customers": None},
    )
    assert changed.status_code == 200, changed.text
    assert (await agent.get(f"/api/noc/customers/{vivo}")).status_code == 200
    bad = await admin.post(
        "/api/noc/agents",
        json={"name": "Nobody", "role": "engineer", "adapter": "external", "customers": [99999]},
    )
    assert bad.status_code == 400


async def test_a_person_of_one_customer_neither_stops_nor_counts_what_an_agent_does_for_another(
    store: Store,
) -> None:
    """Found in the lab: someone limited to Claro could pause the agent that works everybody's
    cases, and its page told them how many of Vivo's were open, and how urgent."""
    env = await _estate(store)
    app, admin, orgs = env["app"], env["admin"], env["orgs"]
    job = {"role": "engineer", "adapter": "external", "entry": True}
    hired = {}
    for name, served in (("Everyone's", None), ("Claro's", [orgs["Claro"]])):
        made = await admin.post("/api/noc/agents", json=job | {"name": name, "customers": served})
        assert made.status_code == 200, made.text
        hired[name] = f"/api/noc/agents/{made.json()['agent']['id']}"
    cases = await _cases_by_customer(admin, store)
    for sid in cases.values():
        body = {"agent_id": int(hired["Everyone's"].rsplit("/", 1)[1])}
        assert (await admin.post(f"/api/noc/cases/{sid}/assign", json=body)).status_code == 200
    ana = await _person(store, app, admin, "ana", "editor", [orgs["Claro"]])

    refused = {what: await ana.post(f"{hired["Everyone's"]}/{what}", json={}) for what in ACTS}
    assert {r.status_code for r in refused.values()} == {403}, refused
    assert "customers you do not see" in refused["pause"].json()["detail"]
    for what in ("pause", "resume"):
        own = await ana.post(f"{hired["Claro's"]}/{what}", json={})
        assert own.status_code == 200, own.text

    whole, seen = [(await who.get(hired["Everyone's"])).json() for who in (admin, ana)]
    assert (whole["may_act"], seen["may_act"]) == (True, False)
    assert (whole["agent"]["open_cases"], seen["agent"]["open_cases"]) == (2, 1)
    assert [sum(int(c["n"]) for c in d["activity"]["cases"]) for d in (whole, seen)] == [2, 1]
    listed = (await ana.get("/api/noc/agents")).json()["agents"]
    assert {a["name"]: a["open_cases"] for a in listed} == {"Everyone's": 1, "Claro's": 0}


async def test_whose_a_case_is_is_whose_equipment_it_is_whatever_broker_heard_it(
    store: Store,
) -> None:
    """ADR #586, seen in the browser: Claro's equipment heard by Vivo's broker made a case that said
    Vivo, was kept from Claro's agent, and told a Claro reader the name of Vivo's broker. With one
    element of each it is neither's, and only an agent serving both may work it."""
    env = await _estate(store)
    app, admin, orgs = env["app"], env["admin"], env["orgs"]
    sid = (await _cases_by_customer(admin, store))["Vivo"]
    cur = await store.conn.execute(
        "SELECT DISTINCT a.ne_id FROM situation_alarm m JOIN alarm a ON a.id = m.alarm_id "
        "WHERE m.situation_id = ? ORDER BY 1",
        (sid,),
    )
    elements = [int(r[0]) for r in await cur.fetchall()]
    await case_loop.tick(store)

    async def belongs(ids: list[int], customer: int) -> None:
        for ne in ids:
            body = {"organization_id": customer}
            moved = await admin.post(f"/api/entities/{ne}/organization", json=body)
            assert moved.status_code == 200, moved.text

    async def hire(name: str, customers: list[int]) -> int:
        body = {"name": name, "role": "engineer", "adapter": "external", "customers": customers}
        return int((await admin.post("/api/noc/agents", json=body)).json()["agent"]["id"])

    async def given_to(agent: int) -> str:
        body = {"agent_id": agent}
        answer = await admin.post(f"/api/noc/cases/{sid}/assign", json=body)
        return "taken" if answer.status_code == 200 else str(answer.json()["detail"])

    claros, vivos = await hire("C1", [orgs["Claro"]]), await hire("V1", [orgs["Vivo"]])
    both = await hire("B1", [orgs["Claro"], orgs["Vivo"]])
    viewer = await _person(store, app, admin, "claro-reader", "viewer", [orgs["Claro"]])

    await belongs(elements, orgs["Claro"])
    case = (await admin.get(f"/api/noc/cases/{sid}")).json()
    assert case["customer"]["name"] == "Claro" and case["broker"]["name"] == "Vivo SP"
    seen = await viewer.get(f"/api/noc/cases/{sid}")
    assert seen.status_code == 200 and "Vivo" not in seen.text
    assert await given_to(vivos) == "V1 does not serve Claro's cases"
    assert await given_to(claros) == "taken"

    await belongs(elements[:1], orgs["Vivo"])
    said = {"summaries": {str(orgs["Vivo"]): "For Vivo alone"}}
    assert (await admin.post(f"/api/noc/cases/{sid}", json=said)).status_code == 200
    case = (await admin.get(f"/api/noc/cases/{sid}")).json()
    assert case["customer"] is None and case["customers"] == 2
    assert "Vivo" not in (await viewer.get(f"/api/noc/cases/{sid}")).text
    assert await given_to(claros) == "C1 does not serve every customer in this case"
    assert await given_to(both) == "taken"

    # Closed, it stays whose it was that day, whoever has the element later and once its alarms
    # are pruned.
    for status in ("resolved", "closed"):
        async with store.lock:
            await store.noc_case_move(sid, status, 1.0, "system")
            await store.commit()
    await belongs(elements, orgs["Vivo"])
    assert (await admin.get(f"/api/noc/cases/{sid}")).json()["customers"] == 2


async def test_waking_an_agent_on_a_case_respects_both_the_callers_and_the_agents_customers(
    store: Store,
) -> None:
    """ADR #531, found in the lab: an editor limited to Vivo woke an agent on a **Claro** case with
    `POST /api/noc/agents/{id}/invoke` — 200, and a run queued on a case they cannot even read.
    Another customer's case is now the same 400 as one that does not exist; and an agent is woken
    only on a case of a customer it serves, as `assign` already required (ADR #515)."""
    env = await _estate(store)
    app, admin, orgs = env["app"], env["admin"], env["orgs"]
    cases = await _cases_by_customer(admin, store)
    webhook = {"adapter": "webhook", "adapter_config": {"url": "http://127.0.0.1:9/wake"}}
    anyone = await admin.post(
        "/api/noc/agents", json={"name": "All", "role": "engineer", **webhook}
    )
    claro_only = await admin.post(
        "/api/noc/agents",
        json={"name": "Claro L1", "role": "engineer", **webhook, "customers": [orgs["Claro"]]},
    )
    assert anyone.status_code == 200 and claro_only.status_code == 200, claro_only.text
    every, claro_agent = anyone.json()["agent"]["id"], claro_only.json()["agent"]["id"]

    editor = await _person(store, app, admin, "vivo-editor", "editor", [orgs["Vivo"]])
    try:
        theirs = await editor.post(
            f"/api/noc/agents/{every}/invoke", json={"situation_id": cases["Claro"]}
        )
        missing = await editor.post(f"/api/noc/agents/{every}/invoke", json={"situation_id": 99999})
        assert theirs.status_code == missing.status_code == 400, theirs.text
        assert theirs.json() == missing.json(), "another customer's case reads as no case at all"
        own = await editor.post(
            f"/api/noc/agents/{every}/invoke", json={"situation_id": cases["Vivo"]}
        )
        assert own.status_code == 200 and own.json()["run"]["situation_id"] == cases["Vivo"]
    finally:
        await editor.aclose()

    wrong = await admin.post(
        f"/api/noc/agents/{claro_agent}/invoke", json={"situation_id": cases["Vivo"]}
    )
    assert wrong.status_code == 409 and "does not serve" in wrong.json()["detail"], wrong.text
    right = await admin.post(
        f"/api/noc/agents/{claro_agent}/invoke", json={"situation_id": cases["Claro"]}
    )
    assert right.status_code == 200, right.text
