"""ADR #610 — a customer's rows are shown to nobody who was not given that customer.

The application limits what each person sees, and other tests hold it to that. These are of the wall
behind it, so **every read here is one with no filter at all**: what a forgotten `WHERE` would send.
Both customers have a row in every covered table, so an empty answer cannot pass for a limited one.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import pytest

import plugenv
import walls
from netcorenoc.store import Store
from netcorenoc.store.core import rows
from netcorenoc.store.core.connection import Connection

import authutil
import pgtemp

chat, estate = plugenv.chat, plugenv.estate
Estate = plugenv.Estate

pytestmark = pytest.mark.skipif(
    not pgtemp.split_roles(), reason="one role that owns the schema is subject to no policy"
)

#: What each table asks beyond a value of its columns' types: `{o}` is the customer, `{case}` its
#: case, and `{name}` the row this test made in another table.
SEEDS: dict[str, dict[str, Any]] = {
    "noc_customer": {},
    "noc_contact": {"party_kind": "customer"},
    "noc_customer_doc": {"sha256": "0" * 64},
    "noc_customer_mail": {},
    "noc_circuit": {"designation": "CIR-{o}"},
    "noc_sla": {},
    "noc_secret": {
        "ref": "sec_{o}",
        "kind": "ssh_password",
        "access_level": "view_only",
        "sealed": "ncs1:x",
        "organization_id": "{o}",
        "host": "10.0.0.{o}",
        "name": "secret {o}",
    },
    "noc_playbook": {"name": "routine {o}", "organization_id": "{o}"},
    "plugin": {
        "ref": "plg_000000000000000{o}",
        "place": "access",
        "handle": "own",
        "digest": "0" * 64,
    },
    "noc_case_post": {"author_kind": "person", "visibility": "all", "kind": "post"},
    "noc_outage": {"circuit_id": "{noc_circuit}"},
    "noc_secret_check": {"secret_id": "{noc_secret}", "trigger": "manual"},
    "noc_lease": {"secret_id": "{noc_secret}", "jti_hash": "jti-{o}"},
    "noc_playbook_version": {"playbook_id": "{noc_playbook}", "organization_id": "{o}"},
    "noc_playbook_run": {"playbook_id": "{noc_playbook}", "situation_id": "{case}"},
    "plugin_delivery": {"plugin_id": "{plugin}"},
    "plugin_memo": {"plugin_id": "{plugin}"},
    "plugin_ticket": {"plugin_id": "{plugin}"},
    "noc_case_file": {
        "post_id": "{noc_case_post}",
        "kind": "text",
        "mime": "application/octet-stream",
        "content": b"x",
        "sha256": "0" * 64,
    },
    "noc_case_reading": {"post_id": "{noc_case_post}"},
    "noc_case_mail": {"direction": "in", "outcome": "posted", "message_id": "<{o}@x>"},
    "noc_case_summary": {},
    "customer_keeping": {},
    "broker_access": {
        "ref": "access {o}",
        "broker_id": "{broker}",
        "kind": "snmp_community",
        "sealed": "ncs1:x",
    },
    "broker_share": {"broker_id": "{broker}"},
    "broker_collector": {"broker_id": "{broker}", "token_hash": "0" * 64},
    "watched_port": {"ne_id": "{ne}"},
    "port_sample": {"port_id": "{watched_port}"},
    "audit_log": {"outcome": "ok"},
}
#: Tables that carry a customer and are covered by the application alone, and why.
APPLICATION_ALONE = {
    "broker": "the network itself (0071, point 5)",
    "ne": "the network itself",
    "maintenance_window": "the network itself: a window over several customers' elements",
    "noc_case_change": "that something happened on a case, for the loop alone: no text",
    "noc_case_post_reader": "who may read a post: ids",
    "noc_playbook_draft": "a routine its author alone is checking",
}
VALUES = {
    "text": "x",
    "integer": 1,
    "smallint": 1,
    "bigint": 1,
    "boolean": False,
    "jsonb": "{}",
    "text[]": ["x"],
    "bytea": b"x",
    "double precision": 1.0,
}


async def _columns(owner: asyncpg.Connection, table: str) -> dict[str, str]:
    """The columns a row must bring, with their types."""
    found = await owner.fetch(
        "SELECT attname, format_type(atttypid, atttypmod) FROM pg_attribute "
        "WHERE attrelid = $1::regclass AND attnum > 0 AND NOT attisdropped "
        "AND attnotnull AND NOT atthasdef AND attidentity = ''",
        table,
    )
    return {str(r[0]): str(r[1]) for r in found}


async def _covered(owner: asyncpg.Connection) -> set[str]:
    found = await owner.fetch(
        "SELECT c.relname FROM pg_policy p JOIN pg_class c ON c.oid = p.polrelid "
        "WHERE c.relnamespace = 'netcorenoc'::regnamespace AND p.polname = 'customer_rows' "
        "AND c.relrowsecurity"
    )
    return {str(r[0]) for r in found}


@pytest.fixture
async def owner(estate: Estate, db_url: str) -> AsyncIterator[asyncpg.Connection]:
    raw = await walls.owner(db_url)
    yield raw
    await raw.close()


@pytest.fixture
async def both(estate: Estate, owner: asyncpg.Connection) -> dict[str, dict[str, int]]:
    """A row of Acme's and one of Vivo's in every covered table; Vivo's ids."""
    made: dict[str, dict[str, int]] = {}
    for customer, org in estate.customers.items():
        case = await estate.case(customer)
        broker = estate.brokers[customer]
        ne = await owner.fetchval("SELECT id FROM ne WHERE broker_id = $1 LIMIT 1", broker)
        ids: dict[str, int] = {"o": org, "case": case, "broker": broker, "ne": ne}
        for table, more in SEEDS.items():
            row: dict[str, Any] = {}
            for name, kind in (await _columns(owner, table)).items():
                if name == "organization_id":
                    row[name] = org
                elif name == "situation_id":
                    row[name] = case
                else:
                    row[name] = "now" if kind.startswith("timestamp") else VALUES[kind]
            for name, value in more.items():
                said = value.format(**ids) if isinstance(value, str) else value
                row[name] = int(said) if name.endswith("_id") and said.isdigit() else said
            if table == "audit_log":  # its number is the chain's to give, and its customers a list
                row |= {"id": 900_000 + org, "customers": [org]}
            names, spot, at = list(row), [], 0
            for value in row.values():
                at += value != "now"
                spot.append("now()" if value == "now" else f"${at}")
            got = await owner.fetchrow(
                f"INSERT INTO {table} ({', '.join(names)}) VALUES ({', '.join(spot)}) "
                "ON CONFLICT DO NOTHING RETURNING *",
                *(v for v in row.values() if v != "now"),
            )
            assert got is not None, table
            ids[table] = int(got["id"]) if "id" in got else 0
        made[customer] = ids
    return made


