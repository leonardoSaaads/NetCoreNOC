"""Any file in a case (ADRs #602-#604), from each of the three ways in: a person, a routine, a
plugin.

The device is real SSH and SFTP on this machine (`equipment.py`), as in
`test_noc_case_evidence.py`; what is asserted is what the case holds, and who may know of it.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

import equipment
import radiusfile
from equipment import run
from netcorenoc.crosscutting.sealing import hiding
from netcorenoc.engine.noc import casefiles, routine_examples
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.yamldoc import DocumentError
from plugenv import Estate
from plugenv import chat as chat
from plugenv import estate as estate

import authutil

LOG = "\n".join(f"Dec 28 01:00:{n % 60:02} core1 event {n}" for n in range(1, 900)) + (
    "\nDec 28 01:20:00 core1 %LINK-3-UPDOWN: Interface Gi0/1, changed state to down\n"
)
CONFIG = "hostname core1\nsnmp-server community N0tForYou RO\ninterface Gi0/1\n description A\n"
CAPTURE = b"\n\r\r\n\x1c\x00\x00\x00\x4d\x3c\x2b\x1a\x01\x00\x00\x00" + bytes(range(256))
KEEPS = routine_examples.EXAMPLES["log_and_config"]
#: A customer's own reader of captures: it is given a file, and it answers with one.
READER = """plugin: 1
id: capture-reader
name: Capture reader
version: "1.0"
about: Reads our captures, and brings a node's configuration.
for: [access]
fields:
  url: {label: Address, type: url}
actions:
  read:
    label: Read a capture
    inputs: {capture: {about: A capture, type: file, ends: [pcap, pcapng]}, note: What to look for}
    offer: true
    request: {url: "{url}/read", form: {note: "{note}"}, files: {capture: capture}}
  told:
    label: Tell of a log
    inputs: {log: {about: The log, type: file}}
    offer: true
    request: {url: "{url}/told", json: {name: "{log}", text: "{log|contents}", raw: "{log|base64}"}}
  config:
    label: Bring a configuration
    inputs: {node: The node}
    offer: true
    request: {method: GET, url: "{url}/config/{node|path}"}
    brings: "{node}.conf"
