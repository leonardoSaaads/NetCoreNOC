"""What a file of a case is, what is hidden in it, and how it is read (ADRs #602, #603).

No format has a module of its own, so these are tables: lines as each vendor writes its secrets,
lines that look like one and are not, and one file of each kind a NOC asked for.
"""

from __future__ import annotations

import json
import time

import pytest

from netcorenoc.crosscutting.sealing import hiding
from netcorenoc.engine.noc import casefiles, filelines, filetypes
from netcorenoc.engine.noc.casefiles import FileError, Keep

SECRET = "Hunter2Hunter2"
HASH = "$1$abc$Kq3vJm0p9bTfQx1sWc7eZ/"

#: How each writes a secret; `@` is where it stands.
WRITTEN = [
    # Cisco, Arista
    "enable secret 9 @",
    "username noc privilege 15 password 7 @",
    "snmp-server community @ RO 10",
    "snmp-server host 10.0.0.9 version 2c @ udp-port 162",
    "snmp-server user noc ops v3 auth sha @ priv aes 128 @",
    "tacacs-server host 10.1.1.1 key 7 @",
    " key 7 @",
    "  key-string 7 @",
    " neighbor 10.0.0.1 password encrypted @",
    " ip ospf message-digest-key 1 md5 7 @",
    "crypto isakmp key @ address 0.0.0.0",
    " standby 1 authentication text @",
    # Juniper
    'set protocols bgp group ibgp authentication-key "@"; ## SECRET-DATA',
    "set snmp community @ authorization read-only",
    "    community @ {",
    # Nokia, Huawei
    '            community "@" rwa version v2c',
    "        password @ hash2",
    " snmp-agent community read cipher @",
    " local-user noc password irreversible-cipher @",
    # MikroTik
    "/ppp secret add name=joe password=@ service=pppoe",
    '/interface wireless security-profiles set wpa2-pre-shared-key="@"',
    # Files that are not a command line's
    '{"user": "noc", "password": "@", "rx": -12.5}',
    '{"apiKey":"@","sessionToken":"@"}',
    "<snmp-password>@</snmp-password>",
    "ansible_ssh_pass: @",
    "https://noc:@@example.com/backup",
    "Authorization: Bearer @",
    "SNMP community name: @",
]


@pytest.mark.parametrize("line", WRITTEN)
@pytest.mark.parametrize("secret", [SECRET, HASH])
def test_a_secret_goes_however_the_vendor_writes_it(line: str, secret: str) -> None:
    if "://" in line and "/" in secret:
        pytest.skip("no address holds a / there")
    text = line.replace("@@", "\0@").replace("@", secret).replace("\0", secret)
    if "://" in line:
        text = f"https://noc:{secret}@example.com/backup"
    clean, count = hiding.hide(text)
    assert secret not in clean and hiding.HIDDEN in clean, clean
    assert count >= 1
    assert hiding.hide(clean) == (clean, 0), "what is hidden is hidden once"


@pytest.mark.parametrize(
    "line",
    [
        "Dec 28 01:00:00 core sshd[1]: Failed password for root from 10.0.0.1 port 22",
        "Dec 28 01:00:00 core sshd[1]: Accepted publickey for noc from 10.0.0.1",
        "      Community: 65000:120 65000:300",
        "    community PEERS members [ 65000:1 65000:2 ];",
        "service password-encryption",
        "%LINK-3-UPDOWN: Interface Optics0/0/0/1, changed state to down",
        "TLS cipher TLS_AES_256_GCM_SHA384 used",
        "key chain BGP",
        " key 1",
        '{"token": null, "password": "", "rx": -12.5}',
        "The secret is out: password reset by the customer",
        '(7) pap: ERROR: Cleartext password does not match "known good" password',
        "interface Tunnel0\n tunnel protection ipsec profile VPN",
    ],
)
def test_what_only_names_a_secret_stays(line: str) -> None:
    assert hiding.hide(line) == (line, 0)


def test_a_private_key_goes_whole_and_what_follows_stays() -> None:
    name = "OPENSSH PRIVATE KEY-----"
    key = f"-----BEGIN {name}\nb3BlbnNzaC1r\nZXktdjEAAAAA\n-----END {name}"
    clean, count = hiding.hide(f"crypto pki\n{key}\ninterface Gi0/1")
    assert clean == f"crypto pki\n{hiding.HIDDEN}\ninterface Gi0/1" and count == 1
    one = json.dumps({"key": key, "name": "core"})
    clean, count = hiding.hide(one)
    assert "b3Blbn" not in clean and '"name": "core"' in clean


