"""The v0.30.0 screens in the DOM harness: sign-in and recovery, the fixed admin role, Settings →
SNMP and Email, the API reference and the visibility examples (ADRs #443-#446).

Driven against route tables captured from the real server (`uifixtures`) where a session exists,
and against a hand-made one-route table for the signed-out card, whose only read is a boolean.
"""

from __future__ import annotations

import copy
import re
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
    assert "#forgotBtn" not in plain["dump"] and "Ask an admin." in plain["dump"]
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
async def test_a_broker_has_a_traps_screen_with_versions_communities_and_users(
    store: Store,
) -> None:
    """ADR #525: what it accepts is each broker's own; the Default broker's is the appliance's."""
    dump = (await _admin(store, "#/brokers/1/snmp"))["dump"]
    assert ".snmp-versions" in dump
    for text in ("SNMPv1", "SNMPv2c", "SNMPv3", "Accept any community", "Add a user"):
        assert text in dump, text
    assert "Replay protection" in dump and "The Default broker's policy" in dump
    # ADR #612: named for what it does, now that Access holds SNMP too, and each leads to the other.
    assert "Default · Traps" in dump and "What the broker reads" in dump
    # The old address opens the Default broker's Traps; Settings keeps what is the appliance's.
    assert (await _admin(store, "#/settings?tab=snmp"))["hash"] == "#/brokers/1/snmp"
    autonomy = await _admin(store, "#/settings?tab=autonomy")
    assert autonomy["hash"] == "#/brokers/1/learning?view=autonomy"
    settings = (await _admin(store, "#/settings"))["dump"]
    for gone in ("Site training", "SNMPv2c"):
        assert gone not in settings, gone


