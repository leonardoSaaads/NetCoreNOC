"""ADR #512 — the proxy ships alone, tests its own path, and the server shows what it reports.

* the proxy is one file built from the appliance's code: it runs with Python alone, and every module
  in it imports the standard library and its own modules — never the appliance's SNMP stack;
* its configuration is one INI file, and each mistake is refused in a sentence naming the setting;
* ``netcorenoc-proxy test`` names the step that fails and what to do, and its probe reaches the
  broker's page without counting as a batch; a heartbeat carries the backlog and the drops;
* the appliance serves the proxy, its installers and ``SHA256SUMS`` to anyone, and nothing more.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

from netcorenoc.api.web import proxy_download
from netcorenoc.proxy import config, credential, diagnose, package
from netcorenoc.store import Store

import authutil

TOKEN = "ncp_" + "A" * 43


def _imports(source: bytes) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_the_proxy_is_one_file_that_needs_nothing_but_python(tmp_path: Path) -> None:
    pyz = package.build()
    assert pyz == package.build() and pyz.startswith(b"#!/usr/bin/env python3\n")
    with zipfile.ZipFile(io.BytesIO(pyz)) as archive:
        names = sorted(archive.namelist())
        sources = {name: archive.read(name) for name in names}
    assert names == sorted(["__main__.py", *(f"netcorenoc/{m}" for m in package.MODULES)])
    ours = {"netcorenoc", *(f"netcorenoc.{m[:-3].replace('/', '.')}" for m in package.MODULES)}
    ours = {n.removesuffix(".__init__") for n in ours}
    for name, source in sources.items():
        foreign = {
            module
            for module in _imports(source)
            if module.split(".")[0] not in sys.stdlib_module_names and module not in ours
        }
        assert not foreign, f"{name} imports {foreign}: the proxy must run on Python alone"
        # A customer's host has Python 3.10 or newer, not the appliance's 3.14: a formatter
        # targeting 3.14 once rewrote `except (A, B):` into PEP 758's bare form here (ADR #541).
        ast.parse(source, filename=name, feature_version=(3, 10))
    path = tmp_path / "netcorenoc-proxy.pyz"
    path.write_bytes(pyz)
    clean = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    run = subprocess.run(  # nosec B603 - our own interpreter, our own file
        [sys.executable, "-I", str(path), "version"],
        capture_output=True,
        text=True,
        timeout=60,
        env=clean,
        check=False,
    )
    assert run.returncode == 0 and run.stdout.startswith("netcorenoc-proxy "), run.stderr


def test_the_configuration_refuses_each_mistake_by_name(tmp_path: Path) -> None:
    token = tmp_path / "proxy.token"
    token.write_text(TOKEN + "\n")
    token.chmod(0o600)
    conf = tmp_path / "proxy.conf"
    conf.write_text(
        "[proxy]\nserver = https://noc.example.com/\n"
        f"token_file = {token}\nlisten = [::]:1162\nspool_dir = {tmp_path / 'spool'}\n"
    )
    loaded = config.load(conf, {})
    assert (loaded.server, loaded.credential(), loaded.host, loaded.port) == (
        "https://noc.example.com",
        TOKEN,
        "::",
        1162,
    )
    assert loaded.status_file == tmp_path / "status.json"
    for key, value, words in (
        ("server", "http://noc.example.com", "https://"),
        ("listen", "162", "address:port"),
        ("allowed_sources", "10.0.0.0/33", "allowed_sources"),
        ("spool_max_mb", "8", "spool_max_mb"),
        ("log_level", "loud", "log_level"),
        ("colour", "blue", "unknown setting"),
    ):
        with pytest.raises(config.ConfigError, match=words):
            config.load(conf, {key: value})
    token.chmod(0o644)
    with pytest.raises(credential.TokenError, match="chmod 600"):
        config.load(conf, {}).credential()


class _Door(BaseHTTPRequestHandler):
    """The appliance's ingest door, answering what a test says it should."""

    answer = 200
    bodies: ClassVar[list[dict[str, Any]]] = []

    def do_POST(self) -> None:
        length = int(self.headers["Content-Length"])
        _Door.bodies.append(json.loads(self.rfile.read(length)))
        reply = json.dumps({"accepted": 0} if self.answer == 200 else {"detail": "no"}).encode()
        self.send_response(self.answer)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *args: Any) -> None:
        pass


