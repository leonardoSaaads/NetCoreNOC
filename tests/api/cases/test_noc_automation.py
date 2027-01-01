"""The executor through the API, and a playbook running a case end to end (ADRs #462, #463).

Against a real SSH server in process: an agent's lease becomes one read-only command and its
answer — never the credential; the host key is pinned; every act is audited under the agent's
name and, when a case is named, posted to its feed. A playbook matching a new case runs before the
NOC is called: the owner's example — the alarm is no longer active on the device, so the case is
resolved and its traps cleared — and, when the device says otherwise, the case reaches the queue.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

import asyncssh
import httpx
import pytest

from netcorenoc.api.cases import case_close
from netcorenoc.engine.noc import case_loop, case_ops, playbook, routine_walk, runbook
from netcorenoc.ingest.wire.events import Varbind
from netcorenoc.store import Store

import authutil
import util

PASSWORD = "Backbone-r00t-only-the-executor-sees"
STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}
ANSWER = {"show alarm list active-alarms type ALL": "No active alarms\n"}


class _Server(asyncssh.SSHServer):
    def begin_auth(self, username: str) -> bool:
        return True

    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        return username == "noc" and password == PASSWORD


async def _answer(process: Any) -> None:
    process.stdout.write(ANSWER.get(process.command or "", "% unknown\n"))
    process.exit(0)


@pytest.fixture
async def device_port() -> AsyncIterator[int]:
    key = asyncssh.generate_private_key("ssh-ed25519")
    server = await asyncssh.create_server(
        _Server, "127.0.0.1", 0, server_host_keys=[key], process_factory=_answer
    )
    try:
        yield int(server.sockets[0].getsockname()[1])
    finally:
        server.close()
        await server.wait_closed()


async def _agent_with_access(
    store: Store, app: Any, port: int
) -> tuple[httpx.AsyncClient, int, str]:
    """A credential for the device, agents switched on, a token named an agent; its client and
    the credential's id and token ref."""
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post(
            "/api/noc/secrets",
            json={
                "name": "device ssh",
                "kind": "ssh_password",
                "access_level": "view_only",
                "host": "127.0.0.1",
                "port": port,
                "monitor": False,
                "fields": {"username": "noc", "password": PASSWORD},
            },
        )
        sid = int(made.json()["id"])
        on = await admin.post(
            f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP}
        )
        assert on.status_code == 200, on.text
        # Admin-role: writing playbooks is an admin's power (ADR #463); narrowed in production.
        value = await authutil.make_token(store, "diagnoser", "admin")
        async with store.reading():
            token_id = next(
                int(t["id"]) for t in await store.list_tokens() if t["name"] == "diagnoser"
            )
        named = await admin.post(
            "/api/noc/grants",
            json={"subject": f"token:{token_id}", "role": "agent", "enabled": True, "stepup": STEP},
        )
        assert named.status_code == 200, named.text
    finally:
        await admin.aclose()
    agent = authutil.new_client(app)
    agent.headers["Authorization"] = f"Bearer {value}"
    return agent, sid, f"token:{token_id}"


async def test_an_agent_runs_a_read_only_command_with_its_lease(
    store: Store, device_port: int
) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    agent, secret_id, _ref = await _agent_with_access(store, app, device_port)
    try:
        lent = (
            await agent.post(
                f"/api/noc/secrets/{secret_id}/lease", json={"ttl_s": 600, "purpose": "diagnose"}
            )
        ).json()
        ran = await agent.post(
            "/api/noc/exec",
            json={
                "lease": lent["lease"],
                "action": "ssh",
                "command": "show alarm list active-alarms type ALL",
            },
        )
        assert ran.status_code == 200, ran.text
        body = ran.json()
        assert body["ok"] and body["output"] == {"untrusted": True, "text": "No active alarms\n"}
        assert PASSWORD not in ran.text
        async with store.reading():
            pinned = await store.noc_get_secret(secret_id, sealed=True)
        assert pinned is not None and str(pinned["host_key"]).startswith("ssh-ed25519 ")
        refused = await agent.post(
            "/api/noc/exec", json={"lease": lent["lease"], "action": "ssh", "command": "reload"}
        )
        assert refused.status_code == 400 and "read-only" in refused.json()["detail"]
        forged = await agent.post(
            "/api/noc/exec", json={"lease": lent["lease"] + "x", "action": "reach"}
        )
        assert forged.status_code == 403
        async with store.reading():
            actions = [r["action"] for r in await store.audit_all()]
        assert actions.count("noc.exec") == 1, "a refused command never reached the device"
    finally:
        await agent.aclose()


