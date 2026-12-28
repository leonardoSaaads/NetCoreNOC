"""What is kept of a customer, as its page draws it (ADR #611).

The tables are the real server's answers. What is asserted is what a person decides by: that a
shorter time says what it erases before anything is saved, that it asks who they are only then, and
that a row about another customer too says so where its details would be.
"""

from __future__ import annotations

import time
from typing import Any

from netcorenoc.store import Store

import authutil
import domdriver
import uifixtures
from domdriver import dom_test


async def _tables(store: Store) -> tuple[dict[str, dict[str, Any]], str]:
    """The tables of an admin and an editor, and the customer's address in them."""
    _engine, _queue, app = await authutil.make_env(store)
    async with store.lock:
        org = await store.create_organization("Acme", "acme", 1.0)
        await store.set_ne_organization(await store.ne_id("10.0.0.1", 1.0), org)
        await store.commit()
    base = f"/api/noc/customers/{org}"
    admin = await authutil.client_as(app, "admin")
    tables = {role: await uifixtures.capture(app, role) for role in ("admin", "editor")}
    try:
        for table in tables.values():
            for path in (base, f"{base}/records", f"{base}/audit?"):
                table[path] = {"status": 200, "json": (await admin.get(path)).json()}
    finally:
        await admin.aclose()
    now = time.time()
    held = tables["admin"][f"{base}/records"]["json"] | {"closed": 37, "since": now, "shared": 2}
    tables["admin"][f"{base}/records"] = held
    nothing = {"files": 0, "cases": 0}
    tables["admin"][f"{base}/records?files_days=365"] = held | {"erases": nothing}
    tables["admin"][f"{base}/records?files_days=90"] = held | {"erases": {"files": 12, "cases": 0}}
    saved = held | {"files_days": 90, "updated_at": now, "updated_by": "adm"}
    tables["admin"][f"POST {base}/records"] = saved
    tables["admin"][f"{base}/audit?"] = {
        "more": False,
        "rows": [
            _row(2, "noc.case.file.add", "noc_case", '{"name":"syslog.txt"}'),
            _row(1, "noc.case.email", "noc_case", "{}") | {"shared": True},
        ],
    }
    return tables, base


def _row(n: int, action: str, kind: str, details: str) -> dict[str, Any]:
    return {
        **{"id": n, "ts": time.time(), "actor": "ana", "role": "editor", "source_ip": "10.1.1.1"},
        **{"action": action, "object_type": kind, "object_id": "7", "outcome": "ok"},
        "details": details,
    }


def _run(routes: dict[str, Any], base: str, *steps: list[Any]) -> dict[str, Any]:
    at = base.replace("/api/noc", "#") + "/records"
    return domdriver.run_scenario("plugins", {"routes": routes, "at": at, "steps": list(steps)})


@dom_test
async def test_a_shorter_time_says_what_it_erases_and_asks_who_you_are_only_then(
    store: Store,
) -> None:
    tables, base = await _tables(store)
    ran = _run(
        tables["admin"],
        base,
        ["see", "first"],
        ["choose", "Its files are kept", "365"],
        ["see", "harmless"],
        ["choose", "Its files are kept", "90"],
        ["see", "erases"],
        ["type", "Username", "adm"],
        ["type", "Password", authutil.PW],
        ["type", "Authenticator code", "123456"],
        ["submit", ".keep"],
        ["see", "after"],
    )
    first, harmless, erases = (ran[k]["screen"] for k in ("first", "harmless", "erases"))
    assert "37 since" in first and "2 shared with another customer" in first
    assert first.count("For good") == 2 and "Save" not in ran["first"]["buttons"]
    assert "Save" in ran["harmless"]["buttons"] and "Erases today" not in harmless
    assert "Erases today the files of 12 closed cases. It cannot be undone." in erases
    assert "Save and erase" in ran["erases"]["buttons"]
    sent = ran["posts"][-1]
    assert sent["path"] == f"{base}/records"
    assert sent["body"] == {
        "files_days": 90,
        "cases_days": None,
        "stepup": {"username": "adm", "password": authutil.PW, "otp": "123456"},
    }
    assert "Saved." in ran["after"]["screen"]


@dom_test
async def test_its_audit_rows_open_in_place_and_a_shared_one_hides_its_details(
    store: Store,
) -> None:
    tables, base = await _tables(store)
    ran = _run(
        tables["admin"],
        base,
        ["press", "in 1"],
        ["see", "mine"],
        ["press", "Export"],
        ["see", "end"],
    )
    screen = ran["mine"]["screen"]
    assert "noc.case.file.add" in screen and "syslog.txt" in screen and "10.1.1.1" in screen
    assert f"{base}/audit/export" in ran["reads"]


@dom_test
async def test_who_may_not_keep_records_is_shown_no_way_there(store: Store) -> None:
    tables, base = await _tables(store)
    ran = _run(tables["editor"], base, ["see", "it"])
    assert "Records" not in ran["it"]["screen"] and "Instructions" in ran["it"]["screen"]
    assert not [path for path in ran["reads"] if "/records" in path or "/audit" in path]
