"""What a screen asks and what it already answers, in the DOM harness (ADR #564).

Driven against route tables captured from the real server:

* hiring an agent asks for its name: the place, the customers and the job are closed parts that
  say what will happen, and the one connected AI provider is already chosen;
* the situation tabs carry how many wait in each state, and an empty list offers the way to where
  the open work is;
* a new customer's handle drops the accents of its name;
* a broker is added on one screen, and removing something asks for its proof on the first press.
"""

from __future__ import annotations

import re
from typing import Any

from netcorenoc.store import Store

import authutil
import domdriver
import uifixtures
from domdriver import dom_test

STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}


def _render(routes: dict[str, Any], where: str) -> str:
    dump: str = domdriver.run_scenario("render", {"routes": routes, "navigate": where})["dump"]
    return dump


def _act(routes: dict[str, Any], where: str, **params: Any) -> dict[str, Any]:
    return domdriver.run_scenario("submitForm", {"routes": routes, "navigate": where, **params})


async def _with_ollama(store: Store) -> dict[str, Any]:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        stored = await admin.post(
            "/api/noc/secrets",
            json={
                "name": "Local",
                "kind": "ai_ollama",
                "access_level": "view_only",
                "host": "127.0.0.1",
                "port": None,
                "monitor": False,
                "fields": {},
            },
        )
        assert stored.status_code == 200, stored.text
        sid = int(stored.json()["id"])
        opened = await admin.post(
            f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP}
        )
        assert opened.status_code == 200, opened.text
    finally:
        await admin.aclose()
    return await uifixtures.capture(app, "admin")


@dom_test
async def test_hiring_asks_for_a_name_and_shows_the_rest_as_answered(store: Store) -> None:
    dump = _render(await _with_ollama(store), "#/agents?hire=1")
    for part in ("Place", "Customers", "Job", "Wakes"):
        assert f'"{part}"' in dump, part
    values = re.findall(r"<span \.fold-value[^>]*>\s*\"([^\"]+)\"", dump)
    assert len(values) >= 6 and all(values), "each closed part says what will happen"
    cards = re.findall(r"<(?:button|a) (\.run-card[^ >]*)", dump)
    assert cards.count(".run-card.on") == 1 and cards[0] == ".run-card.on", "one is chosen, first"
    assert dump.index('"Ollama"') < dump.index('"Something else"') < dump.index('"Anthropic"')


@dom_test
async def test_pressing_the_chosen_provider_keeps_its_server(store: Store) -> None:
    """Found in the lab: it emptied the server and the model, and *Hire* could not be pressed."""
    params = {
        "routes": await _with_ollama(store),
        "at": "#/agents?hire=1",
        "steps": [["see", "before"], ["press", "Ollamalocal models"], ["see", "after"]],
    }
    seen = domdriver.run_scenario("plugins", params)
    assert "Choose…" not in seen["before"]["screen"], "one server: it is chosen"
    assert "Choose…" not in seen["after"]["screen"]


@dom_test
async def test_the_state_tabs_carry_what_waits_in_each(routes: dict[str, Any]) -> None:
    table = dict(routes["admin"])
    stats = {
        **table["/api/stats"]["json"],
        "new_situations": 0,
        "pending_situations": 3,
        "working_situations": 5,
    }
    table["/api/stats"] = {"status": 200, "json": stats}
    for path in [p for p in table if p.startswith("/api/situations?")]:
        table[path] = {"status": 200, "json": []}
    dump = _render(table, "#/situations")
    counts = re.findall(r"<b \.tab-n[^>]*>\s*\"([^\"]+)\"", dump)
    assert counts == ["0", "3", "5"], dump
    assert '"Nothing new."' in dump
    assert '"3 pending answers"' in dump and '"5 open situations"' in dump, "the way to the work"


@dom_test
async def test_a_customers_handle_drops_the_accents_of_its_name(routes: dict[str, Any]) -> None:
    out = domdriver.run_scenario(
        "moduleCalls",
        {
            "routes": routes["admin"],
            "module": "customers/customers.js",
            "calls": {
                "accents": {"fn": "handleOf", "args": ["Padaria São João"]},
                "edges": {"fn": "handleOf", "args": ["  TIM / Brasil! "]},
            },
        },
    )["out"]
    assert out == {"accents": "padaria-sao-joao", "edges": "tim-brasil"}


@dom_test
async def test_a_broker_is_added_on_one_screen(routes: dict[str, Any]) -> None:
    shown = _act(routes["admin"], "#/brokers", click=["Add a broker"])["dump"]
    assert shown.count(".brk-mode-icon") == 3 and '"Name"' in shown, "how it arrives, and its name"
    assert '"Next"' not in shown and '"Review"' not in shown
    assert '"Add the broker"' in shown