"""


@pytest.fixture
async def device(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """A router whose log and configuration a test changes."""
    says: dict[str, Any] = {"show logging": LOG, "show running-config": CONFIG}
    async with equipment.serving(tmp_path, lambda command: says[command]) as says["port"]:
        yield says


async def _attach(
    who: httpx.AsyncClient, sid: int, name: str, data: str | bytes, **more: Any
) -> httpx.Response:
    raw = data.encode() if isinstance(data, str) else data
    return await who.post(f"/api/noc/cases/{sid}/files", params={"name": name, **more}, content=raw)


async def _files(who: httpx.AsyncClient, sid: int) -> list[dict[str, Any]]:
    got = await who.get(f"/api/noc/cases/{sid}/files")
    assert got.status_code == 200, got.text
    return list(got.json()["files"])


async def _agent(estate: Estate) -> httpx.AsyncClient:
    body = {"name": "Iris", "role": "engineer", "adapter": "external", "tier": 1}
    hired = await estate.admin.post("/api/noc/agents", json=body)
    client = authutil.new_client(estate.app)
    client.headers["Authorization"] = f"Bearer {hired.json()['token']}"
    estate.people["Iris"] = client
    return client


# -- a person --------------------------------------------------------------------------------------


async def test_a_person_attaches_a_log_reads_it_in_parts_and_takes_it_out(estate: Estate) -> None:
    sid = await estate.case()
    base = f"/api/noc/cases/{sid}/files"
    made = await _attach(estate.admin, sid, "core1.log", LOG)
    assert made.status_code == 200, made.text
    file = made.json()
    assert (file["kind"], file["about"]["label"], file["about"]["lines"]) == ("text", "Log", 900)
    (post,) = [p for p in await estate.feed(sid) if p.get("files")]
    assert post["body"] == "adm attached core1.log." and post["files"][0]["id"] == file["id"]

    text = f"{base}/{file['id']}/text"
    first = (await estate.admin.get(text)).json()
    assert len(first["lines"]) == 400 and first["next"] == 401 and first["total"] == 900
    found = (await estate.admin.get(text, params={"find": "gi0/1"})).json()
    assert found["at"] == [900] and found["found"] == 1
    whole = (await estate.admin.get(text, params={"lines": 5000})).json()
    assert len(whole["lines"]) == 900 and whole["next"] is None, "at most 1000 at a time"

    gone = await estate.admin.post(f"{base}/{file['id']}/remove")
    assert gone.status_code == 200, gone.text
    assert (await estate.admin.get(f"{base}/{file['id']}")).status_code == 410
    (left,) = await _files(estate.admin, sid)
    assert left["removed_at"] and left["removed_by"] == "adm" and left["name"] == "core1.log"
    assert "took out core1.log" in (await estate.feed(sid))[-1]["body"]
    async with estate.store.reading():
        cur = await estate.store.conn.execute("SELECT content FROM noc_case_file")
        assert [r["content"] for r in await cur.fetchall()] == [None], "its bytes are erased"
        told = [r["action"] for r in await estate.store.audit_all()]
    assert {"noc.case.file.add", "noc.case.file.remove"} <= set(told)
    assert (await estate.admin.post(f"{base}/{file['id']}/remove")).status_code == 410


async def test_a_file_goes_under_the_post_it_came_with(estate: Estate) -> None:
    sid = await estate.case()
    body = {"body": "The capture at the core.", "visibility": "internal"}
    said = (await estate.admin.post(f"/api/noc/cases/{sid}/feed", json=body)).json()
    made = await _attach(estate.admin, sid, "core.pcapng", CAPTURE, post=said["id"])
    assert made.status_code == 200, made.text
    assert made.json()["about"]["label"] == "Packet capture" and made.json()["about"]["sealed"]
    (post,) = [p for p in await estate.feed(sid) if p.get("files")]
    assert post["body"] == "The capture at the core." and post["files"][0]["name"] == "core.pcapng"
    whole = await estate.admin.get(f"/api/noc/cases/{sid}/files/{made.json()['id']}")
    assert whole.content == CAPTURE and "attachment" in whole.headers["content-disposition"]
    text = f"/api/noc/cases/{sid}/files/{made.json()['id']}/text"
    assert (await estate.admin.get(text)).status_code == 409, "it is not text"

    ed = await estate.person("ed", "editor")
    assert (await _attach(ed, sid, "a.log", "x\n", post=said["id"])).status_code == 400
    assert (
        await ed.post(f"/api/noc/cases/{sid}/files/{made.json()['id']}/remove")
    ).status_code == 403


async def test_what_is_hidden_is_never_kept(estate: Estate) -> None:
    sid = await estate.case()
    file = (await _attach(estate.admin, sid, "core1.conf", CONFIG)).json()
    assert file["about"]["hidden"] == 1
    whole = (await estate.admin.get(f"/api/noc/cases/{sid}/files/{file['id']}")).text
    assert "N0tForYou" not in whole and f"community {hiding.HIDDEN} RO" in whole
    async with estate.store.reading():
        cur = await estate.store.conn.execute(
            "SELECT count(*) AS n FROM noc_case_file WHERE position(?::bytea IN content) > 0",
            (b"N0tForYou",),
        )
        assert (await cur.fetchone())["n"] == 0  # type: ignore[index]


async def test_what_a_case_does_not_take(estate: Estate, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = await estate.case()
    for name, data in (("fix.exe", b"MZ\x90"), ("empty.log", b""), ("a.png", b"not one")):
        refused = await _attach(estate.admin, sid, name, data)
        assert refused.status_code == 400, name
    big = await _attach(estate.admin, sid, "big.log", b"x" * (casefiles.MAX_BYTES + 1))
    assert big.status_code == 413 and "12 MB" in big.text
    viewer = await estate.person("rui", "viewer")
    assert (await _attach(viewer, sid, "a.log", "x\n")).status_code == 403
    monkeypatch.setattr("netcorenoc.engine.noc.evidence.MAX_IN_CASE", 1)
    one = await _attach(estate.admin, sid, "a.log", "x\n")
    assert one.status_code == 200
    full = await _attach(estate.admin, sid, "b.log", "x\n")
    assert full.status_code == 409 and "take one out first" in full.text
    await estate.admin.post(f"/api/noc/cases/{sid}/files/{one.json()['id']}/remove")
    assert (await _attach(estate.admin, sid, "b.log", "x\n")).status_code == 200, "there is room"
    await estate.resolve(sid)
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE noc_case SET status = 'closed' WHERE situation_id = ?", (sid,)
        )
        await estate.store.commit()
    assert (await _attach(estate.admin, sid, "c.log", "x\n")).status_code == 409


# -- a routine -------------------------------------------------------------------------------------


async def test_a_routine_keeps_the_log_and_the_configuration(
    estate: Estate, device: dict[str, Any]
) -> None:
    await equipment.credential(estate, device["port"], "view_only")
    rid, sid = await equipment.stored(estate, KEEPS), await estate.case(port="Gi0/1")
    ran = await run(estate, rid, sid)
    assert ran["result"] == "kept", ran
    assert "900 lines of log, 1 of them" in ran["summary"], ran["summary"]
    config, log = await _files(estate.admin, sid)
    assert (log["name"], config["name"]) == ("127.0.0.1.log", "127.0.0.1.conf")
    assert log["host"] == "127.0.0.1" and log["about"]["marks"] == [
        ["Gi0/1", 1],
        ["error", 0],
        ["changed state", 1],
    ]
    said = "\n".join(p["body"] for p in await estate.feed(sid))
    assert "1 with “Gi0/1”" in said and "N0tForYou" not in said
    assert "changed state to down" not in said, "its lines stay in it, and go with it"

    changes = f"/api/noc/cases/{sid}/files/{config['id']}/changes"
    assert (await estate.admin.get(changes)).json()["before"] is None, "it is the first"
    device["show running-config"] = CONFIG.replace("description A", "description B")
    later = await estate.case(port="Gi0/1", title="again")
    await run(estate, rid, later)
    newest = (await _files(estate.admin, later))[0]
    told = (await estate.admin.get(f"/api/noc/cases/{later}/files/{newest['id']}/changes")).json()
    assert (told["new"], told["gone"]) == (1, 1) and told["before"]["case"] == sid
    assert [r["line"] for r in told["rows"] if r["kind"] in {"new", "gone"}] == [
        " description A",
        " description B",
    ]


async def test_another_customers_device_with_the_same_address_is_another(
    estate: Estate, device: dict[str, Any]
) -> None:
    """Two customers may both have a 127.0.0.1, or a 10.0.0.1: one's configuration is never what
    the other's is compared with."""
    await equipment.credential(estate, device["port"], "view_only")
    rid = await equipment.stored(estate, KEEPS)
    acme, vivo = await estate.case("Acme"), await estate.case("Vivo")
    await run(estate, rid, acme)
    await run(estate, rid, vivo)
    config = (await _files(estate.admin, vivo))[0]
    path = f"/api/noc/cases/{vivo}/files/{config['id']}/changes"
    assert (await estate.admin.get(path)).json()["before"] is None

    vera = await estate.person("vera", "editor", "Vivo")
    theirs = (await _files(estate.admin, acme))[0]["id"]
    for tail in ("files", f"files/{theirs}", f"files/{theirs}/text", f"files/{theirs}/changes"):
        assert (await vera.get(f"/api/noc/cases/{acme}/{tail}")).status_code == 404
        if tail != "files":
            assert (await vera.get(f"/api/noc/cases/{vivo}/{tail}")).status_code == 404
    assert (await _attach(vera, acme, "a.log", "x\n")).status_code == 404
    remove = f"/api/noc/cases/{acme}/files/{theirs}/remove"
    assert (await vera.post(remove)).status_code == 404


