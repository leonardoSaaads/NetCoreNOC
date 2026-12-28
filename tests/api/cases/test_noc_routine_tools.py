"""Routines as tools through the API (ADR #533): the guide, a draft checked, a run with inputs and
no case, a routine built from another, and the credentials a run may use.

Against the in-process SSH device of `test_noc_automation.py`, answering the owner's own command
(`xcvrs show xcvr 32`) as a Ciena Waveserver would.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest
import test_noc_automation as automation
import test_noc_routines as routines

from netcorenoc.engine.noc import executor, probes, routine_examples
from netcorenoc.store import Store

import authutil

device_port = automation.device_port
SHOW = "XCVR 32\n  AdminState : UP\n  LinkStatus : DOWN\n  Rx Power   -40.0 dBm\n"


def _zayo(host: str = "127.0.0.1") -> dict[str, Any]:
    doc = copy.deepcopy(routine_examples.ZAYO_PORT)
    doc["inputs"]["host"]["default"] = host
    return doc


def _caller(callee: int, **inputs: Any) -> dict[str, Any]:
    return {
        "name": "Circuit check, built on the port check",
        "inputs": {"xcvr": {"type": "number", "description": "the XCVR"}},
        "start": "port",
        "steps": {
            "port": {
                "do": {"routine": {"id": callee, "inputs": inputs}},
                "next": [
                    {"if": {"value": "port.result", "is": "link_down"}, "go": "carrier"},
                    {"go": "fine"},
                ],
            },
            "carrier": {
                "end": "report",
                "result": "call_zayo",
                "summary": "{port.summary} (LinkStatus {port.link})",
            },
            "fine": {"end": "report", "result": "fine", "summary": "{port.summary}"},
        },
    }


async def test_the_guide_and_a_draft_checked_before_it_is_stored(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    lead = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        guide = await lead.get("/api/noc/playbooks/guide")
        assert guide.status_code == 200, guide.text
        assert "zayo_port_down" in guide.json()["examples"]
        assert (await viewer.get("/api/noc/playbooks/guide")).status_code == 403

        good = await lead.post("/api/noc/playbooks/check", json={"document": _zayo()})
        assert good.status_code == 200 and good.json()["valid"], good.text
        assert good.json()["contract"]["inputs"]["xcvr"]["required"]
        assert good.json()["warnings"] == []

        status = copy.deepcopy(_zayo())
        status["steps"]["read"]["next"][2]["if"] = {"value": "read.detail", "has": "DOWN"}
        warned = (await lead.post("/api/noc/playbooks/check", json={"document": status})).json()
        assert warned["valid"] and warned["warnings"][0].startswith("steps.read.next[2]")

        bad = copy.deepcopy(_zayo())
        bad["steps"]["read"]["do"]["ssh"]["command"] = "xcvrs set xcvr {xcvr} admin down"
        refused = (await lead.post("/api/noc/playbooks/check", json={"document": bad})).json()
        assert not refused["valid"] and refused["error"].startswith("steps.read.do.ssh.command")

        unknown = await lead.post("/api/noc/playbooks/check", json={"document": _caller(999)})
        assert not unknown.json()["valid"] and "no such routine" in unknown.json()["error"]
        async with store.reading():
            assert await store.noc_playbooks() == [], "a check stores nothing"
    finally:
        await lead.aclose()
        await viewer.aclose()


async def test_the_owners_routine_runs_as_a_tool_with_its_inputs_and_no_case(
    store: Store, device_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(automation.ANSWER, "xcvrs show xcvr 32", SHOW)
    _engine, _queue, app = await authutil.make_env(store)
    estate = await routines._estate(store, app, device_port)
    lead = await authutil.client_as(app, "admin")
    agent = routines._as(app, estate["keys"][1])
    try:
        made = await lead.post("/api/noc/playbooks", json={"document": _zayo()})
        assert made.status_code == 200, made.text
        rid = made.json()["id"]
        assert made.json()["match"] is None and made.json()["contract"]["runs_alone"] is False

        listed = (await agent.get("/api/noc/playbooks")).json()["playbooks"]
        assert listed[0]["contract"]["inputs"]["xcvr"]["type"] == "number"

        missing = await agent.post(f"/api/noc/playbooks/{rid}/run", json={})
        assert missing.status_code == 400 and "inputs.xcvr: required" in missing.text

        ran = await agent.post(f"/api/noc/playbooks/{rid}/run", json={"inputs": {"xcvr": 32}})
        assert ran.status_code == 200, ran.text
        body = ran.json()
        assert body["result"] == "link_down" and body["end"] == "report"
        assert body["summary"] == (
            "Circuit FBDK/249935/002/ZFS down: XCVR 32 AdminState UP, LinkStatus DOWN."
        )
        assert "Zayo by email" in body["recommend"]
        assert body["values"]["link"] == "DOWN" and body["values"]["host"] == "127.0.0.1"
        assert body["steps"][0]["output"]["untrusted"], "a device's words are marked"
        assert automation.PASSWORD not in ran.text

        async with store.reading():
            runs = await store.noc_runs(playbook_id=rid)
            audit = [r for r in await store.audit_all() if r["action"] == "noc.playbook.run"]
        assert runs[0]["situation_id"] is None and runs[0]["outcome"] == "advised"
        assert audit[-1]["object_type"] == "noc_playbook" and audit[-1]["object_id"] == str(rid)
        shown = (await lead.get(f"/api/noc/playbooks/{rid}")).json()["recent_runs"]
        assert shown[0]["situation_id"] is None
    finally:
        await lead.aclose()
        await agent.aclose()


async def test_a_routine_built_from_another_reads_its_answer(
    store: Store, device_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(automation.ANSWER, "xcvrs show xcvr 32", SHOW)
    _engine, _queue, app = await authutil.make_env(store)
    estate = await routines._estate(store, app, device_port)
    lead = await authutil.client_as(app, "admin")
    try:
        port = (await lead.post("/api/noc/playbooks", json={"document": _zayo()})).json()["id"]
        lacking = await lead.post("/api/noc/playbooks", json={"document": _caller(port)})
        assert lacking.status_code == 400 and "inputs.xcvr: routine" in lacking.text, (
            "a call that omits an input the callee requires is refused when stored"
        )
        made = await lead.post(
            "/api/noc/playbooks", json={"document": _caller(port, xcvr="{xcvr}")}
        )
        assert made.status_code == 200, made.text
        assert made.json()["calls"] == [port]
        cid = made.json()["id"]
        ran = (
            await lead.post(f"/api/noc/playbooks/{cid}/run", json={"inputs": {"xcvr": 32}})
        ).json()
        assert ran["result"] == "call_zayo", ran
        assert (
            ran["summary"].startswith("Circuit FBDK/249935/002/ZFS down")
            and "(LinkStatus DOWN)" in ran["summary"]
        )
        assert [s["step"] for s in ran["steps"]] == ["port/read", "port"], (
            "the callee's steps, then its own"
        )

        itself = await lead.post(
            f"/api/noc/playbooks/{cid}",
            json={"document": _caller(cid, xcvr="{xcvr}"), "note": "loop"},
        )
        assert itself.status_code == 400 and "itself" in itself.text

        high = await lead.post("/api/noc/playbooks", json={"document": _zayo(), "tier": 2})
        above = await lead.post(
            "/api/noc/playbooks", json={"document": _caller(high.json()["id"], xcvr="1")}
        )
        assert above.status_code == 400 and "above this one's tier 1" in above.text

        theirs = await lead.post(
            "/api/noc/playbooks", json={"document": _zayo(), "customer_id": estate["other"]}
        )
        mine = await lead.post(
            "/api/noc/playbooks",
            json={
                "document": _caller(theirs.json()["id"], xcvr="1"),
                "customer_id": estate["acme"],
            },
        )
        assert mine.status_code == 400 and "another customer's" in mine.text
        # F170, seen live: a check with no customer said only "another customer's"; the agent
        # dropped the call and copied the steps. It now says what to give.
        unsaid = await lead.post(
            "/api/noc/playbooks/check", json={"document": _caller(theirs.json()["id"], xcvr="1")}
        )
        assert "this one is every customer's: give the `customer_id`" in unsaid.json()["error"]

        await lead.post(f"/api/noc/playbooks/{port}/enabled", json={"enabled": False})
        off = (
            await lead.post(f"/api/noc/playbooks/{cid}/run", json={"inputs": {"xcvr": 32}})
        ).json()
        assert off["result"] == "fine" and "none this run may call" in off["summary"], (
            "a callee switched off is a failed step, and the caller's tree decides"
        )
    finally:
        await lead.aclose()


async def test_a_replaced_routine_keeps_the_customer_and_tier_its_writer_left_out(
    store: Store, device_port: int
) -> None:
    """F170, seen live: an agent replaced a Vivo routine's tree alone, and the routine became every
    customer's — no longer reading with Vivo's credentials, and free to match anyone's cases. Left
    out is kept; ``null`` is said, and makes it every customer's."""
    _engine, _queue, app = await authutil.make_env(store)
    estate = await routines._estate(store, app, device_port)
    lead = await authutil.client_as(app, "admin")
    try:
        made = await lead.post(
            "/api/noc/playbooks",
            json={"document": _zayo(), "customer_id": estate["acme"], "tier": 2},
        )
        assert made.status_code == 200, made.text
        rid = made.json()["id"]

        better = {**_zayo(), "description": "Reads the port; says whether the circuit is down."}
        kept = await lead.post(f"/api/noc/playbooks/{rid}", json={"document": better})
        assert kept.status_code == 200, kept.text
        assert (kept.json()["customer_id"], kept.json()["tier"]) == (estate["acme"], 2)
        assert kept.json()["version"] == 2 and kept.json()["warnings"] == []

        status = copy.deepcopy(better)
        status["steps"]["read"]["next"][2]["if"] = {"value": "read.detail", "has": "DOWN"}
        warned = (await lead.post(f"/api/noc/playbooks/{rid}", json={"document": status})).json()
        assert warned["warnings"][0].startswith("steps.read.next[2]"), "said by the write as well"

        shared = await lead.post(
            f"/api/noc/playbooks/{rid}", json={"document": better, "customer_id": None}
        )
        assert shared.status_code == 200, shared.text
        assert (shared.json()["customer_id"], shared.json()["tier"]) == (None, 2)
        assert shared.json()["version"] == 4
    finally:
        await lead.aclose()


