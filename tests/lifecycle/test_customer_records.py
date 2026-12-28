"""ADR #611 — how long a customer's closed cases are kept, and its part of the audit log.

Two customers are always here: what one asks to be erased must never take what the other keeps, and
neither reads what is in the log of the other's.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import asyncpg
import pytest

import plugenv
import walls
from netcorenoc.crosscutting.auditing import audit
from netcorenoc.engine.noc import case_ops, keeping
from netcorenoc.store.core import rows

import authutil
import pgtemp

chat, estate = plugenv.chat, plugenv.estate
Estate = plugenv.Estate
DAY = 86400.0
SRC = Path(audit.__file__).parents[2]
FILE = b"interface up at 03:14\n"


@pytest.fixture
async def owner(estate: Estate, db_url: str) -> AsyncIterator[asyncpg.Connection]:
    raw = await walls.owner(db_url)
    yield raw
    await raw.close()


async def _closed(
    estate: Estate, days: float, customer: str = "Acme", shared: str | None = None, **more: Any
) -> int:
    """A case with a post and a file, closed ``days`` ago; ``shared`` has equipment in it too."""
    sid = await estate.case(customer, title="Fibre cut at Rua Azul", **more)
    if shared is not None:
        await estate.shares(sid, shared)
    await estate.says(sid, "the customer called about Rua Azul")
    sent = await estate.admin.post(
        f"/api/noc/cases/{sid}/files", params={"name": "syslog.txt"}, content=FILE
    )
    assert sent.status_code == 200, sent.text
    await estate.resolve(sid)
    async with estate.store.lock:
        await case_ops.close(estate.store, sid, time.time() - days * DAY)
        await estate.store.commit()
    return sid


async def _keep(client: Any, org: int, files: int | None, cases: int | None) -> Any:
    body = {"files_days": files, "cases_days": cases, **authutil.STEP_UP}
    return await client.post(f"/api/noc/customers/{org}/records", json=body)


async def _said(owner: asyncpg.Connection, sid: int) -> dict[str, int]:
    """What is still written about a case, by table."""
    tables = ("noc_case_post", "noc_case_file", "noc_case_cycle", "noc_case_change")
    out = {}
    for table in tables:
        sql = f"SELECT count(*) FROM {table} WHERE situation_id = $1"
        out[table] = int(await owner.fetchval(sql, sid))
    return out


async def test_nothing_goes_until_somebody_says_so(
    estate: Estate, owner: asyncpg.Connection
) -> None:
    sid = await _closed(estate, 4000)
    assert await keeping.sweep(estate.store) == {"cases": 0, "files": 0}
    assert (await _said(owner, sid))["noc_case_file"] == 1
    org = estate.customers["Acme"]
    got = (await estate.admin.get(f"/api/noc/customers/{org}/records")).json()
    assert got["files_days"] is None and got["cases_days"] is None
    assert got["closed"] == 1 and got["erases"] == {"files": 0, "cases": 0}
    asked = f"/api/noc/customers/{org}/records?files_days=90&cases_days=3650"
    assert (await estate.admin.get(asked)).json()["erases"] == {"files": 1, "cases": 1}


async def test_the_files_go_first_and_the_case_says_they_did(
    estate: Estate, owner: asyncpg.Connection
) -> None:
    old, young, open_ = (
        await _closed(estate, 100),
        await _closed(estate, 80, device="10.0.0.2"),
        await estate.case("Acme", device="10.0.0.3"),
    )
    org = estate.customers["Acme"]
    kept = await _keep(estate.admin, org, 90, 365)
    assert kept.status_code == 200, kept.text
    assert (kept.json()["files_days"], kept.json()["cases_days"]) == (90, 365)
    assert await keeping.sweep(estate.store) == {"cases": 0, "files": 1}
    assert await keeping.sweep(estate.store) == {"cases": 0, "files": 0}, "and once"
    files = (await estate.admin.get(f"/api/noc/cases/{old}/files")).json()["files"]
    assert files[0]["removed_by"] == "retention" and files[0]["name"] == "syslog.txt"
    assert "Rua Azul" in json.dumps(await estate.feed(old)), "what was written stays"
    kept_file = await owner.fetchval(
        "SELECT content FROM noc_case_file WHERE situation_id = $1", young
    )
    assert kept_file == FILE and (await _said(owner, open_))["noc_case_post"] > 0


async def test_a_case_past_its_time_keeps_its_dates_and_nothing_that_was_written(
    estate: Estate, owner: asyncpg.Connection
) -> None:
    sid = await _closed(estate, 400)
    before = await owner.fetchrow(
        "SELECT status, priority, opened_at, status_at, resolution, customers FROM noc_case "
        "WHERE situation_id = $1",
        sid,
    )
    org = estate.customers["Acme"]
    assert (await _keep(estate.admin, org, None, 365)).status_code == 200
    assert await keeping.sweep(estate.store) == {"cases": 1, "files": 0}
    assert (await _said(owner, sid)) | {"noc_case_cycle": 0} == dict.fromkeys(
        ("noc_case_post", "noc_case_file", "noc_case_cycle", "noc_case_change"), 0
    )
    after = await owner.fetchrow(
        "SELECT status, priority, opened_at, status_at, resolution, customers FROM noc_case "
        "WHERE situation_id = $1",
        sid,
    )
    assert before == after, "its row is what the figures are made of"
    seen = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
    assert seen["erased_at"] and "Rua Azul" not in json.dumps(seen)
    told = await owner.fetchrow(
        "SELECT details, customers FROM audit_log WHERE action = 'noc.records.erase'"
    )
    assert json.loads(told["details"]) == {"what": "cases", "cases": [sid]}
    assert told["customers"] == [org]
    assert (await audit.verify_chain(estate.store)).ok


async def test_a_case_of_two_customers_waits_for_both(
    estate: Estate, owner: asyncpg.Connection
) -> None:
    """What Vivo must keep, Acme's rule does not take."""
    sid = await _closed(estate, 400, shared="Vivo")
    acme, vivo = estate.customers["Acme"], estate.customers["Vivo"]
    assert (await _keep(estate.admin, acme, 90, 90)).status_code == 200
    assert await keeping.sweep(estate.store) == {"cases": 0, "files": 0}
    assert (await _keep(estate.admin, vivo, 90, 730)).status_code == 200
    assert await keeping.sweep(estate.store) == {"cases": 0, "files": 1}, "both let the files go"
    assert (await _said(owner, sid))["noc_case_post"] > 0
    assert (await _keep(estate.admin, vivo, 90, 365)).status_code == 200
    assert await keeping.sweep(estate.store) == {"cases": 1, "files": 0}


