"""What a routine brings to a case (ADRs #594, #595, #596), against real SSH and SFTP.

The device here is what an engineer reaches through the VPN: it is told to measure, says *running*
for a while, then where it left the trace, and serves the file by SFTP beside others that are none
of a routine's business.
"""

from __future__ import annotations

import asyncio
import copy
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import asyncssh
import pytest
import test_noc_automation as automation

import plugenv
import sor
from netcorenoc.engine.noc import casefiles, routine_examples
from plugenv import Estate

estate, chat = plugenv.estate, plugenv.chat
PASSWORD = "s3cret-optical"
STEP = automation.STEP
#: What the trap calls the line port; its commands take the place alone (ADR #598).
LINE = "Ots0/0/0/0"
OPTICS = "RX Power = {rx} dBm\nOptical Signal to Noise Ratio = {osnr}\n"
DSP = "PREFEC  BER   : {ber}\nPOSTFEC BER   : 0.00E+00\nQ-Factor      : 9.80 dB\n"


class Device:
    """What it answers, and how many times it is asked before the scan is ready."""

    def __init__(self, root: Path) -> None:
        self.root, self.port = root, 0
        self.osnr, self.ber, self.rx, self.waits = "18.20 dB", "8.78E-04", "-12.40", 2
        self.asked: list[str] = []
        (root / "otdr").mkdir()
        (root / "otdr" / "line.sor").write_bytes(sor.sor())
        (root / "otdr" / "running.sor").write_text("hostname core\nusername admin secret 5 $1$x\n")

    def says(self, line: str) -> str:
        self.asked.append(line)
        if "otdr-info" in line:
            self.waits -= 1
            ready = "Data Ready\nSOR file: /otdr/line.sor\n"
            return "Scan Status: " + (ready if self.waits < 0 else "Running\n")
        if "optics" in line:
            return OPTICS.format(rx=self.rx, osnr=self.osnr)
        return DSP.format(ber=self.ber) if "DSP" in line else "started\n"


class _Server(asyncssh.SSHServer):
    def begin_auth(self, username: str) -> bool:
        return True

    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        return username == "noc" and password == PASSWORD


@pytest.fixture
async def device(tmp_path: Path) -> AsyncIterator[Device]:
    found = Device(tmp_path)

    async def answer(process: Any) -> None:
        process.stdout.write(found.says(process.command or ""))
        process.exit(0)

    server = await asyncssh.create_server(
        _Server,
        "127.0.0.1",
        0,
        server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
        process_factory=answer,
        sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=str(tmp_path).encode()),
    )
    found.port = int(server.sockets[0].getsockname()[1])
    try:
        yield found
    finally:
        server.close()
        await server.wait_closed()


async def _credential(estate: Estate, port: int, level: str = "diagnostic") -> None:
    made = await estate.admin.post(
        "/api/noc/secrets",
        json={
            "name": "line system",
            "kind": "ssh_password",
            "access_level": level,
            "host": "127.0.0.1",
            "port": port,
            "monitor": False,
            "fields": {"username": "noc", "password": PASSWORD},
        },
    )
    assert made.status_code == 200, made.text
    on = await estate.admin.post(
        f"/api/noc/secrets/{made.json()['id']}/agents", json={"enabled": True, "stepup": STEP}
    )
    assert on.status_code == 200, on.text


async def _stored(estate: Estate, example: str, **changed: Any) -> int:
    doc = copy.deepcopy(routine_examples.EXAMPLES[example])
    doc["inputs"]["host"]["default"] = "127.0.0.1"
    for step, change in changed.items():
        doc["steps"][step].update(change)
    made = await estate.admin.post("/api/noc/playbooks", json={"document": doc})
    assert made.status_code == 200, made.text
    return int(made.json()["id"])


@pytest.fixture
def measured(monkeypatch: pytest.MonkeyPatch) -> asyncio.Event:
    """A device's minutes are not this test's: the wait between two asks (10 s, the only one so
    long) lasts until the test says so, then none."""
    real, done = asyncio.sleep, asyncio.Event()

    async def wait(seconds: float) -> None:
        await (done.wait() if seconds >= 10 else real(seconds))

    monkeypatch.setattr(asyncio, "sleep", wait)
    return done