async def _open_case(store: Store, device: str) -> int:
    now = time.time()
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device=device, ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)  # ADR #480
        await store.commit()
    return sid


PLAYBOOK: dict[str, Any] = {
    "name": "Alarm already gone",
    "match": {"trap_oids": ["1.3.6.1.4.1"]},
    "timeout_s": 60,
    "start": "alarms",
    "steps": {
        "alarms": {
            "do": {"ssh": {"command": "show alarm list active-alarms type ALL"}},
            "next": [{"if": {"contains": "No active alarms"}, "go": "clear"}, {"go": "noc"}],
        },
        "clear": {
            "end": "resolve",
            "cause": "cleared_before_isolation",
            "solution": "Not active on the device; the clear trap never arrived.",
            "clear_alarms": True,
        },
        "noc": {"end": "queue", "note": "Still active on the device."},
    },
}


async def test_a_playbook_resolves_a_case_whose_alarm_is_gone_and_queues_one_that_is_not(
    store: Store, device_port: int
) -> None:
    engine, _queue, app = await authutil.make_env(store)
    agent, _secret, _ref = await _agent_with_access(store, app, device_port)
    try:
        stored = await agent.post("/api/noc/playbooks", json={"document": PLAYBOOK})
        assert stored.status_code == 200, stored.text
        bad = await agent.post(
            "/api/noc/playbooks",
            json={
                "document": {
                    **PLAYBOOK,
                    "steps": {
                        **PLAYBOOK["steps"],
                        "alarms": {
                            "do": {"ssh": {"command": "configure terminal"}},
                            "next": [{"go": "noc"}],
                        },
                    },
                }
            },
        )
        assert bad.status_code == 400 and "read-only" in bad.json()["detail"]
    finally:
        await agent.aclose()
    broker = case_close.automation_broker(store, engine)
    gone = await _open_case(store, "127.0.0.1")
    await case_loop.tick(store, automation=runbook.automation)
    async with store.reading():
        assert (await store.noc_case(gone) or {})["status"] == "auto"
    assert await runbook.run_case(store, gone, broker) == "resolved"
    async with store.reading():
        case = await store.noc_case(gone)
        posts = await store.noc_posts(gone)
        actions = [r["action"] for r in await store.audit_all()]
    assert case is not None and case["status"] == "resolved" and case["resolution"] == "automation"
    assert case["alarms_cleared"] and case["situation_status"] == "resolved"
    assert any("No active alarms" in p["body"] for p in posts), "the device's answer is in the feed"
    assert {"noc.exec", "noc.playbook.run", "alarm.clear"} <= set(actions)
    ANSWER["show alarm list active-alarms type ALL"] = "Port 3/4 LOS critical\n"
    try:
        burning = await _open_case(store, "127.0.0.1")
        await case_loop.tick(store, automation=runbook.automation)
        assert await runbook.run_case(store, burning, broker) == "queue"
        async with store.reading():
            queued = await store.noc_case(burning)
            cycles = await store.noc_case_cycles(burning)
        assert queued is not None and queued["status"] == "queue"
        assert [c["reason"] for c in cycles] == ["automation"]
    finally:
        ANSWER["show alarm list active-alarms type ALL"] = "No active alarms\n"