async def test_in_a_case_of_two_customers_each_sees_their_own_equipments_files(
    estate: Estate, device: dict[str, Any]
) -> None:
    await equipment.credential(estate, device["port"], "view_only")
    rid = await equipment.stored(estate, KEEPS)
    sid = await estate.case("Acme", device="127.0.0.1", owner="Vivo", port="Gi0/1")
    await run(estate, rid, sid)
    await estate.shares(sid, "Acme")
    assert len(await _files(estate.admin, sid)) == 2
    ana = await estate.person("ana", "editor", "Acme")
    assert (await ana.get(f"/api/noc/cases/{sid}")).status_code == 200, "the case is hers to work"
    assert await _files(ana, sid) == []
    assert not any(
        p.get("files") for p in (await ana.get(f"/api/noc/cases/{sid}/feed")).json()["posts"]
    )
    file_id = (await _files(estate.admin, sid))[0]["id"]
    assert (await ana.get(f"/api/noc/cases/{sid}/files/{file_id}")).status_code == 404


async def test_a_concentrators_file_is_read_as_sessions_by_who_sees_the_case(
    estate: Estate,
) -> None:
    """ADR #621: the same file, its text and its picture; no subscriber in either the picture or
    the answer, and the shared secret's fields hidden before anything was kept."""
    sid = await estate.case("Acme")
    made = await _attach(estate.admin, sid, "detail-20260101", radiusfile.detail())
    assert made.status_code == 200, made.text
    file = made.json()
    assert (file["kind"], file["about"]["label"]) == ("text", "RADIUS")
    path = f"/api/noc/cases/{sid}/files/{file['id']}/sessions"
    ana = await estate.person("ana", "editor", "Acme")
    seen = await ana.get(path)
    assert seen.status_code == 200, seen.text
    first = seen.json()["places"][0]
    assert (first["place"], first["lost_at"]) == ("pon2", radiusfile.CUT)
    assert "user1" not in seen.text
    vera = await estate.person("vera", "editor", "Vivo")
    assert (await vera.get(path)).status_code == 404
    log = (await _attach(estate.admin, sid, "core1.log", LOG)).json()
    said = await estate.admin.get(f"/api/noc/cases/{sid}/files/{log['id']}/sessions")
    assert said.status_code == 404 and "nothing of sessions" in said.json()["detail"]