async def _until_done(estate: Estate, sid: int) -> dict[str, Any]:
    for _ in range(200):
        case = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
        if not case["running"]:
            return dict(case)
        await asyncio.sleep(0.02)
    raise AssertionError("the routine never ended")


async def test_a_routine_measures_waits_and_puts_the_trace_in_the_case(
    estate: Estate, device: Device, measured: asyncio.Event
) -> None:
    await _credential(estate, device.port)
    rid, sid = await _stored(estate, "otdr_trace"), await estate.case(port=LINE)
    before = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
    assert "run" in before["actions"] and before["running"] == []

    asked = await estate.admin.post(
        f"/api/noc/playbooks/{rid}/run", json={"situation_id": sid, "wait": False}
    )
    assert asked.status_code == 200 and asked.json()["running"] is True, asked.text
    now = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
    assert [r["name"] for r in now["running"]] == ["OTDR trace into the case"]
    again = await estate.admin.post(
        f"/api/noc/playbooks/{rid}/run", json={"situation_id": sid, "wait": False}
    )
    assert again.status_code == 409 and "already running" in again.text
    measured.set()

    after = await _until_done(estate, sid)
    assert after["newest_post"] > before["newest_post"], "an open page reads the feed again"
    assert device.asked[0] == "otdr-start controller ots 0/0/0/0 rx", "the alarm's own port"
    assert sum("otdr-info" in line for line in device.asked) == 3, "asked until it was ready"
    feed = await estate.feed(sid)
    waited = [p for p in feed if "“wait”" in p["body"]]
    assert len(waited) == 1 and "Data Ready" in waited[0]["body"], "only the last answer is said"
    assert feed[-1]["body"].startswith("Routine “OTDR trace into the case” found `cut`")
    assert "Send the field team to 47.2" in feed[-1]["body"]
    async with estate.store.reading():
        assert (await estate.store.noc_readings(sid))[0]["element"] is None, "nobody named it"

    (post,) = [p for p in feed if p.get("files")]
    (trace,) = post["files"]
    assert (trace["kind"], trace["name"]) == ("otdr", "line.sor")
    assert trace["about"]["end_km"] == pytest.approx(47.2, abs=0.01)
    assert {r["name"]: r["state"] for r in post["readings"]} == {
        "fibre_end": "low",
        "loss": "plain",
    }

    base = f"/api/noc/cases/{sid}"
    whole = await estate.admin.get(f"{base}/files/{trace['id']}")
    assert whole.content == sor.sor(), "the file as it came"
    assert whole.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in whole.headers["content-security-policy"]
    assert whole.headers["content-disposition"] == 'attachment; filename="line.sor"'
    drawn = (await estate.admin.get(f"{base}/files/{trace['id']}/trace")).json()
    assert drawn["events"][-1]["kind"] == "end" and len(drawn["points"]) > 500


async def test_a_channel_is_judged_by_its_limits_and_its_numbers_move(
    estate: Estate, device: Device
) -> None:
    await _credential(estate, device.port, "view_only")
    rid, sid = await _stored(estate, "optical_channel"), await estate.case(port="Optics0/0/0/1")
    run = f"/api/noc/playbooks/{rid}/run"

    first = (await estate.admin.post(run, json={"situation_id": sid})).json()
    assert first["result"] == "degraded", first
    states = {r["name"]: r["state"] for r in first["readings"]}
    assert states == {
        "rx_power": "ok",
        "osnr": "low",
        "pre_fec_ber": "ok",
        "post_fec_ber": "ok",
        "q": "plain",
    }
    looser = {"situation_id": sid, "inputs": {"min_osnr": 15}}
    assert (await estate.admin.post(run, json=looser)).json()["result"] == "healthy"
    device.osnr, device.ber, device.rx = "N/A", "N/A", "-40.00"
    lost = (await estate.admin.post(run, json={"situation_id": sid})).json()
    assert lost["result"] == "no_signal", "what was not read is not zero, nor the next number"

    shown = (await estate.admin.get(f"/api/noc/cases/{sid}/readings")).json()["readings"]
    osnr = next(r for r in shown if r["name"] == "osnr")
    assert (osnr["value"], osnr["state"], osnr["low"], osnr["unit"]) == (None, "unread", 24, "dB")
    assert [v for _at, v in osnr["history"]] == [18.2, 18.2, None]


