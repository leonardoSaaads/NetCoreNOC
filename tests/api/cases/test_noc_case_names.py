"""What a case is called while nobody titled it (ADR #622): by its probable root, as the card of
its situation is, on every screen and to every plugin; never by a root its reader may not see."""

from __future__ import annotations

from plugenv import Estate
from plugenv import chat as chat
from plugenv import estate as estate

ROOT = "1.3.6.1.4.1.1271.2.1.1 on 10.0.0.1 (Gi0/1)"


async def _rooted(estate: Estate, device: str = "10.0.0.1", owner: str | None = None) -> int:
    """A case of Acme with a root, `ROOT` at 10.0.0.1; the ``device`` is ``owner``'s if named."""
    sid = await estate.case("Acme", device=device, owner=owner, port="Gi0/1")
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE situation SET derived_name = '10.0.0.1, 10.9.9.9', root_alarm_id = "
            "(SELECT min(alarm_id) FROM situation_alarm WHERE situation_id = ?) WHERE id = ?",
            (sid, sid),
        )
        await estate.store.commit()
    return sid


async def test_a_case_is_called_by_its_root_until_somebody_names_it(estate: Estate) -> None:
    sid = await _rooted(estate)
    (listed,) = (await estate.admin.get("/api/noc/cases")).json()["cases"]
    shown = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
    assert listed["situation"]["name"] == shown["situation"]["name"] == ROOT
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE situation SET operator_name = 'Norte fibre' WHERE id = ?", (sid,)
        )
        await estate.store.commit()
    shown = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
    assert shown["situation"]["name"] == "Norte fibre"


async def test_a_case_with_no_root_is_called_by_its_devices(estate: Estate) -> None:
    sid = await _rooted(estate)
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE situation SET root_alarm_id = NULL WHERE id = ?", (sid,)
        )
        await estate.store.commit()
    shown = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
    assert shown["situation"]["name"] == "10.0.0.1, 10.9.9.9"


async def test_a_customers_reader_is_told_the_root_only_when_it_is_theirs(estate: Estate) -> None:
    ana = await estate.person("ana", "editor", "Acme")
    mine, theirs = await _rooted(estate), await _rooted(estate, "10.0.0.2", owner="Vivo")
    await estate.shares(theirs, "Acme")
    assert (await ana.get(f"/api/noc/cases/{mine}")).json()["situation"]["name"] == ROOT
    shared = await ana.get(f"/api/noc/cases/{theirs}")
    assert shared.status_code == 200 and shared.json()["situation"]["name"] == ""
    assert "10.0.0.2" not in shared.text, "the other customer's equipment, by no name at all"


async def test_a_plugin_lists_a_case_by_the_same_name(estate: Estate) -> None:
    sid = await _rooted(estate)
    async with estate.store.reading():
        cases = await estate.store.customer_open_cases(estate.customers["Acme"])
    assert [(c["situation_id"], c["title"]) for c in cases] == [(sid, ROOT)]


async def test_what_two_customers_share_is_named_to_neither(estate: Estate) -> None:
    """A plugin's history and an agent's page go on listing a case that has since met a second
    customer's equipment, and its root may be of either."""
    sid, store = await _rooted(estate, "10.0.0.2", owner="Vivo"), estate.store
    plugin = await estate.add("telegram")
    body = {"name": "B1", "role": "engineer", "adapter": "external"}
    both = [estate.customers["Acme"], estate.customers["Vivo"]]
    hired = await estate.admin.post("/api/noc/agents", json=body | {"customers": both})
    agent = hired.json()["agent"]["id"]
    async with store.lock:
        await store.conn.execute(
            "INSERT INTO plugin_delivery (plugin_id, situation_id, key, events, facts, created_at) "
            "VALUES (?, ?, 'opened', ARRAY['case.opened'], '{}', now())",
            (plugin["id"], sid),
        )
        await store.conn.execute(
            "UPDATE noc_case SET agent_id = ? WHERE situation_id = ?", (agent, sid)
        )
        await store.commit()
    await estate.shares(sid, "Acme")
    (told,) = (await estate.shown(plugin))["deliveries"]
    assert told["title"] == f"Case {sid}"
    ana = await estate.person("ana", "editor", "Acme")
    page = await ana.get(f"/api/noc/agents/{agent}")
    assert [c["situation_id"] for c in page.json()["cases"]] == [sid]
    assert "10.0.0.2" not in page.text
    whole = (await estate.admin.get(f"/api/noc/agents/{agent}")).json()["cases"]
    assert "10.0.0.2" in whole[0]["situation_name"]