# -- an agent --------------------------------------------------------------------------------------


async def test_an_agent_searches_a_log_and_is_given_no_bytes(estate: Estate) -> None:
    """What is not text could not be cleaned of its secrets, so no model reads it."""
    sid, iris = await estate.case(), await _agent(estate)
    log = (await _attach(estate.admin, sid, "core1.log", LOG)).json()["id"]
    capture = (await _attach(estate.admin, sid, "core1.pcapng", CAPTURE)).json()["id"]
    base = f"/api/noc/cases/{sid}/files"
    listed = {f["name"]: f["about"].get("sealed", False) for f in await _files(iris, sid)}
    assert listed == {"core1.log": False, "core1.pcapng": True}
    found = await iris.get(f"{base}/{log}/text", params={"find": "changed state"})
    assert found.json()["found"] == 1
    assert (await iris.get(f"{base}/{capture}")).status_code == 403
    assert (await _attach(iris, sid, "a.log", "x\n")).status_code == 403
    assert (await iris.post(f"{base}/{log}/remove")).status_code == 403


# -- a plugin --------------------------------------------------------------------------------------


async def _reader(estate: Estate) -> dict[str, Any]:
    draft = await estate.draft(READER, place="access", settings={"url": "https://read.example"})
    return await estate.trust(draft, released=["read", "told", "config"])