async def test_only_a_trace_or_a_picture_leaves_the_device(estate: Estate, device: Device) -> None:
    await _credential(estate, device.port)
    fetch = {"do": {"fetch": {"host": "{host}", "path": "/otdr/running.sor"}}}
    rid, sid = await _stored(estate, "otdr_trace", trace=fetch), await estate.case(port=LINE)
    device.waits = 0
    ran = (
        await estate.admin.post(f"/api/noc/playbooks/{rid}/run", json={"situation_id": sid})
    ).json()
    assert ran["result"] == "no_file" and "not an OTDR trace" in ran["summary"]
    said = "\n".join(p["body"] for p in await estate.feed(sid))
    assert "secret 5" not in said and "secret 5" not in str(ran), "its bytes are dropped"
    assert not any(p.get("files") for p in await estate.feed(sid))


async def test_a_run_with_no_case_answers_with_the_trace_drawn(
    estate: Estate, device: Device
) -> None:
    await _credential(estate, device.port)
    device.waits = 0
    rid = await _stored(estate, "otdr_trace")
    ran = (
        await estate.admin.post(
            f"/api/noc/playbooks/{rid}/run", json={"wait": False, "inputs": {"port": "0/0/0/0"}}
        )
    ).json()
    assert ran["result"] == "cut", "with no case there is nowhere else to answer: it waits"
    assert ran["files"][0]["name"] == "line.sor" and ran["files"][0]["points"]


async def test_another_customer_and_a_customers_reader_see_no_file(
    estate: Estate, device: Device
) -> None:
    """The file is under an internal post of Acme's case: Vivo's people have no such case, and
    Acme's own reader has the case and not the post. Neither learns that a file exists."""
    await _credential(estate, device.port)
    device.waits = 0
    rid, sid = await _stored(estate, "otdr_trace"), await estate.case("Acme", port=LINE)
    other = await estate.case("Vivo")
    await estate.admin.post(f"/api/noc/playbooks/{rid}/run", json={"situation_id": sid})
    (post,) = [p for p in await estate.feed(sid) if p.get("files")]
    file_id = post["files"][0]["id"]
    vivo = await estate.person("vera", "editor", "Vivo")
    reader = await estate.person("rui", "viewer", "Acme")
    for tail in (f"files/{file_id}", f"files/{file_id}/trace", "readings"):
        assert (await vivo.get(f"/api/noc/cases/{sid}/{tail}")).status_code == 404
    for tail in (f"files/{file_id}", f"files/{file_id}/trace"):
        assert (await reader.get(f"/api/noc/cases/{sid}/{tail}")).status_code == 404
        # Nor by naming the file under a case one does read.
        assert (await vivo.get(f"/api/noc/cases/{other}/{tail}")).status_code == 404
    assert (await reader.get(f"/api/noc/cases/{sid}/readings")).json() == {"readings": []}
    seen = (await reader.get(f"/api/noc/cases/{sid}")).json()
    assert seen["running"] == [] and seen["newest_post"] == 0 and "run" not in seen["actions"]
    acme = await estate.person("ana", "editor", "Acme")
    assert (await acme.get(f"/api/noc/cases/{sid}/files/{file_id}")).status_code == 200


async def test_a_case_keeps_so_many_files_and_says_so(
    estate: Estate, device: Device, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _credential(estate, device.port)
    device.waits = 0
    monkeypatch.setattr("netcorenoc.engine.noc.evidence.MAX_IN_CASE", 1)
    rid, sid = await _stored(estate, "otdr_trace"), await estate.case(port=LINE)
    for _ in range(2):
        device.waits = 0
        await estate.admin.post(f"/api/noc/playbooks/{rid}/run", json={"situation_id": sid})
    feed = await estate.feed(sid)
    assert sum(len(p.get("files", [])) for p in feed) == 1
    assert any("not kept" in p["body"] for p in feed)
    assert casefiles.MAX_IN_CASE == 60
