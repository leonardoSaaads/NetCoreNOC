"""The v0.30.0 screens in the DOM harness: sign-in and recovery, the fixed admin role, Settings →
SNMP and Email, the API reference and the visibility examples (ADRs #443-#446).

Driven against route tables captured from the real server (`uifixtures`) where a session exists,
and against a hand-made one-route table for the signed-out card, whose only read is a boolean.
"""

from __future__ import annotations

import copy
from typing import Any

from netcorenoc.store import Store

import domdriver
import uifixtures
from domdriver import dom_test

TOKEN = "A" * 43


def _signed_out(**routes: Any) -> dict[str, Any]:
    table = {path: {"status": 200, "json": body} for path, body in routes.items()}
    return domdriver.run_scenario("render", {"routes": table})


async def _admin(store: Store, where: str) -> dict[str, Any]:
    routes = await uifixtures.all_routes(store)
    return domdriver.run_scenario("render", {"routes": routes["admin"], "navigate": where})


@dom_test
def test_the_sign_in_card_offers_recovery_only_when_the_appliance_can_send() -> None:
    offered = _signed_out(**{"/api/login/options": {"recovery": True}})
    assert offered["loginVisible"] and "Forgot your password?" in offered["dump"]
    assert "#forgotBtn" in offered["dump"]
    plain = _signed_out()
    assert "#forgotBtn" not in plain["dump"] and "An admin can reset it" in plain["dump"]
    # The two declarations that made the card taller than a laptop are gone from it (ADR #446).
    assert "Two-factor" not in plain["dump"] and "Cannot get in" not in plain["dump"]


@dom_test
def test_a_reset_link_opens_the_new_password_form() -> None:
    result = domdriver.run_scenario("render", {"routes": {}, "hash": f"#/reset/{TOKEN}"})
    assert result["loginVisible"]
    assert "Choose a new password" in result["dump"]
    assert "#rp1" in result["dump"] and "#rp2" in result["dump"]


@dom_test
async def test_the_admin_role_is_drawn_as_a_fact_not_a_control(store: Store) -> None:
    routes = await uifixtures.all_routes(store)
    params = {"routes": routes["admin"], "navigate": "#/access?tab=roles", "click": ["Admin"]}
    result = domdriver.run_scenario("submitForm", params)
    assert "always holds every capability" in result["dump"]
    assert "Save admin" not in result["dump"]


@dom_test
async def test_a_broker_has_an_snmp_screen_with_versions_communities_and_users(
    store: Store,
) -> None:
    """ADR #525: SNMP is each broker's own; the Default broker's is the appliance's policy."""
    dump = (await _admin(store, "#/brokers/1/snmp"))["dump"]
    assert ".snmp-versions" in dump
    for text in ("SNMPv1", "SNMPv2c", "SNMPv3", "Accept any community", "Add a user"):
        assert text in dump, text
    assert "Replay protection" in dump and "The Default broker's policy" in dump
    # The old address opens the Default broker's SNMP; Settings keeps what is the appliance's.
    assert (await _admin(store, "#/settings?tab=snmp"))["hash"] == "#/brokers/1/snmp"
    autonomy = await _admin(store, "#/settings?tab=autonomy")
    assert autonomy["hash"] == "#/brokers/1/learning?view=autonomy"
    settings = (await _admin(store, "#/settings"))["dump"]
    for gone in ("Site training", "SNMPv2c"):
        assert gone not in settings, gone


@dom_test
async def test_settings_has_an_email_tab_with_providers_and_a_test(store: Store) -> None:
    dump = (await _admin(store, "#/settings?tab=email"))["dump"]
    # ADR #510: not set up yet, so the three steps open on the provider; Outlook.com signs in with
    # Microsoft (its password is refused), the others take an app password.
    for text in ("Provider", "Account", "Test and save"):
        assert f'"{text}"' in dump, text
    for text in (
        "Gmail / Google Workspace",
        "Outlook.com / Hotmail / Live",
        "Microsoft 365 (work or school)",
        "Custom SMTP server",
        "Sign in with Microsoft",
        "App password",
    ):
        assert text in dump, text