async def _use(estate: Estate, sid: int, plugin: dict[str, Any], action: str, **inputs: Any) -> Any:
    ask = {"use": plugin["handle"], "action": action, "inputs": inputs}
    return (await estate.admin.post(f"/api/noc/cases/{sid}/plugins", json=ask)).json()


async def test_a_customers_plugin_is_given_a_file_of_its_case_and_no_other(estate: Estate) -> None:
    plugin = await _reader(estate)
    sid, other = await estate.case(), await estate.case("Vivo")
    capture = (await _attach(estate.admin, sid, "core1.pcapng", CAPTURE)).json()["id"]
    log = (await _attach(estate.admin, sid, "core1.log", "link down\n")).json()["id"]
    theirs = (await _attach(estate.admin, other, "vivo.log", "secret of theirs\n")).json()["id"]

    assert (await _use(estate, sid, plugin, "read", capture=capture, note="BGP"))["ok"]
    (sent,) = estate.chat.told("/read")
    assert sent["note"] == "BGP" and sent["capture"] == CAPTURE
    assert (await _use(estate, sid, plugin, "told", log=f"#{log}"))["ok"]
    (sent,) = estate.chat.told("/told")
    assert sent == {"name": "core1.log", "text": "link down\n", "raw": "bGluayBkb3duCg=="}

    estate.chat.calls.clear()
    no = await _use(estate, sid, plugin, "read", capture=log, note="BGP")
    assert not no["ok"] and "it reads pcap, pcapng, and this is core1.log" in str(no)
    for wrong in (theirs, 999_999, "../1", "core1.log"):
        no = await _use(estate, sid, plugin, "told", log=wrong)
        assert not no["ok"] and "this case has no file" in str(no), no
    assert estate.chat.calls == [], "nothing was sent"


async def test_an_answer_a_plugin_brings_is_a_file(estate: Estate) -> None:
    plugin, sid = await _reader(estate), await estate.case()
    estate.chat.next(200, {"user": "noc", "password": "Hunter2Hunter2", "rx": -12})
    used = await _use(estate, sid, plugin, "config", node="core1")
    assert used["ok"], used
    (file,) = await _files(estate.admin, sid)
    assert file["name"] == "core1.conf" and file["about"]["hidden"] == 1
    assert "Hunter2" not in str(used)


async def test_a_file_is_what_a_routine_hands_to_a_plugin(
    estate: Estate, device: dict[str, Any]
) -> None:
    """Collected from the device by one step, read by the customer's own program in the next."""
    await equipment.credential(estate, device["port"], "view_only")
    plugin, sid = await _reader(estate), await estate.case()
    give = {"use": plugin["handle"], "action": "told", "inputs": {"log": "{config.file}"}}
    doc = {**KEEPS, "steps": {**KEEPS["steps"], "tell": {"do": {"plugin": give}, "next": []}}}
    doc["steps"]["tell"]["next"] = [{"go": "kept"}]
    rid = await equipment.stored(estate, doc, config={"next": [{"go": "tell"}]})
    assert (await run(estate, rid, sid))["result"] == "kept"
    (sent,) = estate.chat.told("/told")
    assert sent["name"] == "127.0.0.1.conf" and "N0tForYou" not in sent["text"]


def test_the_document_says_which_input_is_a_file() -> None:
    read = parse(READER).actions["read"]
    assert read.inputs["capture"].file and not read.inputs["note"].file
    for wrong, why in (
        ('brings: "{node}.conf"', 'brings: "{nobody}.conf"'),
        ("type: file, ends: [pcap", "type: picture, ends: [pcap"),
        ("type: file, ends: [pcap", "ends: [pcap"),
        ("ends: [pcap,", 'ends: [".*",'),
        ("files: {capture: capture}", "files: {capture: note}"),
    ):
        with pytest.raises(DocumentError):
            parse(READER.replace(wrong, why))