async def _count(store: Store, table: str) -> int:
    cur = await store.conn.execute(f"SELECT count(*) FROM {table}")
    row = await cur.fetchone()
    assert row is not None
    return int(row[0])


async def test_every_table_with_a_customer_is_covered_or_says_why(
    estate: Estate, owner: asyncpg.Connection
) -> None:
    """A table a later migration adds fails here until somebody decides."""
    found = await owner.fetch(
        "SELECT c.relname FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid "
        "WHERE c.relnamespace = 'netcorenoc'::regnamespace AND c.relkind = 'r' "
        "AND a.attname = 'organization_id' "
        "UNION SELECT c.relname FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid "
        "JOIN pg_policy p ON p.polrelid = k.confrelid WHERE k.contype = 'f' "
        "AND c.relnamespace = 'netcorenoc'::regnamespace"
    )
    covered = await _covered(owner)
    assert {str(r[0]) for r in found} - covered == set(APPLICATION_ALONE)
    assert covered == set(SEEDS), "a covered table has no row here, so nothing is proved of it"


async def test_a_read_with_no_filter_brings_only_what_was_given(
    estate: Estate, both: dict[str, dict[str, int]]
) -> None:
    store, acme = estate.store, estate.customers["Acme"]
    async with store.reading():
        whole = {table: await _count(store, table) for table in SEEDS}
        assert min(whole.values()) >= 2, whole
        rows.limit({acme})
        mine = {table: await _count(store, table) for table in SEEDS}
        rows.limit(estate.customers.values())
        # The log also has rows about no customer, the appliance's own: shown to neither.
        both_of = {table: await _count(store, table) for table in SEEDS if table != "audit_log"}
        assert both_of == {t: n for t, n in whole.items() if t != "audit_log"}
        with rows.nobody():
            assert {await _count(store, table) for table in SEEDS} == {0}
        rows.limit(None)
        assert {table: await _count(store, table) for table in SEEDS} == whole
    assert min(mine.values()) >= 1, mine
    assert {t for t in SEEDS if mine[t] >= whole[t]} == set(), "Vivo's rows were shown to Acme's"