@dom_test
async def test_the_token_screen_teaches_the_api(store: Store) -> None:
    result = await _admin(store, "#/access?tab=tokens")
    assert "GET /api/reference" in result["requestPaths"]
    dump = result["dump"]
    assert "Use the API" in dump and ".apiref" in dump
    assert "List situations (filter by status, element)" in dump
    assert "every route" in dump  # the filter by role or token


@dom_test
async def test_the_visibility_tab_shows_worked_examples(store: Store) -> None:
    dump = (await _admin(store, "#/access?tab=visibility"))["dump"]
    assert "A regional team sees its region" in dump and "Use this" in dump
    assert "10.20.0.0/16" in dump


@dom_test
async def test_someone_limited_to_one_broker_opens_learning_on_that_broker(store: Store) -> None:
    """Found in the deployed-shape QA (ADR #531): an editor limited to one customer sees one broker,
    so `#/learning` drew the one-network screen — which asked for the **Default** broker's models,
    a broker that editor cannot read, and the Learning page failed. It asks for theirs now."""
    routes = dict((await uifixtures.all_routes(store))["editor"])
    routes["/api/brokers"] = {
        "status": 200,
        "json": {"brokers": [{"id": 7, "name": "Vivo NE", "is_default": False}]},
    }
    seen = domdriver.run_scenario("render", {"routes": routes, "navigate": "#/learning"})
    models = [p for p in seen["requestPaths"] if "/api/judge" in p or "/api/decider" in p]
    assert models, f"Learning read no model at all: {seen['requestPaths']}"
    assert all("broker_id=7" in p for p in models), models


@dom_test
async def test_availability_names_what_would_stop_a_recovery_and_where_it_is_set(
    store: Store,
) -> None:
    """ADR #540: Settings → System → Availability on a fresh appliance, and the Default broker's
    own part: the overdue backup and drill say *Act now*, a single database host is *Not set up*
    (a gap, never shown as healthy), and the silence alert sits beside the broker's intake."""
    dump = (await _admin(store, "#/settings?tab=system&section=availability"))["dump"]
    for text in (
        "Act now",
        "Not set up",
        "No successful backup is recorded",
        "Database failover",
        "Backups and restore drills",
        "Record a run",
        "Thresholds",
        "Outside monitors",
    ):
        assert text in dump, text
    assert "No outside system has called" in dump
    broker = (await _admin(store, "#/brokers/1/availability"))["dump"]
    for text in (
        "This network",
        "Warn after silence",
        "#avl-silence",
        "The appliance it depends on",
        "No restore has been rehearsed",
    ):
        assert text in broker, text


@dom_test
async def test_system_environment_lists_each_variable_its_origin_and_the_limits(
    store: Store,
) -> None:
    """ADR #541: Settings → System → Environment shows every variable with where it came from, and
    the container's limits as cgroup v2 reports them — or says plainly they were not measured."""
    routes = copy.deepcopy((await uifixtures.all_routes(store))["admin"])
    routes["/api/config"]["json"]["limits"] = {}  # a cgroup v1 host; a v2 CI runner measures
    where = "#/settings?tab=system&section=restart"
    dump = domdriver.run_scenario("render", {"routes": routes, "navigate": where})["dump"]
    for text in ("Every variable", "NETCORENOC_TRAP_PORT", "Container limits", "Not measured"):
        assert text in dump, text
    routes["/api/config"]["json"]["limits"] = {
        "source": "cgroup v2",
        "memory_limit_bytes": 2 * 1024**3,
        "memory_used_bytes": 512 * 1024**2,
        "cpu_limit_cores": 1.5,
        "cpu_throttled_pct": 2.5,
        "pids_limit": None,
        "pids_used": 40,
    }
    dump = domdriver.run_scenario("render", {"routes": routes, "navigate": where})["dump"]
    for text in ("512 MiB of 2048 MiB", "1.5 cores", "2.5% of periods", "40 of no limit"):
        assert text in dump, text
    assert "Not measured" not in dump