async def test_a_run_uses_only_its_customers_credentials(
    store: Store, device_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The device's credential is Globex's. Acme's routine, run on Acme's case — whose element has
    that address — may not use it: the step answers that no credential covers the host."""
    monkeypatch.setitem(automation.ANSWER, "xcvrs show xcvr 32", SHOW)
    _engine, _queue, app = await authutil.make_env(store)
    estate = await routines._estate(store, app, device_port)
    async with store.lock:
        await store.conn.execute(
            "UPDATE noc_secret SET organization_id = ? WHERE host = '127.0.0.1'", (estate["other"],)
        )
        await store.commit()
    lead = await authutil.client_as(app, "admin")
    try:
        doc = _zayo()
        doc["inputs"]["host"]["default"] = "{ip}"
        made = await lead.post(
            "/api/noc/playbooks", json={"document": doc, "customer_id": estate["acme"]}
        )
        rid = made.json()["id"]
        sid = await routines._case_of(store, estate["acme"])
        ran = await lead.post(
            f"/api/noc/playbooks/{rid}/run", json={"situation_id": sid, "inputs": {"xcvr": 32}}
        )
        assert ran.status_code == 200, ran.text
        assert ran.json()["result"] == "no_access"
        assert "no SSH credential" in ran.json()["summary"]

        globex = await routines._case_of(store, estate["other"])
        async with store.lock:  # the same address, now Globex's element
            await store.conn.execute(
                "UPDATE ne SET organization_id = ? WHERE host(ip) = '127.0.0.1'", (estate["other"],)
            )
            await store.commit()
        shared = _zayo()
        shared["name"] = "Shared port check"
        sid2 = (await lead.post("/api/noc/playbooks", json={"document": shared})).json()["id"]
        theirs = await lead.post(
            f"/api/noc/playbooks/{sid2}/run", json={"situation_id": globex, "inputs": {"xcvr": 32}}
        )
        assert theirs.json()["result"] == "link_down", "on Globex's case, Globex's credential"
        feed = (await lead.get(f"/api/noc/cases/{globex}/feed")).text
        assert "`xcvrs show xcvr 32` on 127.0.0.1" in feed, "the feed names the command that ran"
        assert "{xcvr}" not in feed, "not the routine's template"
    finally:
        await lead.aclose()


async def test_ping_needs_no_credential(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    async def ping(host: str, *, count: int = 3, timeout: float = 10.0) -> executor.Outcome:
        asked.append(host)
        values = (("loss_pct", "0.0"), ("received", str(count)))
        return executor.Outcome(True, "ping", "", f"{count}/{count} answered", 1.0, values=values)

    monkeypatch.setattr(probes, "ping", ping)
    _engine, _queue, app = await authutil.make_env(store)
    lead = await authutil.client_as(app, "admin")
    try:
        doc = {
            "name": "Does it answer",
            "inputs": {"host": {"type": "host", "description": "the far end"}},
            "start": "ping",
            "steps": {
                "ping": {
                    "do": {"ping": {"host": "{host}", "count": 2}},
                    "next": [{"if": {"ok": True}, "go": "up"}, {"go": "down"}],
                },
                "up": {"end": "report", "result": "up", "summary": "loss {ping.loss_pct}%"},
                "down": {"end": "report", "result": "down", "summary": "{ping.detail}"},
            },
        }
        rid = (await lead.post("/api/noc/playbooks", json={"document": doc})).json()["id"]
        ran = await lead.post(
            f"/api/noc/playbooks/{rid}/run", json={"inputs": {"host": "198.51.100.7"}}
        )
        assert ran.json()["result"] == "up" and ran.json()["summary"] == "loss 0.0%"
        assert asked == ["198.51.100.7"]
        async with store.reading():
            assert await store.noc_list_secrets() == [], "no credential exists, none was needed"
            exec_rows = [r for r in await store.audit_all() if r["action"] == "noc.exec"]
        assert (
            exec_rows[-1]["object_type"] == "host" and exec_rows[-1]["object_id"] == "198.51.100.7"
        )
    finally:
        await lead.aclose()