async def test_what_another_customer_owns_cannot_be_written(
    estate: Estate, both: dict[str, dict[str, int]]
) -> None:
    store, vivo = estate.store, both["Vivo"]
    rows.limit({estate.customers["Acme"]})
    async with store.lock:
        gone = await store.conn.execute(
            "DELETE FROM noc_circuit WHERE id = ?", (vivo["noc_circuit"],)
        )
        assert gone.rowcount == 0
        with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError, match="row-level"):
            await store.conn.execute(
                "UPDATE noc_circuit SET organization_id = ? WHERE organization_id = ?",
                (vivo["o"], estate.customers["Acme"]),
            )
        await store.rollback()
        cur = await store.conn.execute("SELECT count(*) FROM noc_circuit")
        row = await cur.fetchone()
        assert row is not None and row[0] == 1, "after a rollback the limits still hold"
        await store.rollback()


async def test_two_tasks_on_one_connection_keep_their_own_limits(
    estate: Estate, both: dict[str, dict[str, int]]
) -> None:
    """The writer is one connection: the engine's batch, and every request that writes."""
    store = estate.store
    whole = await _count(store, "noc_circuit")

    async def reads(customers: set[int] | None, expected: int) -> None:
        rows.limit(customers)
        for _ in range(25):
            assert await _count(store, "noc_circuit") == expected
            await asyncio.sleep(0)

    async with asyncio.TaskGroup() as tasks:
        for name in ("Acme", "Vivo"):
            tasks.create_task(reads({estate.customers[name]}, 1))
        tasks.create_task(reads(None, whole))
        tasks.create_task(reads(set(), 0))
    assert await _count(store, "noc_circuit") == whole, "and this task kept its own"


async def test_a_request_cut_short_leaves_the_pool_as_it_was(
    estate: Estate, both: dict[str, dict[str, int]]
) -> None:
    """A page closed while its request was told whose it is: the connection goes back to the pool,
    and the next to take it is an admin, who must see everybody's."""
    store = estate.store
    assert store._db.pool is not None
    whole = await _count(store, "noc_circuit")
    for _ in range(store._db.pool.get_max_size() + 1):
        with pytest.raises(asyncio.CancelledError), rows.nobody():
            async with store.side_write():
                assert await _count(store, "noc_circuit") == 0
                raise asyncio.CancelledError
        async with store.reading():
            assert await _count(store, "noc_circuit") == whole


class _Cut:
    """A server that does what it is told, and whose answer to one statement never arrives."""

    def __init__(self, raw: asyncpg.Connection, at: str, instead: str | None = None) -> None:
        self.raw, self.at, self.instead = raw, at, instead

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    async def execute(self, text: str, *args: Any) -> str:
        cut = bool(self.at) and text.startswith(self.at)
        done = await self.raw.execute(self.instead if cut and self.instead else text, *args)
        if cut:
            self.at = ""
            raise asyncio.CancelledError
        return str(done)


