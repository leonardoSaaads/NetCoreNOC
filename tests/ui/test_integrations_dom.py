"""NOC → Integrations, as the console draws it (ADR #582).

The forms come from the catalogue the real route answers with, so an adapter whose description
cannot be drawn fails here; what each service answers is scripted.
"""

from __future__ import annotations

import time
from typing import Any

from netcorenoc.store import Store

import domdriver
import uifixtures
from domdriver import dom_test

API = "/api/noc/integrations"
TOKEN = "123456789:" + "A" * 35


async def _routes(store: Store, role: str = "admin", **row: Any) -> dict[str, Any]:
    """The captured routes, with one Telegram destination when any of its fields is given."""
    routes = dict((await uifixtures.all_routes(store))[role])
    if not row:
        return routes
    told = {
        "id": 7,
        "kind": "telegram",
        "name": "Night shift",
        "config": {"chat": "-100"},
        "place": "NOC night",
        "events": ["opened", "resolved"],
        "min_priority": "major",
        "customers": None,
        "names": True,
        "enabled": True,
        "version": 3,
        "sent_at": time.time() - 60,
        "error": None,
        "error_at": None,
        "next_at": None,
        "waiting": 0,
        "updated_at": time.time(),
        "updated_by": "admin",
    }
    routes[API] = {**routes[API]["json"], "integrations": [told | row]}
    routes[f"{API}/7/deliveries"] = {
        "deliveries": [
            {
                "id": 41,
                "situation_id": 12,
                "event": "opened",
                "status": "failed",
                "attempts": 9,
                "detail": "the bot is not in that chat",
                "created_at": time.time() - 90,
                "ended_at": time.time() - 80,
                "title": "Fibre cut <img src=x>",
            }
        ]
    }
    return routes


def _run(routes: dict[str, Any], *steps: list[Any], at: str = "") -> dict[str, Any]:
    params = {"routes": routes, "at": f"#/integrations{at}", "steps": list(steps)}
    return domdriver.run_scenario("integrations", params)


@dom_test
async def test_with_nothing_set_up_the_screen_is_the_choice(store: Store) -> None:
    out = _run(await _routes(store), ["see", "first"], ["press", "Slack"], ["see", "form"])
    for kind in ("Telegram", "Slack", "PagerDuty", "Webhook"):
        assert kind in out["first"]["screen"], out["first"]["screen"]
    assert out["form"]["hash"] == "#/integrations/add/slack"
    assert set(out["form"]["fields"]) >= {"Bot token", "Channel", "Name"}


@dom_test
async def test_the_chat_is_found_once_the_bot_is_added_and_a_refusal_keeps_the_form(
    store: Store,
) -> None:
    find, add = f"POST {API}/find", f"POST {API}"
    link = {"label": "Add @acme_bot to a group", "url": "https://t.me/acme_bot?startgroup=1"}
    group = [{"value": "-100", "label": "NOC night"}]
    out = _run(
        await _routes(store),
        ["type", "Bot token", TOKEN],
        ["answer", find, {"found": [], "link": link}],
        ["press", "Find"],
        ["see", "waiting"],
        ["answer", find, {"found": group, "link": link}],
        ["tick"],
        ["see", "found"],
        ["answer", add, {"status": 502, "json": {"detail": "the bot is not in that chat"}}],
        ["press", "Send a test and save"],
        ["see", "refused"],
        at="/add/telegram",
    )
    assert "Waiting for the bot to join a group" in out["waiting"]["screen"]
    assert "Add @acme_bot to a group" in out["waiting"]["screen"]
    assert out["found"]["fields"]["Chat"] == "-100", "the only one there is, chosen"
    assert out["refused"]["alert"] == "Not saved. The bot is not in that chat."
    assert out["refused"]["fields"]["Chat"] == "-100" and not out["refused"]["submit"]["off"]
    sent = out["posts"][-1]
    assert sent["path"] == API and sent["body"]["secrets"] == {"token": TOKEN}
    assert sent["body"]["config"] == {"chat": "-100"} and sent["body"]["customers"] is None


