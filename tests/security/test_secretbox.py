"""`crosscutting/sealing/secretbox.py` and `engine/noc/lease.py` — the vault's seal and its leases.

The claims a breach tests (ADRs #455, #458): a credential opens only with the database row **and**
`secret.key` **and** `secrets.key`; it opens only for the metadata it was sealed with, so a row
whose host was rewritten does not open; a tampered seal is refused without echoing anything; and a
lease (ADR #567) is a short name that carries nothing, read the same however a model writes it.
"""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from netcorenoc.crosscutting.sealing import secretbox, vault
from netcorenoc.engine.noc import health, kinds, lease

#: The real installer, captured before the suite's autouse fixture replaces it for each test.
REAL_INSTALL = secretbox.install
PAYLOAD = {"username": "noc", "password": "root-pw-that-opens-the-backbone"}
BINDING = kinds.binding("ref1", "ssh_password", "10.0.0.1", 22, "SSH-2", "root")


def test_a_credential_round_trips_and_its_seal_holds_nothing_readable() -> None:
    token = secretbox.current().seal(BINDING, PAYLOAD)
    assert token.startswith(secretbox.PREFIX)
    assert "root-pw" not in token and "noc" not in token.removeprefix(secretbox.PREFIX)
    assert secretbox.current().open(BINDING, token) == PAYLOAD
    assert secretbox.current().seal(BINDING, PAYLOAD) != token, "fresh keys and nonces per seal"


@pytest.mark.parametrize(
    "rebound",
    [
        kinds.binding("ref1", "ssh_password", "203.0.113.66", 22, "SSH-2", "root"),  # host
        kinds.binding("ref1", "ssh_password", "10.0.0.1", 2222, "SSH-2", "root"),  # port
        kinds.binding("ref1", "ssh_password", "10.0.0.1", 22, "SSH-2", "view_only"),  # level
        kinds.binding("ref2", "ssh_password", "10.0.0.1", 22, "SSH-2", "root"),  # another row
        kinds.binding("ref1", "sftp", "10.0.0.1", 22, "SSH-2", "root"),  # kind
    ],
)
def test_a_credential_does_not_open_for_metadata_it_was_not_sealed_for(rebound: str) -> None:
    """A row whose host was rewritten to an attacker's machine does not hand the password over."""
    token = secretbox.current().seal(BINDING, PAYLOAD)
    with pytest.raises(vault.VaultError) as caught:
        secretbox.current().open(rebound, token)
    assert "root-pw" not in str(caught.value)


def test_each_key_alone_opens_nothing() -> None:
    """Two independent layers: the wrong secrets key, or the wrong secret key, is refused."""
    token = secretbox.current().seal(BINDING, PAYLOAD)
    other_box = secretbox.SecretBox.from_key(bytes(range(32)))
    with pytest.raises(vault.VaultError, match="another secrets key"):
        other_box.open(BINDING, token)
    original = vault.current()
    vault.configure(vault.Vault.from_key(bytes(range(32))))
    try:
        with pytest.raises(vault.VaultError, match="another secret key"):
            secretbox.current().open(BINDING, token)
    finally:
        vault.configure(original)


def test_a_tampered_or_truncated_seal_is_refused_without_echoing_it() -> None:
    box = secretbox.current()
    token = box.seal(BINDING, PAYLOAD)
    raw = bytearray(base64.urlsafe_b64decode(token[len(secretbox.PREFIX) :]))
    for index in (-1, len(raw) // 2, 20):
        flipped = bytearray(raw)
        flipped[index] ^= 1
        bad = secretbox.PREFIX + base64.urlsafe_b64encode(bytes(flipped)).decode("ascii")
        with pytest.raises(vault.VaultError) as caught:
            box.open(BINDING, bad)
        assert "root-pw" not in str(caught.value)
    for bad in (token[:30], "ncs1:!!!", "plaintext", "nc1:" + token[5:]):
        with pytest.raises(vault.VaultError):
            box.open(BINDING, bad)


def test_the_secrets_key_file_is_created_owner_only_and_a_shared_directory_is_said(
    tmp_path: Path,
) -> None:
    secret_key = tmp_path / "secret.key"
    original = secretbox._current
    real_install = REAL_INSTALL
    try:
        real_install(tmp_path / "secrets.key", secret_key=secret_key)
        assert (tmp_path / "secrets.key").stat().st_mode & 0o077 == 0
        assert secretbox.warnings() and "same directory" in secretbox.warnings()[0]
        apart = tmp_path / "elsewhere" / "secrets.key"
        real_install(apart, secret_key=secret_key)
        assert secretbox.warnings() == []
        (tmp_path / "loose.key").write_text(base64.b64encode(bytes(32)).decode() + "\n")
        (tmp_path / "loose.key").chmod(0o644)
        with pytest.raises(vault.VaultError, match="other users"):
            real_install(tmp_path / "loose.key", secret_key=secret_key)
    finally:
        secretbox.configure(original)


# --- leases -------------------------------------------------------------------------------


def test_a_lease_is_a_short_name_a_model_can_carry_and_the_store_cannot_replay() -> None:
    names = {lease.new() for _ in range(500)}
    assert len(names) == 500
    for name in names:
        assert len(name) == 16 and name.startswith("lease-")
        assert not set(name.removeprefix("lease-")) & set("ilou"), "nothing that reads as a digit"
        assert lease.read(name) == name
        assert name not in lease.digest(name)


@pytest.mark.parametrize(
    "written",
    [
        "lease-k7m2q9xd01",
        "  LEASE-K7M2Q9XD01 ",
        "`lease-k7m2q9xd01`",
        '"lease-k7m2q9xd01"',
        "k7m2q9xd01",
        "lease-k7m2q-9xd01",
        "lease-k7m2q9xdol",  # o for 0, l for 1
    ],
)
def test_a_lease_reads_the_same_however_a_model_writes_it(written: str) -> None:
    assert lease.read(written) == "lease-k7m2q9xd01"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "lease-",
        "lease-k7m2q9xd0",
        "lease-k7m2q9xd012",
        "lease-k7m2q9xd0u",
        "7",
        "a.b.c",
        "é" * 10,
    ],
)
def test_what_is_not_a_leases_name_is_refused_before_the_store_is_read(bad: str) -> None:
    assert lease.read(bad) is None