def test_the_test_names_the_failing_step_and_what_to_do(tmp_path: Path) -> None:
    server = HTTPServer(("127.0.0.1", 0), _Door)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"

    def load() -> config.ProxyConfig:
        return config.ProxyConfig(
            server=url,
            token=TOKEN,
            spool_dir=tmp_path / "spool",
            port=40999,
            status_file=tmp_path / "status.json",
        )

    try:
        _Door.answer = 401
        refused = list(diagnose.checks(load, probe_id="abc123"))
        token = next(c for c in refused if c.step == "token")
        assert token.state == "fail" and "new token" in token.fix
        assert all(c.step != "service" for c in refused[: refused.index(token)])
        _Door.answer, _Door.bodies = 200, []
        accepted = list(diagnose.checks(load, probe_id="abc123"))
        states = {c.step: c.state for c in accepted}
        assert states["TCP"] == states["token"] == "ok"
        assert states["DNS"] == "skip", "an address is not looked up (ADR #527)"
        assert states["service"] == "fail", "no status file: the proxy is not running"
        probe = _Door.bodies[-1]
        assert probe["probe"] == "abc123" and probe["records"] == [] and probe["last"] == 0
        text = diagnose.render(accepted)
        assert "[ OK ] token" in text and "→ start it" in text
        assert diagnose.verdict(accepted).startswith("RESULT: blocked at service")
    finally:
        server.shutdown()
        server.server_close()
    unreachable = list(
        diagnose.checks(
            lambda: config.ProxyConfig(server="http://127.0.0.1:9", token=TOKEN), probe_id="x"
        )
    )
    tcp = next(c for c in unreachable if c.step == "TCP")
    # Port 9 on loopback refuses: the host answered and nothing listens — a wrong port or a server
    # that is down, said before a firewall (which a refusal can also be).
    assert tcp.state == "fail" and "nothing listens on TCP 9" in tcp.fix
    assert "check the port in `server`" in tcp.fix and "firewall" in tcp.fix


def test_a_dropped_connection_reads_as_a_firewall() -> None:
    assert diagnose._tcp_kind(TimeoutError()) == "timeout"
    assert diagnose._tcp_kind(ConnectionRefusedError()) == "refused"
    assert diagnose._tcp_kind(OSError(113, "No route to host")) == "unreachable"
    assert "drops TCP 443" in diagnose._TCP_ADVICE["timeout"].format(port=443)


async def test_a_probe_and_a_heartbeat_reach_the_brokers_page(store: Store) -> None:
    engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    made = (
        await admin.post(
            "/api/brokers", json={"name": "Remote", "organization_id": 1, "intake": "proxy"}
        )
    ).json()

    async def spool(batch: list[bytes]) -> bool:
        return True

    engine.proxy_spool = spool
    door = authutil.new_client(app)
    auth = {"Authorization": f"Bearer {made['token']}"}
    base = {"stream": "stream-0001", "version": "1.0", "host": "proxy-01"}
    probe = {**base, "first": 1, "last": 0, "records": [], "probe": "abc123", "backlog": 7}
    answered = await door.post("/api/brokers/ingest", json=probe, headers=auth)
    assert answered.status_code == 200 and answered.json()["probe"] == "abc123"
    page = (await admin.get(f"/api/brokers/{made['id']}")).json()
    assert (page["proxy_probe"], page["proxy_host"], page["proxy_backlog"]) == (
        "abc123",
        "proxy-01",
        7,
    )
    assert page["proxy_seq"] == 0 and page["status"] == "receiving", "a probe is seen, not counted"
    beat = {**base, "first": 1, "last": 0, "records": [], "backlog": 0, "dropped": 3}
    assert (await door.post("/api/brokers/ingest", json=beat, headers=auth)).status_code == 200
    page = (await admin.get(f"/api/brokers/{made['id']}")).json()
    assert (page["proxy_backlog"], page["proxy_dropped"]) == (0, 3)
    with_records = {**probe, "first": 1, "last": 1, "records": ["UgA="]}
    refused = await door.post("/api/brokers/ingest", json=with_records, headers=auth)
    assert refused.status_code == 422, "a probe carries no records"
    viewer = await authutil.client_as(app, "viewer")
    seen = (await viewer.get(f"/api/brokers/{made['id']}")).json()
    assert "proxy_host" not in seen, "where a proxy runs is an admin's to read"


async def test_the_appliance_serves_the_proxy_its_installers_and_their_sums(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    anyone = authutil.new_client(app)
    sums: dict[str, str] = {}
    listed = (await anyone.get("/proxy/SHA256SUMS")).text
    for line in listed.splitlines():
        digest, name = line.split("  ")
        sums[name] = digest
    own = {"SHA256SUMS", "ca.pem"}  # the sums themselves, and what is this appliance's alone
    assert set(sums) == set(proxy_download.DOWNLOADS) - own
    for name in proxy_download.DOWNLOADS:
        resp = await anyone.get(f"/proxy/{name}")
        assert resp.status_code == 200, name
        if name not in own:
            assert hashlib.sha256(resp.content).hexdigest() == sums[name], name
        again = await anyone.get(f"/proxy/{name}", headers={"If-None-Match": resp.headers["etag"]})
        assert again.status_code == 304
    pyz = await anyone.get("/proxy/netcorenoc-proxy.pyz")
    assert "attachment" in pyz.headers["content-disposition"]
    assert (await anyone.get("/proxy/../api/me")).status_code in (401, 404)
    assert (await anyone.get("/proxy/secrets.txt")).status_code == 404