def test_a_long_line_read_in_pieces_loses_no_secret() -> None:
    rows = "".join(f"<row><password>s3cret-{n}</password><id>{n}</id></row>" for n in range(4000))
    clean, count = hiding.hide(f"<rows>{rows}</rows>")
    assert "s3cret" not in clean and count == 4000
    assert clean.count("<id>") == 4000 and clean.endswith("</row></rows>")
    keys = "a-----BEGIN PRIVATE KEY-----x-----END PRIVATE KEY-----b" * 3
    assert hiding.hide(keys) == (f"a{hiding.HIDDEN}b" * 3, 3)


def test_a_customer_hides_what_nobody_here_thought_of() -> None:
    clean, count = hiding.hide("license udi pid ASR sn FOX123\nhostname core", ["license udi pid"])
    assert clean == f"license udi pid {hiding.HIDDEN}\nhostname core" and count == 1


@pytest.mark.parametrize(
    "text",
    [
        "Dec 28 core %BGP-5-ADJCHANGE: neighbor 10.0.0.1 key auth Down\n" * 16000,
        '{"password": "x ", "a": 1},' * 38000,
        'password "' * 100_000,
        "%^%#" * 250_000,
        "radius key " * 90_000,
        "://a:" * 200_000,
        "password" + " " * 1_000_000,
        # One word, no space: each beginning may read on to the end of the line.
        "snmp" * 30_000,
        "tacacs" * 30_000,
        "-----BEGIN PRIVATE KEY-----END " * 30_000,
    ],
)
def test_a_megabyte_is_cleaned_without_holding_the_appliance(text: str) -> None:
    """Whatever a device answers with: no pattern here goes back over what it has read."""
    started = time.monotonic()
    hiding.hide(text)
    assert time.monotonic() - started < 8


CAPTURE = b"\n\r\r\n\x1c\x00\x00\x00\x4d\x3c\x2b\x1a\x01\x00\x00\x00" + bytes(40)
MRT = bytes.fromhex("67702e800010000400000030") + bytes(48)


@pytest.mark.parametrize(
    ("name", "data", "kind", "label"),
    [
        ("core1.log", b"Dec 28 core1 link down\n", "text", "Log"),
        ("messages", b"Dec 28 core1 link down\n", "text", "File"),
        ("span.pcapng", CAPTURE, "data", "Packet capture"),
        ("renamed.bin", CAPTURE, "data", "Packet capture"),
        ("updates.mrt", MRT, "data", "Routing data (MRT)"),
        ("core1.conf", b"hostname core1\n", "text", "Configuration"),
        ("core1.backup", b"\x88\xac\xa1\xb1" + bytes(60), "data", "Backup"),
        ("export.backup", b"# 2026-12-28 by RouterOS\n/interface print\n", "text", "Backup"),
        ("alarms.json", b'{"alarms": []}', "json", "JSON"),
        ("ports.csv", b"port,rx\n1,-12\n", "text", "Table"),
        ("logs.tar.gz", b"\x1f\x8b\x08\x00" + bytes(60), "data", "Archive"),
        ("rack.xyz", b"\x00\x01\x02\x03" * 9, "data", "File"),
        ("report.pdf", b"%PDF-1.7 text all along", "data", "PDF"),
        ("antigo.log", "Conexão perdida\n".encode("latin-1"), "text", "Log"),
        ("windows.log", "link down\n".encode("utf-16"), "text", "Log"),
    ],
)
def test_any_file_goes_in_a_case_and_is_what_its_bytes_say(
    name: str, data: bytes, kind: str, label: str
) -> None:
    kept = casefiles.of(name, data)
    assert (kept.kind, kept.about["label"], kept.name) == (kind, label, name)
    assert bool(kept.about.get("sealed")) is (kind == "data"), "what could not be cleaned says so"
    assert kept.data == data, "nothing hidden, nothing changed"
    assert set(dict(kept.values)) <= casefiles.FIELDS


def test_each_kind_has_an_icon_the_console_draws() -> None:
    import paths

    icons = (paths.REPO_ROOT / "src/netcorenoc/ui/app/widgets/icons.js").read_text()
    for icon in {kind.icon for kind in filetypes.TYPES} | {"image", "pulse"}:
        assert f"\n  {icon}: " in icons, icon


