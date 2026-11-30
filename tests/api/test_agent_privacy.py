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
from test_customer_access import _estate

from netcorenoc.engine.noc import agent_loop, case_loop
from netcorenoc.store import Store

import authutil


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