async def test_erasing_takes_the_persons_own_proof_and_a_mistake_is_refused(
    estate: Estate,
) -> None:
    await _closed(estate, 400)
    path = f"/api/noc/customers/{estate.customers['Acme']}/records"
    bare = await estate.admin.post(path, json={"files_days": 90})
    assert bare.status_code == 400 and "stepup" in bare.json()["detail"]
    proof = authutil.STEP_UP["stepup"] | {"password": "not the one"}
    wrong = {"files_days": 90, "stepup": proof}
    assert (await estate.admin.post(path, json=wrong)).status_code == 403
    # Nothing to erase today, nothing to prove.
    assert (await estate.admin.post(path, json={"files_days": 3650})).status_code == 200
    for body in ({"files_days": 29}, {"cases_days": 0}, {"files_days": 4000}, {"days": 90}):
        assert (await estate.admin.post(path, json=body)).status_code == 422, body
    assert await keeping.sweep(estate.store) == {"cases": 0, "files": 0}


@pytest.mark.skipif(not pgtemp.split_roles(), reason="one role owns the schema")
async def test_the_runtime_role_can_erase_nothing_by_itself(estate: Estate) -> None:
    """The function decides what is due; the setting it uses opens nothing to anybody else."""
    sid, store = await _closed(estate, 400), estate.store
    async with store.lock:
        assert await store.erase_cases("cases", 100) == [], "no rule, nothing due"
        await store.rollback()
        for sql in (
            "UPDATE noc_case SET solution = '' WHERE situation_id = ?",
            "DELETE FROM noc_case_post WHERE situation_id = ?",
            "DELETE FROM noc_case_file WHERE situation_id = ?",
        ):
            await store.conn.execute("SELECT set_config('netcorenoc.prune', 'case', true)")
            with pytest.raises(asyncpg.PostgresError):
                await store.conn.execute(sql, (sid,))
            await store.rollback()