async def test_a_conclusion_that_cannot_be_applied_sends_the_case_to_the_noc(store: Store) -> None:
    """Left `auto`, a case whose leaf failed would be run again every two seconds, against the
    device each time; it goes to the queue instead, and the run is recorded as an error."""
    document = {
        "name": "Resolve at once",
        "match": {"trap_oids": ["1.3.6.1.4.1"]},
        "start": "done",
        "steps": {
            "done": {
                "end": "resolve",
                "cause": "cleared_before_isolation",
                "solution": "Nothing active on {ip}.",
            }
        },
    }
    async with store.lock:
        await store.noc_create_playbook(
            "Resolve at once", playbook.canonical(playbook.validate(document)), None, 0.0, "t"
        )
        await store.commit()

    async def refuse(sid: int, clear: bool, actor: str) -> bool:
        raise RuntimeError("the broker is unavailable")

    sid = await _open_case(store, "127.0.0.1")
    await case_loop.tick(store, automation=runbook.automation)
    broker = runbook.Broker(close=refuse, forget=lambda sid: None)
    assert await runbook.run_case(store, sid, broker) == "error"
    async with store.reading():
        case = await store.noc_case(sid)
        runs = await store.noc_runs(situation_id=sid)
    assert case is not None and case["status"] == "queue" and case["resolution"] is None
    assert [r["outcome"] for r in runs] == ["error"]


async def test_a_routine_is_matched_on_what_the_traps_say_and_knows_the_port(store: Store) -> None:
    """ADR #598. A situation has no severity of its own until a person or autonomy sets one: a
    routine for critical faults never ran on traps alone, though the case was shown critical. And
    the port, which the trap names, was the element's own address in its commands."""
    now = time.time()
    port = [
        Varbind(oid="1.3.6.1.2.1.2.2.1.1.40", kind="int", value="40"),
        Varbind(oid="1.3.6.1.2.1.2.2.1.2.40", kind="str", value="Optics0/0/0/1"),
    ]
    async with store.lock:
        sid = await store.create_situation(now, None)
        for oid, instance, varbinds in (
            ("1.3.6.1.4.1.9.9.138.2.0.1", "1040", []),  # it comes first and names no port
            ("1.3.6.1.6.3.1.1.5.3", "40", port),
        ):
            event = util.event("127.0.0.1", oid, instance, now, varbinds)
            await store.add_alarm_to_situation(sid, (await store.ingest(event)).alarm_id)
        await store.commit()
    async with store.reading():
        facts = await store.noc_situation_facts(sid)
    assert facts["severity"] == "major", "linkDown's, as the Broker shows it"
    assert playbook.matches({"match": {"severities": ["major"]}}, facts)
    assert not playbook.matches({"match": {"severities": ["critical"]}}, facts)
    assert routine_walk.base_values(facts) == {
        "ip": "127.0.0.1",
        "entity": "Optics0/0/0/1",
        "port": "0/0/0/1",
        "interface": "Optics0/0/0/1",
        "index": "40",
    }