@dom_test
async def test_one_that_does_not_get_through_says_so_in_the_other_sides_words(
    store: Store,
) -> None:
    since = time.time() - 200
    routes = await _routes(store, waiting=2, error="Telegram answered HTTP 503", error_at=since)
    again = f"{API}/7/deliveries/41/again"
    out = _run(routes, ["see", "list"])
    line = out["list"]["lines"][0]
    assert "Not getting through" in line and "2 notices waiting" in line
    assert "Telegram answered HTTP 503. Since" in line and "tried again by itself" in line
    assert "New case, Resolved · major and critical" in line

    one = _run(
        routes | {f"POST {again}": {"ok": True}},
        ["see", "one"],
        ["press", "Send again"],
        ["see", "after"],
        at="/7",
    )
    assert "Not sentthe bot is not in that chat" in one["one"]["screen"]
    assert "Fibre cut <img src=x>" in one["one"]["screen"], "a title is text, never markup"
    assert one["after"]["note"] == "Back in the queue."
    assert [p["path"] for p in one["posts"]] == [again]


@dom_test
async def test_a_change_of_what_it_hears_keeps_the_token_and_needs_no_test(store: Store) -> None:
    routes = await _routes(store, version=3)
    saved = routes[API]["integrations"][0]
    out = _run(
        routes | {f"POST {API}/7": saved},
        ["see", "form"],
        ["press", "New case"],
        ["press", "Resolved"],
        ["see", "none"],
        ["press", "Needs a person"],
        ["press", "Critical only"],
        ["see", "ready"],
        ["press", "Save"],
        ["see", "after"],
        at="/7/change",
    )
    assert out["form"]["fields"]["Bot token"] == "", "a stored token is never shown"
    assert "Saved. Type another to replace it." in out["form"]["screen"]
    assert out["none"]["submit"]["off"] and "Choose when to write." in out["none"]["screen"]
    assert out["ready"]["submit"] == {"label": "Save", "off": False}, "nothing new to test"
    body = out["posts"][-1]["body"]
    assert (body["events"], body["min_priority"]) == (["people"], "critical")
    assert body["secrets"] is None and body["version"] == 3
    assert out["after"]["hash"] == "#/integrations/7" and out["after"]["note"] == "Saved."


@dom_test
async def test_among_many_customers_one_is_found_by_name(store: Store) -> None:
    routes = await _routes(store, customers=[2, 99])  # 99 ended since
    many = [{"id": n, "name": f"Customer {n:03}"} for n in range(1, 41)]
    routes[API]["customers"] = many
    out = _run(
        routes | {f"POST {API}/7": routes[API]["integrations"][0]},
        ["see", "all"],
        ["type", "Find a customer", "033"],
        ["see", "found"],
        ["press", "Customer 033"],
        ["press", "Save"],
        at="/7/change",
    )
    assert "Customer 001" in out["all"]["screen"] and "Customer 033" in out["found"]["screen"]
    assert "Customer 001" not in out["found"]["screen"]
    assert out["posts"][-1]["body"]["customers"] == [2, 33], "the one hidden by the filter stays"


@dom_test
async def test_a_webhooks_secret_is_made_in_the_browser_and_shown_to_be_copied(
    store: Store,
) -> None:
    out = _run(await _routes(store), ["see", "form"], at="/add/webhook")
    shown = out["form"]["screen"]
    assert "whsec_" in shown and "Copy it now: it is not shown again." in shown
    other = _run(await _routes(store), ["see", "form"], at="/add/webhook")["form"]["screen"]
    assert other != shown, "another one each time"


@dom_test
async def test_below_an_admin_there_is_no_such_screen(store: Store) -> None:
    out = _run(await _routes(store, role="editor"), ["see", "screen"])["screen"]
    assert out["alert"].startswith("Integrations is not available to you")