async def test_each_customers_admin_reads_its_own_part_of_the_log(estate: Estate) -> None:
    acme, vivo = estate.customers["Acme"], estate.customers["Vivo"]
    mine = await _closed(estate, 1)
    both = await _closed(estate, 1, device="10.0.0.2", shared="Vivo")
    theirs = await _closed(estate, 1, customer="Vivo", device="10.0.0.3")
    rita = await estate.person("rita", "admin", "Acme")
    assert (await rita.get("/api/audit")).status_code == 403, "the whole log is not hers"
    assert (await rita.get(f"/api/noc/customers/{vivo}/audit")).status_code == 404
    assert (await rita.get(f"/api/noc/customers/{vivo}/records")).status_code == 404
    got = (await rita.get(f"/api/noc/customers/{acme}/audit?limit=500")).json()["rows"]
    files = {r["object_id"]: r for r in got if r["action"] == "noc.case.file.add"}
    assert set(files) == {str(mine), str(both)} and str(theirs) not in files
    assert "syslog.txt" in files[str(mine)]["details"]
    assert files[str(both)]["shared"] and files[str(both)]["details"] == "{}"
    # Whoever answers for both reads it whole.
    whole = (await estate.admin.get(f"/api/noc/customers/{acme}/audit?limit=500")).json()["rows"]
    assert all("shared" not in r for r in whole)
    denied = await estate.admin.get(f"/api/noc/customers/{acme}/audit?outcome=denied")
    assert all(r["outcome"] == "denied" for r in denied.json()["rows"])
    editor = await estate.person("eva", "editor", "Acme")
    assert (await editor.get(f"/api/noc/customers/{acme}/audit")).status_code == 403


async def test_an_exported_line_proves_itself(estate: Estate) -> None:
    acme = estate.customers["Acme"]
    await _closed(estate, 1)
    await _closed(estate, 1, customer="Vivo", device="10.0.0.3")
    sent = await estate.admin.get(f"/api/noc/customers/{acme}/audit/export")
    lines = [json.loads(line) for line in sent.text.splitlines()]
    assert lines and all(acme in line["customers"] for line in lines)
    for line in lines:
        entry = line | {"details": json.loads(line["details"])}
        assert audit.compute_hash(line["prev_hash"], audit.canonical(entry)) == line["entry_hash"]
    assert (await audit.verify_chain(estate.store)).ok


async def test_whose_a_row_is_cannot_be_changed_unseen(
    estate: Estate, owner: asyncpg.Connection
) -> None:
    """It is under the row's hash: a row moved to another customer breaks the chain."""
    await _closed(estate, 1)
    assert (await audit.verify_chain(estate.store)).ok
    await owner.execute("ALTER TABLE audit_log DISABLE TRIGGER USER")
    for said in ([estate.customers["Vivo"]], None):
        await owner.execute(
            "UPDATE audit_log SET customers = $1 WHERE action = 'noc.case.file.add'", said
        )
        assert not (await audit.verify_chain(estate.store)).ok


def test_what_an_audit_row_names_belongs_to_somebody_or_to_nobody_on_purpose() -> None:
    """A kind of object a later change audits fails here until it is said whose it is."""
    from netcorenoc.store.access.audit_log import _WHOSE

    said = re.compile(r'object_type=\(?\s*"([a-z_]+)"')
    named = {n for f in SRC.rglob("*.py") for n in said.findall(f.read_text(encoding="utf-8"))}
    assert named - set(_WHOSE) == {
        *("audit_log", "autonomy", "backup_request", "backup_run", "class_rule", "config"),
        *("decider", "governance_policy", "ingest_gap", "instance", "league", "model_version"),
        *("notice", "quarantine", "route", "scorer_config", "search_run", "token", "user"),
        *("vault", "noc_agent", "noc_grant"),  # the estate's: its people, its agents, its vault
        "file",  # a catalogue brought in, for every customer
    }


async def test_a_limited_persons_act_continues_the_one_chain(estate: Estate) -> None:
    """The tail is read whole, whoever acts: a chain that forked would never verify again."""
    await _closed(estate, 1, customer="Vivo")
    rita = await estate.person("rita", "admin", "Acme")
    org = estate.customers["Acme"]
    assert (await rita.get(f"/api/noc/customers/{org}/audit")).status_code == 200
    await _closed(estate, 1, customer="Vivo", device="10.0.0.3")
    rows.limit(None)
    assert (await audit.verify_chain(estate.store)).ok