# --- the catalogue and the light ----------------------------------------------------------


def test_the_catalogue_refuses_unknown_fields_and_missing_secrets_by_name_only() -> None:
    kind, fields, version = kinds.clean_fields(
        "ssh_password", {"username": " noc ", "password": " pw with spaces "}, version=""
    )
    assert (kind.id, version) == ("ssh_password", "SSH-2")
    assert fields == {"username": "noc", "password": " pw with spaces "}, "secrets kept verbatim"
    for kind_id, given, message in [
        ("ssh_password", {"username": "noc"}, "password: required"),
        ("ssh_password", {"username": "noc", "password": "x", "extra": "y"}, "extra: not a field"),
        ("sftp", {"username": "noc"}, "password: give password or private_key"),
        (
            "snmp_v3",
            {
                "username": "u",
                "auth_protocol": "SHA",
                "auth_key": "k" * 8,
                "priv_protocol": "AES-128",
            },
            "priv_key: required when privacy is on",
        ),
        # Telnet became a kind (ADR #481); rlogin never will.
        ("rlogin", {}, "kind: one of"),
    ]:
        with pytest.raises(kinds.CredentialError, match=message) as caught:
            kinds.clean_fields(kind_id, given, version="")
        assert "k" * 8 not in str(caught.value)
    for host in ("http://10.0.0.1", "10.0.0.1:22", "a b", "", "-bad.example"):
        with pytest.raises(kinds.CredentialError):
            kinds.clean_host(host)
    assert kinds.clean_host(" Router-1.Example.NET. ") == "router-1.example.net"
    assert kinds.clean_host("2001:db8::1") == "2001:db8::1"
    # ADR #608: SNMP's may be a network's, written as one; no other kind's may.
    assert kinds.clean_host("10.1.2.3/16", "snmp_community") == "10.1.0.0/16"
    assert kinds.clean_host("10.1.2.3/32", "snmp_v3") == "10.1.2.3"
    for bad, of in (("10.0.0.0/16", "ssh_password"), ("10.0.0.0/99", "snmp_v3")):
        with pytest.raises(kinds.CredentialError, match="host"):
            kinds.clean_host(bad, of)


def test_the_light_is_green_yellow_red_or_grey_and_always_says_why() -> None:
    ok = {"at": 10.0, "ok": True, "latency_ms": 12.0, "detail": "SSH-2.0-OpenSSH"}
    bad = {"at": 9.0, "ok": False, "latency_ms": None, "detail": "connection refused"}
    slow = {**ok, "latency_ms": health.SLOW_MS + 1}
    assert health.status([ok, ok], checkable=True, monitored=True)["state"] == "up"
    assert health.status([ok, bad], checkable=True, monitored=True)["state"] == "degraded"
    assert health.status([slow], checkable=True, monitored=True)["state"] == "degraded"
    down = health.status([bad, ok], checkable=True, monitored=True)
    assert down["state"] == "down" and "connection refused" in down["reason"]
    assert health.status([], checkable=True, monitored=True)["state"] == "unknown"
    assert health.status([ok], checkable=False, monitored=True)["state"] == "unknown"
    for answer in (down, health.status([], checkable=False, monitored=False)):
        assert answer["reason"]