@dom_test
async def test_every_screen_that_names_a_trap_destination_names_the_one_that_listens(
    store: Store,
) -> None:
    """ADR #593: the installer offers another port than 162, and on Kubernetes the devices send to
    a Service, not to the console: both were told `<console>:162`, where nothing listens."""
    routes = (await uifixtures.all_routes(store))["admin"]
    # The stream's first message on an appliance that has heard nothing.
    quiet = {
        "stats": {**routes["/api/stats"]["json"], "devices": 0, "active_alarms": 0},
        "situations": [],
    }

    def text(dump: str) -> str:
        # Neighbouring pieces of one line joined, without spaces: the harness trims each piece.
        return re.sub(r'"\s+"|\s+', "", dump)

    def table(**listed: Any) -> dict[str, Any]:
        brokers = {**routes["/api/brokers"]["json"], **listed}
        return {**routes, "/api/brokers": {"status": 200, "json": brokers}}

    def overview(**listed: Any) -> str:
        params = {"routes": table(**listed), "navigate": "#/overview", "updates": [quiet]}
        return text(domdriver.run_scenario("render", params)["dump"])

    first = overview(trap_port=1162)
    assert "Waitingforthefirsttrap" in first
    assert ":1162/udp" in first and "UDP1162" in first and ":162" not in first
    cluster = overview(trap_port=1162, trap_service=True)
    assert "app.kubernetes.io/component=traps" in cluster
    assert "1162" not in cluster, "the pod's own port is not where the devices send"

    where = {"navigate": "#/brokers/1/snmp", "click": ["Add a user", "noAuthNoPriv"]}
    params = {"routes": table(trap_port=1162), **where}
    lines = text(domdriver.run_scenario("submitForm", params)["dump"])
    assert ":1162''1.3.6.1.6.3.1.1.5.3" in lines and ":162''" not in lines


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
    (a gap, never shown as healthy), and the silence alert sits beside the broker's intake.

    ADR #556: the screen is a picture first — what feeds the appliance, the appliance and the
    database it writes to, each a button whose name says its state — with the appliance's details
    beside it, and each check that is not OK carries the one fix that puts it right."""
    dump = (await _admin(store, "#/settings?tab=system&section=availability"))["dump"]
    for text in (
        "Act now",
        "Not set up",
        "No successful backup is recorded",
        "Where it runs",
        'aria-label="Brokers: healthy"',
        '"1 sending traps"',
        'aria-label="Outside monitor: not set up"',
        ", Leader: healthy",
        '"postgres"',
        "Backups and restore drills",
        "Record a run",
        "Thresholds",
        # The fixes: a host install backs up and rehearses from the server's command line, and the
        # outside monitor is given the address to call.
        "Back up now",
        "sudo netcorenoc restore-drill",
        "Copy the address to monitor",
    ):
        assert text in dump, text
    # What was a card of its own is the detail of what it describes, shown when that is picked.
    for gone in ("Outside monitors", "No outside system has called", "Calls from this host"):
        assert gone not in dump, gone
    broker = (await _admin(store, "#/brokers/1/availability"))["dump"]
    for text in (
        "This network",
        "Warn after silence",
        "#avl-silence",
        "The appliance it depends on",
        "No restore has been rehearsed",
    ):
        assert text in broker, text


#: How a container's restarts read on its box: three, then the multiplication sign.
TIMES = "\N{MULTIPLICATION SIGN}"


def _pod(name: str, kind: str, role: str, node: str | None, ready: bool = True) -> dict[str, Any]:
    main = "netcorenoc" if kind == "appliance" else "postgres"
    return {
        "name": name, "kind": kind, "role": role, "node": node, "ready": ready, "deleting": False,
        "since": 1_700_000_000, "cpu_m": 500, "memory_mib": 1024, "phase": "Running",
        "containers": [{"name": main, "image": f"{main}:1", "ready": ready, "state": "running",
                        "reason": "", "restarts": 0 if ready else 3, "last_reason": "OOMKilled",
                        "since": 1_700_000_000}],
    }  # fmt: skip


def _node(name: str, os: str, ready: bool | None = True) -> dict[str, Any]:
    return {
        "name": name, "ready": ready, "pressure": [], "unschedulable": False,
        "roles": ["control-plane", "etcd"], "os": os, "arch": "amd64",
        "kubelet": "v1.35.1+k3s1", "runtime": "containerd://2.1", "address": "10.0.0.11",
        "cpu_m": 4000, "memory_mib": 8192, "zone": None,
    }  # fmt: skip


@dom_test
async def test_availability_draws_the_cluster_and_a_fix_is_one_click(store: Store) -> None:
    """ADR #556 on k3s: the cluster, a box per node (its OS shortened), the pods on each with
    their containers, a node that is not Ready named so — never drawn as healthy — a click on a
    container shows its restarts and why it last stopped, and *Back up now* asks the appliance."""
    routes = copy.deepcopy((await uifixtures.all_routes(store))["admin"])
    snapshot = routes["/api/availability"]["json"]
    snapshot["topology"] = {
        "platform": "kubernetes", "distribution": "k3s", "version": "v1.35.1+k3s1",
        "namespace": "netcorenoc", "me": "netcorenoc-0", "error": None,
        "nodes": [_node("deb", "Debian GNU/Linux 13 (trixie)"),
                  _node("rhel", "Red Hat Enterprise Linux 10.1 (Coughlan)", ready=False),
                  _node("ubu", "Ubuntu 24.04.3 LTS")],
        "pods": [_pod("netcorenoc-0", "appliance", "leader", "deb"),
                 _pod("netcorenoc-db-1", "database", "primary", "ubu"),
                 _pod("netcorenoc-1", "appliance", "standby", "rhel", ready=False)],
        "links": [{"from": "netcorenoc-0", "to": "netcorenoc-db-1", "kind": "writes"}],
    }  # fmt: skip
    for check in snapshot["checks"]:
        if check["key"] == "backup":
            check["fix"] = {"label": "Back up now", "act": "backup"}
    made = {"act": "backup", "where": "kubernetes", "asked": True, "backup": "netcorenoc-db-now-x"}
    routes["POST /api/availability/act"] = {"json": made}
    where = "#/settings?tab=system&section=availability"
    dump = domdriver.run_scenario("render", {"routes": routes, "navigate": where})["dump"]
    for text in (
        '"Cluster · k3s"',
        "v1.35.1+k3s1 · 3 nodes · netcorenoc",
        '"Debian 13"',
        '"Ubuntu 24.04"',
        '"RHEL 10.1"',
        'aria-label="rhel, Not ready: needs attention"',
        'aria-label="netcorenoc-0, Leader: healthy"',
        'aria-label="netcorenoc-db-1, Primary: healthy"',
        'aria-label="netcorenoc-1, Standby: needs attention"',
        f'aria-label="netcorenoc, 3{TIMES}: needs attention"',
    ):
        assert text in dump, text
    # The first thing shown is what needs attention: the node that is not Ready.
    assert '"Not ready"' in dump
    click = [f"netcorenoc3{TIMES}", "Back up now"]
    clicked = domdriver.run_scenario(
        "submitForm", {"routes": routes, "navigate": where, "click": click}
    )
    assert "OOMKilled" in clicked["dump"] and "netcorenoc-1 / netcorenoc" in clicked["dump"]
    sent = {"method": "POST", "path": "/api/availability/act", "body": {"act": "backup"}}
    assert sent in clicked["sent"]
    assert "Backup netcorenoc-db-now-x started." in clicked["dump"]
    # A managed database (ADR #576) stands beside the cluster, never among the pods not placed.
    server = {"name": "db.example.net", "kind": "database", "role": "primary", "node": None,
              "external": True, "version": "17.12", "ready": True}  # fmt: skip
    topo = snapshot["topology"]
    topo["pods"] = [p for p in topo["pods"] if p["kind"] == "appliance"] + [server]
    topo["links"] = [{"from": "netcorenoc-0", "to": "db.example.net", "kind": "writes"}]
    dump = domdriver.run_scenario("render", {"routes": routes, "navigate": where})["dump"]
    assert "Outside the cluster" in dump and "Not placed yet" not in dump
    assert 'aria-label="db.example.net, Primary: healthy"' in dump and "v17.12" in dump


@dom_test
async def test_a_lost_node_is_drawn_so_and_says_what_frees_its_pods(store: Store) -> None:
    """ADR #623, seen on k3s with a server's plug pulled: Kubernetes keeps what it last knew of
    that node's pods, so their containers were drawn healthy, and nothing said that they wait for
    a person. A node put out of use by one says that, and a pod without a place says why."""
    routes = copy.deepcopy((await uifixtures.all_routes(store))["admin"])
    lost, waiting = "No answer", "0/3 nodes are available: 1 node(s) were unschedulable"
    routes["/api/availability"]["json"]["topology"] = {
        "platform": "kubernetes", "distribution": "k3s", "version": "v1.37.4+k3s1",
        "namespace": "noc", "me": "netcorenoc-0", "error": None,
        "nodes": [_node("one", "K3s v1.37.4+k3s1"),
                  _node("two", "K3s v1.37.4+k3s1", ready=False) | {"unschedulable": True},
                  _node("three", "K3s v1.37.4+k3s1") | {"unschedulable": True}],
        "pods": [_pod("netcorenoc-0", "appliance", "leader", "one"),
                 _pod("netcorenoc-1", "appliance", "standby", "two") | {"lost": True},
                 _pod("netcorenoc-db-2", "database", "primary", "three"),
                 _pod("netcorenoc-db-3", "database", "", None, ready=False)
                 | {"waits_for": waiting}],
        "links": [{"from": "netcorenoc-0", "to": "netcorenoc-db-2", "kind": "writes"}],
    }  # fmt: skip
    where = "#/settings?tab=system&section=availability"
    dump = domdriver.run_scenario("render", {"routes": routes, "navigate": where})["dump"]
    for text in (
        f'aria-label="netcorenoc-1, {lost}: unknown"',
        'aria-label="netcorenoc: unknown"',
        'aria-label="three, Cordoned: needs attention"',
        'aria-label="two, Not ready: needs attention"',  # out of use too, and that matters less
        "kubectl taint nodes two node.kubernetes.io/out-of-service",
        "Only once it is really off",
    ):
        assert text in dump, text
    clicked = domdriver.run_scenario(
        "submitForm", {"routes": routes, "navigate": where, "click": ["netcorenoc-db-3"]}
    )["dump"]
    assert "Not placed yet" in clicked and waiting in clicked
    clicked = domdriver.run_scenario(
        "submitForm", {"routes": routes, "navigate": where, "click": ["threeCordonedK3s 1.37"]}
    )["dump"]
    assert "kubectl uncordon three" in clicked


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