async def test_a_routine_works_on_the_alarm_it_is_for_and_never_on_another_customers(
    store: Store,
) -> None:
    """ADR #600. A line amplifier was the root and the routine for the transponder ran its commands
    on it. It works on the first alarm of its vendor and interface — of the root's own customer."""
    now, sent = time.time(), []
    named = {"line": "Ots0/0/0/0", "transponder": "Optics0/0/0/1", "stranger": "Optics0/0/0/9"}
    async with store.lock:
        sid = await store.create_situation(now, None)
        for index, interface in enumerate(named.values(), 1):
            name = Varbind(oid=f"1.3.6.1.2.1.2.2.1.2.{index}", kind="str", value=interface)
            trap = "1.3.6.1.6.3.1.1.5.3"
            sent.append(
                await store.ingest(
                    util.event(f"127.0.0.{index}", trap, str(index), now + index, [name])
                )
            )
            await store.add_alarm_to_situation(sid, sent[-1].alarm_id)
        other = await store.create_organization("Other", "other", now)
        await store.set_ne_organization(await store.device_id("127.0.0.3", now), other)
        await store.commit()
    async with store.reading():
        facts = await store.noc_situation_facts(sid)
    assert facts["interface"] == "Ots0/0/0/0", "the root's"
    assert [p["interface"] for p in facts["places"]] == ["Ots0/0/0/0", "Optics0/0/0/1"]
    for_optics = {"match": {"interfaces": ["optics"]}}
    assert playbook.matches(for_optics, facts)
    there = playbook.located(for_optics, facts)
    assert (there["ip"], there["port"]) == ("127.0.0.2", "0/0/0/1")
    assert playbook.located({"match": {"severities": ["major"]}}, facts)["ip"] == "127.0.0.1"
    assert playbook.located({}, facts) == facts
    # Asked for by an agent or a person, it still works where its match says (ADR #616).
    asked = for_optics | {"on_demand": True}
    assert (playbook.runs_alone(for_optics), playbook.runs_alone(asked)) == (True, False)
    assert playbook.located(asked, facts) == there
    assert not playbook.matches({"match": {"interfaces": ["Optics0/0/0/9"]}}, facts)
    assert not playbook.matches({"match": {"interfaces": ["Optics"], "vendors": ["Nokia"]}}, facts)


async def test_a_run_somebody_asked_for_says_a_restart_interrupted_it(store: Store) -> None:
    """ADR #596: the case showed it running, then nothing. An `auto` case goes to the queue."""
    engine, _queue, _app = await authutil.make_env(store)
    asked, auto = await _open_case(store, "127.0.0.1"), await _open_case(store, "127.0.0.2")
    await case_loop.tick(store)
    async with store.lock:
        now = time.time()
        rid = await store.noc_create_playbook("Trace", "{}", None, now, "ana")
        for sid in (asked, auto):
            await store.noc_run_start(rid, 1, sid, now)
        await store.noc_case_move(auto, "auto", now, "system")
        await store.commit()
    loop = asyncio.create_task(runbook.run_loop(store, case_close.automation_broker(store, engine)))

    async def told() -> bool:
        async with store.reading():
            posts = [p["body"] for sid in (asked, auto) for p in await store.noc_posts(sid)]
        return sum("nterrupted" in body for body in posts) == 2

    try:
        await util.eventually(told)
    finally:
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)
    async with store.lock:
        assert await store.noc_runs_abandoned(time.time()) == {}, "each run is closed"
        assert {(await store.noc_case(s) or {})["status"] for s in (asked, auto)} == {"queue"}
        assert any("run it again" in p["body"] for p in await store.noc_posts(asked))


async def test_a_case_a_routine_leaves_waiting_keeps_the_name_people_know_it_by(
    store: Store,
) -> None:
    """Seen in the lab: the case was renamed to the routine's own name. An update with no title
    leaves the one it has, and gives a case with none the situation's."""
    await authutil.make_env(store)
    sid = await _open_case(store, "127.0.0.1")
    update = dict.fromkeys(
        ("description", "executive_summary", "current_analysis", "noc_next_step"), "No answer."
    ) | {"customer_next_step": "Nothing for now."}
    async with store.lock:
        now = time.time()
        await store.noc_case_move(sid, "auto", now, "system")
        case = await store.noc_case(sid) or {}
        assert case["title"] == "" and case["situation_name"]
        assert await case_ops.auto_pend(
            store,
            case,
            case_ops.SYSTEM,
            now,
            status="pending_connectivity",
            update=update,
            wait_s=600,
        )
        await store.commit()
    async with store.reading():
        waiting = await store.noc_case(sid) or {}
    assert waiting["status"] == "pending_connectivity"
    assert waiting["title"] == case["situation_name"]