async def test_what_the_server_was_told_is_not_taken_for_granted(
    estate: Estate, both: dict[str, dict[str, int]]
) -> None:
    """Cut between the server's hearing it and our knowing, and a COMMIT that the server refused,
    which takes back what was told inside it: the next statement tells it again."""
    store, acme = estate.store, estate.customers["Acme"]
    whole = await _count(store, "noc_circuit")
    assert store._db.pool is not None
    async with store._db.pool.acquire() as raw:
        for first, then, expected in ((None, {acme}, whole), ({acme}, None, 1)):
            conn = Connection(raw, implicit=True)
            rows.limit(first)
            await conn.execute("SELECT count(*) FROM noc_circuit")
            conn.raw = _Cut(raw, "SELECT set_config")
            rows.limit(then)
            with pytest.raises(asyncio.CancelledError):
                await conn.execute("SELECT count(*) FROM noc_circuit")
            rows.limit(first)
            cur = await conn.execute("SELECT count(*) FROM noc_circuit")
            got = await cur.fetchone()
            assert got is not None and got[0] == expected
            await conn.everyone()

        conn = Connection(raw, implicit=True)
        conn.raw = _Cut(raw, "COMMIT", instead="ROLLBACK")
        rows.limit({acme})
        await conn.execute("UPDATE noc_circuit SET designation = designation")
        with pytest.raises(asyncio.CancelledError):
            await conn.commit()
        cur = await conn.execute("SELECT count(*) FROM noc_circuit")
        got = await cur.fetchone()
        assert got is not None and got[0] == 1, "a refused COMMIT opened every customer's rows"
        await conn.everyone()


async def test_a_session_that_says_nothing_sees_nothing(
    estate: Estate, both: dict[str, dict[str, int]], db_url: str
) -> None:
    """Another tool with the appliance's own password, and a value that is not one of ours."""
    raw = await asyncpg.connect(db_url, server_settings={"search_path": "netcorenoc"})
    try:
        for said in (None, "", "*,1", "1 OR true", "1,", "{1}"):
            if said is not None:
                await raw.execute("SELECT set_config($1, $2, false)", rows.SETTING, said)
            assert await raw.fetchval("SELECT count(*) FROM noc_secret") == 0, said
    finally:
        await raw.close()


async def test_a_route_that_forgets_to_filter_is_answered_with_nothing(
    estate: Estate, both: dict[str, dict[str, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The application's own limit taken away: the person of Acme still learns nothing of Vivo."""
    from netcorenoc.crosscutting import shaping

    rita = await estate.person("rita", "editor", "Acme")
    vivo = both["Vivo"]
    paths = [
        f"/api/noc/customers/{vivo['o']}/circuits",
        f"/api/noc/customers/{vivo['o']}/plugins",
        "/api/noc/circuits",
    ]
    for path in paths[:2]:
        assert (await rita.get(path)).status_code == 404
    monkeypatch.setattr(shaping.Scope, "allows_org", lambda _self, _org: True)
    seen = [await rita.get(path) for path in paths]
    assert [r.status_code for r in seen] == [200, 200, 200], "the application no longer refuses"
    text = " ".join(r.text for r in seen)
    assert f"CIR-{estate.customers['Acme']}" in text
    assert f"CIR-{vivo['o']}" not in text and seen[1].json()["plugins"] == []
    # And nobody at all, before it is known who asks.
    stranger = authutil.new_client(estate.app)
    assert (await stranger.get(paths[2])).status_code == 401
    await stranger.aclose()


async def test_the_outages_of_a_shared_case_end_with_it_whoever_closes_it(
    estate: Estate, both: dict[str, dict[str, int]], owner: asyncpg.Connection
) -> None:
    """What must be written is, although the person who led to it sees only a part."""
    sid = await estate.case("Acme", device="10.0.0.7")
    circuit = both["Vivo"]["noc_circuit"]
    await owner.execute(
        "INSERT INTO noc_outage (circuit_id, situation_id, began_at, follows, created_at, "
        "created_by, updated_at, updated_by) VALUES ($1, $2, now(), true, now(), 'x', now(), 'x')",
        circuit,
        sid,
    )
    rows.limit({estate.customers["Acme"]})
    await estate.resolve(sid)
    rows.limit(None)
    ended = await owner.fetchval("SELECT ended_at FROM noc_outage WHERE situation_id = $1", sid)
    assert ended is not None and abs(time.time() - ended.timestamp()) < 60
