"""ADR #535: the OpenAPI schema asks for an identity, and nobody who used it loses it.

`/openapi.json` was served to anyone (the ROADMAP's F41 item). Now `/api/openapi.json` answers any
signed-in person or token and refuses the rest; `/openapi.json` redirects there; the console's link,
a script that sends its token, `netcorenoc openapi` and the agents all still get the same document.
Every answer also leaves out uvicorn's `server` header.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from netcorenoc.__main__ import main
from netcorenoc.api.agents import agent_tools
from netcorenoc.api.app import openapi_document
from netcorenoc.store import Store

import authutil
import util


async def test_an_anonymous_caller_gets_no_schema(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    async with authutil.new_client(app) as anon:
        assert (await anon.get("/api/openapi.json")).status_code == 401
        for moved in (await anon.get("/openapi.json"), await anon.head("/openapi.json")):
            assert moved.status_code == 308
            assert moved.headers["location"] == "/api/openapi.json"
            assert moved.content == b"", "the old address serves nothing but the new one"


@pytest.mark.parametrize("role", ["viewer", "editor", "admin"])
async def test_any_signed_in_person_reads_the_schema(store: Store, role: str) -> None:
    """The console's link opens `/api/openapi.json` in a tab: the session's cookie is enough."""
    _engine, _queue, app = await authutil.make_env(store)
    client = await authutil.client_as(app, role)
    try:
        answer = await client.get("/api/openapi.json")
    finally:
        await client.aclose()
    assert answer.status_code == 200
    assert answer.json() == app.openapi()  # type: ignore[attr-defined]


async def test_a_script_that_sends_its_token_keeps_the_old_address(store: Store) -> None:
    """A generator that fetched `/openapi.json` adds its token and follows the redirect; a client
    keeps the `Authorization` header on a redirect to the same origin."""
    _engine, _queue, app = await authutil.make_env(store)
    token = await authutil.make_token(store, "generator", "viewer")
    async with authutil.new_client(app) as client:
        answer = await client.get(
            "/openapi.json", headers={"Authorization": f"Bearer {token}"}, follow_redirects=True
        )
    assert answer.status_code == 200
    assert [r.status_code for r in answer.history] == [308]
    assert answer.json() == app.openapi()  # type: ignore[attr-defined]


async def test_the_offline_schema_is_the_served_one(store: Store, tmp_path: Path) -> None:
    """`netcorenoc openapi` needs no database, no network and no token, and writes exactly what the
    appliance serves — so a generator in a customer's build can do without the appliance."""
    _engine, _queue, app = await authutil.make_env(store)
    served = app.openapi()  # type: ignore[attr-defined]
    assert openapi_document() == served
    target = tmp_path / "openapi.json"
    assert main(["openapi", "--output", str(target)]) == 0
    assert json.loads(target.read_text(encoding="utf-8")) == served


async def test_an_agents_tools_are_read_in_the_process(store: Store) -> None:
    """Agents and the MCP endpoint build their tools from `app.openapi()`, not over HTTP: the guard
    on the route takes none of them away."""
    _engine, _queue, app = await authutil.make_env(store)
    token = await authutil.make_token(store, "agent-like", "editor")
    _headers, tools = await agent_tools.toolbox(app, token)
    assert "noc_check_playbook" in tools and len(tools) > 20


async def test_the_appliance_names_no_server(
    db_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Over a real socket, where uvicorn adds its headers: no `server`, and `date` kept."""
    from netcorenoc import runner
    from netcorenoc.api import QuietServer
    from netcorenoc.crosscutting.process.settings import Settings

    servers: list[Any] = []

    class Watched(QuietServer):
        def __init__(self, config: Any) -> None:
            super().__init__(config)
            servers.append(self)

    monkeypatch.setattr(runner, "QuietServer", Watched)
    port = util.free_port()
    settings = Settings(
        database_url=db_url,
        http_host="127.0.0.1",
        http_port=port,
        trap_host="127.0.0.1",
        trap_port=util.free_port(),
        data_dir=str(tmp_path),
        spool_dir=str(tmp_path / "spool"),
        secret_key_file=str(tmp_path / "secret.key"),
        secrets_key_file=str(tmp_path / "secrets.key"),
    )
    task = asyncio.create_task(runner.run(settings))
    try:
        deadline = time.monotonic() + 30
        while not (servers and servers[0].started):
            assert not task.done(), task.exception() if task.done() else None
            assert time.monotonic() < deadline, "the appliance never started serving"
            await asyncio.sleep(0.1)
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            answers = [await client.get(path) for path in ("/healthz", "/openapi.json", "/")]
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    assert [a.status_code for a in answers] == [200, 308, 200]
    for answer in answers:
        assert "server" not in answer.headers, answer.headers
        assert "date" in answer.headers