def test_the_first_part_of_a_long_answer_says_so_and_fits() -> None:
    """Hiding a short password makes the text longer: what is cut stays within the limit."""
    line = b"snmp-server community abcd RO\n"
    long = line * (casefiles.MAX_BYTES // len(line))
    with pytest.raises(FileError, match="larger than 12 MB"):
        casefiles.of("a.log", long)
    kept = casefiles.of("a.log", long, cut=True)
    assert len(kept.data) <= casefiles.MAX_BYTES and kept.data.endswith(b" RO\n")
    assert b"abcd" not in kept.data and kept.about["cut"] == "12 MB"
    assert "cut at 12 MB, the rest was not read" in kept.text
    assert kept.about["lines"] == kept.data.count(b"\n")


@pytest.mark.parametrize(
    ("name", "data", "why"),
    [
        ("fix.exe", b"MZ\x90\x00", "program"),
        ("notes.txt", b"MZ\x90\x00" + bytes(40), "program"),
        ("page.html", b"<html></html>", "program"),
        ("map.svg", b"<svg onload=alert(1)>", "program"),
        ("run.log", b"#!/bin/sh\nreboot\n", "program"),
        ("empty.log", b"", "empty"),
        ("line.sor", b"%Error: no such file\n", "not an OTDR trace"),
        ("rack.png", b"not found", "not a picture"),
        ("big.log", b"x" * (casefiles.MAX_BYTES + 1), "larger than 12 MB"),
    ],
)
def test_what_a_case_does_not_keep(name: str, data: bytes, why: str) -> None:
    with pytest.raises(FileError, match=why):
        casefiles.of(name, data)


def test_the_routine_says_what_to_look_for_and_the_case_shows_it_first() -> None:
    log = "\n".join(f"line {n}" for n in range(1, 40)) + "\nOptics0/0/0/1 changed state to down\n"
    keep = Keep(name="core1", mark=("Optics0/0/0/1", "error"))
    kept = casefiles.of("/var/log/messages.log", log.encode(), keep, "10.0.0.1")
    assert kept.name == "core1.log" and kept.host == "10.0.0.1", "it keeps the ending it came with"
    assert kept.text.splitlines() == [
        "core1.log: log, 40 lines, 1 with “Optics0/0/0/1”, 0 with “error”.",
        "  40: Optics0/0/0/1 changed state to down",
    ]
    assert dict(kept.values)["marked"] == "1"
    config = casefiles.of("a.conf", b"enable secret 9 abcdef12\nsnmp-server community x RO\n")
    assert b"abcdef12" not in config.data and "2 secrets hidden" in config.text
    assert dict(config.values)["hidden"] == "2" == str(config.about["hidden"])


@pytest.mark.parametrize(
    "path",
    [
        "/etc/shadow",
        "/etc/passwd",
        "/home/noc/.ssh/id_ed25519",
        "/etc/ssh/ssh_host_rsa_key",
        "/config/server.key",
        "/a/../etc/x.log",
        "/tmp/a.sh;id",
        "/proc/kcore",
        "/tmp/fix.exe",
    ],
)
def test_a_path_no_case_needs_is_not_asked_for(path: str) -> None:
    with pytest.raises(FileError, match="path:"):
        casefiles.clean_path(path)


def test_the_paths_equipment_uses_are() -> None:
    for path in ("flash:/startup-config", "/var/log/messages.1", "harddisk:/dumper/a b.pcapng"):
        assert casefiles.clean_path(path) == path


def test_a_long_text_is_read_a_part_at_a_time() -> None:
    lines = filelines.lines_of("text", b"".join(b"line %d\r\n" % n for n in range(1, 1201)))
    first = filelines.part(lines, most=400)
    assert (first["total"], first["at"][0], first["at"][-1], first["next"]) == (1200, 1, 400, 401)
    assert filelines.part(lines, first=1101, most=400)["next"] is None
    found = filelines.part(lines, find="LINE 11", most=5)
    assert found["at"] == [11, 110, 111, 112, 113] and found["next"] == 114
    assert found["found"] == 111
    one = filelines.lines_of("json", b'{"b":1,"a":{"c":[1,2]}}')
    assert one[0] == "{" and one[1] == '  "b": 1,', "JSON on one line is laid out"
    assert filelines.lines_of("json", b"{broken") == ["{broken"]


def test_what_changed_in_a_configuration() -> None:
    before = [f"interface {n}" for n in range(1, 60)]
    after = [*before[:29], "interface 30 new", *before[30:], "ntp server 10.0.0.9"]
    told = filelines.changes(before, after)
    assert (told["new"], told["gone"]) == (2, 1)
    rows = [(r["kind"], r["at"], r["line"]) for r in told["rows"]]
    assert ("gone", 30, "interface 30") in rows and ("new", 30, "interface 30 new") in rows
    assert ("new", 60, "ntp server 10.0.0.9") in rows and ("skip", 0, "") in rows
    assert filelines.changes(before, before)["rows"] == []
    old, new = [f"a{n}" for n in range(9000)], [f"b{n}" for n in range(9000)]
    far = filelines.changes(["same", *old], ["same", *new])
    assert far["more"] and len(far["rows"]) == 600 and far["new"] == 9000
