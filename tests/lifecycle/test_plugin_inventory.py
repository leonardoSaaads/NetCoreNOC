"""ADR #608 — a customer's NetBox read into its network and its circuits.

The shipped plugin against a simulated NetBox (`tests/support/fakenetbox.py`): page by page, by the
address or the name a device has, and never past the customer whose plugin it is. What a person
wrote stays as it is, and a reading that fails half way changes nothing.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

import plugenv
from netcorenoc.engine.plugins import outbox
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.official import shipped
from netcorenoc.engine.plugins.yamldoc import DocumentError

chat, estate = plugenv.chat, plugenv.estate
Estate = plugenv.Estate
A, B, C = "10.0.0.1", "10.0.0.2", "10.0.0.3"


async def cables(estate: Estate, customer: str = "Acme") -> list[tuple[int, str, int, str]]:
    async with estate.store.reading():
        found = await estate.store.cables([estate.customers[customer]])
    return sorted((c["a_ne_id"], c["a_port"], c["z_ne_id"], c["z_port"]) for c in found)


async def book(estate: Estate, customer: str = "Acme") -> dict[str, dict[str, Any]]:
    base, out = f"/api/noc/customers/{estate.customers[customer]}/circuits", {}
    for listed in (await estate.admin.get(base)).json()["circuits"]:
        got = await estate.admin.get(f"{base}/{listed['id']}")
        assert got.status_code == 200, got.text
        out[str(listed["designation"])] = dict(got.json())
    return out


async def label(estate: Estate, ne_id: int) -> str | None:
    got = await estate.admin.get(f"/api/elements/{ne_id}")
    assert got.status_code == 200, got.text
    said = got.json()["label"]
    return None if said is None else str(said)


def ring(estate: Estate) -> None:
    """Three devices in a ring, and a circuit across two of them."""
    netbox = estate.chat.netbox
    netbox.devices = {"core-a": (A, "acme"), "agg-b": (B, "acme"), "edge-c": (C, "acme")}
    netbox.cables = [
        (("core-a", "xe-0/0/1"), ("agg-b", "Gi0/2")),
        (("agg-b", "Gi0/3"), ("edge-c", "ge-0/0/0")),
        (("edge-c", "ge-0/0/1"), ("core-a", "xe-0/0/2")),
    ]
    netbox.circuits = {"SPO-RJO-001": ([("core-a", "xe-0/0/9"), ("edge-c", "ge-0/0/9")], "Active")}


async def test_names_cables_and_circuits_come_page_by_page(estate: Estate) -> None:
    ring(estate)
    ids = await estate.heard("Acme", A, B, C)
    plugin = await estate.add("netbox")
    assert await estate.stock(plugin) == 3
    assert await cables(estate) == sorted(
        [
            (ids[A], "xe-0/0/1", ids[B], "Gi0/2"),
            (ids[B], "Gi0/3", ids[C], "ge-0/0/0"),
            (ids[A], "xe-0/0/2", ids[C], "ge-0/0/1"),
        ]
    )
    assert [await label(estate, ids[d]) for d in (A, B, C)] == ["core-a", "agg-b", "edge-c"]
    circuit = (await book(estate))["SPO-RJO-001"]
    assert (circuit["provider"], circuit["service"], circuit["status"]) == (
        "Own fibre",
        "MPLS",
        "Active",
    )
    assert circuit["path"] == [
        {
            "site": "",
            "segment": side,
            "fields": {"Device": name, "Address": address, "Port": port},
        }
        for side, name, address, port in (
            ("A", "core-a", A, "xe-0/0/9"),
            ("Z", "edge-c", C, "ge-0/0/9"),
        )
    ]
    shown = await estate.shown(plugin)
    assert {k: v for k, v in shown["stock"].items() if k != "at"} == {
        "devices": 3,
        "here": 3,
        "cables": 3,
        "circuits": 1,
    }
    assert shown["facts"]["stocks"]


async def test_another_customers_network_is_neither_read_into_nor_told_of(estate: Estate) -> None:
    """The same NetBox lists both; the same address stands in both networks."""
    ring(estate)
    here = await estate.heard("Acme", A, B)
    there = await estate.heard("Vivo", A, B, C)
    plugin = await estate.add("netbox")
    await estate.stock(plugin)
    assert await cables(estate) == [(here[A], "xe-0/0/1", here[B], "Gi0/2")]
    assert await cables(estate, "Vivo") == []
    assert [await label(estate, ne_id) for ne_id in there.values()] == [None, None, None]
    assert await book(estate, "Vivo") == {}
    # The end whose device is not this customer's keeps its name in NetBox, and no address.
    ends = (await book(estate))["SPO-RJO-001"]["path"]
    assert [e["fields"] for e in ends] == [
        {"Device": "core-a", "Address": A, "Port": "xe-0/0/9"},
        {"Device": "edge-c", "Port": "ge-0/0/9"},
    ]


async def test_the_tenant_is_asked_for_when_it_is_named(estate: Estate) -> None:
    ring(estate)
    estate.chat.netbox.devices["other-x"] = ("10.0.0.9", "vivo")
    ids = await estate.heard("Acme", A, "10.0.0.9")
    plugin = await estate.add("netbox", settings={"tenant": "acme"})
    await estate.stock(plugin)
    assert "tenant=acme" in estate.chat.netbox.asked[-1] + estate.chat.netbox.asked[0]
    assert await label(estate, ids["10.0.0.9"]) is None


async def test_the_next_page_is_asked_where_the_document_says(estate: Estate) -> None:
    """The token goes nowhere an answer points to: of the next page only its query is taken."""
    ring(estate)
    estate.chat.netbox.says = "https://elsewhere.example"
    await estate.heard("Acme", A, B, C)
    assert await estate.stock(await estate.add("netbox")) == 3
    assert {name.split("/")[0] for name, _ in estate.chat.calls} == {"netbox.acme.example"}


async def test_what_a_person_wrote_stays(estate: Estate) -> None:
    ring(estate)
    ids = await estate.heard("Acme", A, B, C)
    named = await estate.admin.post(
        "/api/labels", json={"kind": "ne", "id": ids[A], "label": "São Paulo core"}
    )
    assert named.status_code == 200, named.text
    base = f"/api/noc/customers/{estate.customers['Acme']}/circuits"
    mine = {"designation": "SPO-RJO-001", "service": "Dark fibre"}
    assert (await estate.admin.post(base, json=mine)).status_code == 200
    plugin = await estate.add("netbox")
    await estate.stock(plugin)
    assert await label(estate, ids[A]) == "São Paulo core"
    assert (await book(estate))["SPO-RJO-001"]["service"] == "Dark fibre"
    assert (await estate.shown(plugin))["stock"]["circuits"] == 0


async def test_a_cable_moves_and_a_circuit_that_goes_says_so(estate: Estate) -> None:
    ring(estate)
    ids = await estate.heard("Acme", A, B, C)
    plugin = await estate.add("netbox")
    await estate.stock(plugin)
    netbox = estate.chat.netbox
    netbox.cables = [(("core-a", "xe-0/0/1"), ("edge-c", "ge-0/0/7"))]
    netbox.circuits = {}
    await estate.stock(plugin)
    assert await cables(estate) == [(ids[A], "xe-0/0/1", ids[C], "ge-0/0/7")]
    assert (await book(estate))["SPO-RJO-001"]["status"] == "Not in NetBox"


async def test_half_an_inventory_changes_nothing(estate: Estate) -> None:
    ring(estate)
    await estate.heard("Acme", A, B, C)
    plugin = await estate.add("netbox")
    await estate.stock(plugin)
    before = await cables(estate)
    estate.chat.lose(after=3)  # an answer in the middle never comes
    with pytest.raises(CallError):
        await estate.stock(plugin)
    netbox = estate.chat.netbox  # a token that sees nothing answers with empty lists
    netbox.devices, netbox.cables, netbox.circuits = {}, [], {}
    with pytest.raises(CallError, match="no device"):
        await estate.stock(plugin)
    assert await cables(estate) == before


async def test_it_is_read_every_hour_and_when_somebody_asks(estate: Estate) -> None:
    ring(estate)
    await estate.heard("Acme", A, B, C)
    plugin = await estate.add("netbox")
    courier, now = outbox.Courier(estate.store), time.time()

    async def looked(at: float) -> int:
        estate.chat.netbox.asked.clear()
        await courier.look(at)
        for task in list(courier.working.values()):
            await task
        return len(estate.chat.netbox.asked)

    assert await looked(now) > 0
    assert await looked(now + 60) == 0
    asked = await estate.admin.post(estate.path(plugin=plugin["id"], act="again"), json={})
    assert asked.status_code == 200, asked.text
    assert await looked(now + 61) > 0
    assert await looked(now + 3700) > 0
    webhook = await estate.add("webhook")
    refused = await estate.admin.post(estate.path(plugin=webhook["id"], act="again"), json={})
    assert refused.status_code == 409


async def test_its_cables_go_with_it_and_its_circuits_stay(estate: Estate) -> None:
    ring(estate)
    await estate.heard("Acme", A, B, C)
    plugin = await estate.add("netbox")
    await estate.stock(plugin)
    done = await estate.admin.post(estate.path(plugin=plugin["id"], act="remove"))
    assert done.status_code == 200, done.text
    assert await cables(estate) == []
    assert "SPO-RJO-001" in await book(estate)
    again = await estate.add("netbox")  # and the one that comes after it goes on from there
    estate.chat.netbox.circuits["SPO-RJO-001"] = ([], "Planned")
    await estate.stock(again)
    assert (await book(estate))["SPO-RJO-001"]["status"] == "Planned"


@pytest.mark.parametrize(
    ("wrong", "right", "why"),
    [
        ("  devices:\n    request:", "  boxes:\n    request:", "boxes"),
        ('connected: "true"}', 'connected: "true"}\n      method: POST', "its method is GET"),
        ("      designation: cid\n", "", "designation"),
        ("  every: 3600", "  every: 5", "300 to 86400"),
    ],
)
def test_a_document_that_says_it_wrong_is_told_why(wrong: str, right: str, why: str) -> None:
    text = shipped()["netbox"][0]
    assert wrong in text
    with pytest.raises(DocumentError, match=why):
        parse(text.replace(wrong, right))
