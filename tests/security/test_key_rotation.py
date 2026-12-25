"""Key rotation, the pieces (ADR #544): a key file holds the key in use and the previous ones.

The claims a rotation rests on, before any database: a value sealed under the previous key still
opens and a new one is sealed under the key in use; a lookup digest is matched under both; a
password made with the previous key still signs in and asks to be rewritten; a credential and a
lease signed under the previous secrets key still open and verify. And the file itself: comments
and blank lines ignored, the same key twice or too many keys refused.
"""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Iterator
from pathlib import Path

import pytest

from netcorenoc.crosscutting.identity import auth, totp
from netcorenoc.crosscutting.sealing import secretbox, vault

OLD, NEW = bytes(range(32)), bytes(range(32, 64))


@pytest.fixture
def rotating() -> Iterator[None]:
    """The process holds NEW in use and OLD as previous; the suite's key is put back after."""
    before_vault, before_box = vault.current(), secretbox.current()
    vault.configure(vault.Vault.from_keys([NEW, OLD]))
    secretbox.configure(secretbox.SecretBox.from_keys([NEW, OLD]))
    try:
        yield
    finally:
        vault.configure(before_vault)
        secretbox.configure(before_box)


def _line(key: bytes) -> str:
    return base64.b64encode(key).decode("ascii")


def test_a_key_file_holds_the_key_in_use_first_then_the_previous_ones(tmp_path: Path) -> None:
    path = tmp_path / "rotating.key"
    path.write_text(f"# rotated 2026-12-13\n{_line(NEW)}\n\n{_line(OLD)}\n", encoding="ascii")
    path.chmod(0o600)
    keys, created = vault.read_keys(path)
    assert keys == [NEW, OLD] and not created
    assert vault.read_key(path) == (NEW, False)
    keyring = vault.Vault.from_keys(keys)
    assert keyring.kids == (keyring.kid, vault.Vault.from_key(OLD).kid)
    with pytest.raises(vault.VaultError, match="same key twice"):
        vault.Vault.from_keys([NEW, NEW])
    with pytest.raises(vault.VaultError, match="at most"):
        vault.parse_keys("\n".join(_line(bytes([n]) * 32) for n in range(5)), "five.key")
    with pytest.raises(vault.VaultError, match="key 2 is not a base64"):
        vault.parse_keys(f"{_line(NEW)}\nnot base64!", "bad.key")
    with pytest.raises(vault.VaultError, match="holds no key"):
        vault.parse_keys("# only a comment\n", "empty.key")


def test_a_value_sealed_under_the_previous_key_opens_and_new_ones_take_the_key_in_use() -> None:
    old = vault.Vault.from_key(OLD)
    token = old.seal("app_user.email", "vera@example.com")
    keyring = vault.Vault.from_keys([NEW, OLD])
    assert vault.token_kid(token) == old.kid
    assert keyring.open_text("app_user.email", token) == "vera@example.com"
    fresh = keyring.seal("app_user.email", "vera@example.com")
    assert vault.token_kid(fresh) == keyring.kid != old.kid
    with pytest.raises(vault.VaultError, match="another secret key"):
        vault.Vault.from_key(NEW).open("app_user.email", token)  # once OLD's line is removed
    assert keyring.indexes("email", "a@b.c") == [
        keyring.index("email", "a@b.c"),
        old.index("email", "a@b.c"),
    ]


def test_a_password_made_with_the_previous_key_signs_in_and_asks_to_be_rewritten() -> None:
    before = vault.current()
    try:
        vault.configure(vault.Vault.from_key(OLD))
        stored = auth.hash_password("correct horse battery")
        assert stored.startswith(f"{auth.SCHEME}${vault.Vault.from_key(OLD).kid.hex()}$")
        vault.configure(vault.Vault.from_keys([NEW, OLD]))
        assert auth.verify_password("correct horse battery", stored)
        assert not auth.verify_password("wrong horse battery", stored)
        assert auth.needs_rehash(stored)
        rewritten = auth.hash_password("correct horse battery")
        assert not auth.needs_rehash(rewritten)
        vault.configure(vault.Vault.from_key(NEW))  # the previous key's line removed
        assert not auth.verify_password("correct horse battery", stored)
        assert auth.verify_password("correct horse battery", rewritten)
    finally:
        vault.configure(before)


def test_a_hash_of_the_scheme_that_named_no_key_is_tried_under_each_key() -> None:
    """`scrypt-p1` (v0.32 to this release) carries no key identifier: tried under every key."""
    salt = b"s" * 16
    derived = hashlib.scrypt(
        vault.Vault.from_key(OLD).pepper("correct horse battery"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    stored = "$".join(
        (
            auth.KEYED_SCHEME,
            str(2**14),
            "8",
            "1",
            base64.b64encode(salt).decode(),
            base64.b64encode(derived).decode(),
        )
    )
    before = vault.current()
    try:
        vault.configure(vault.Vault.from_keys([NEW, OLD]))
        assert auth.verify_password("correct horse battery", stored)
        assert auth.needs_rehash(stored)
        vault.configure(vault.Vault.from_key(NEW))
        assert not auth.verify_password("correct horse battery", stored)
    finally:
        vault.configure(before)


@pytest.mark.usefixtures("rotating")
def test_a_recovery_code_made_under_the_previous_key_is_matched_by_its_digest() -> None:
    made = vault.Vault.from_key(OLD).index(
        "app_user.recovery_code", totp.normalise_recovery("ab12-cd34")
    )
    assert made in totp.recovery_digests("AB12-CD34")
    assert totp.recovery_digest("AB12-CD34") == totp.recovery_digests("AB12-CD34")[0] != made


@pytest.mark.usefixtures("rotating")
def test_a_credential_and_a_lease_under_the_previous_secrets_key_still_open_and_verify() -> None:
    old = secretbox.SecretBox.from_key(OLD)
    try:
        vault.configure(vault.Vault.from_key(OLD))
        token = old.seal("noc:ref:ssh", {"username": "noc", "password": "pw"})
        signature = old.sign(b"lease")
    finally:
        vault.configure(vault.Vault.from_keys([NEW, OLD]))
    box = secretbox.current()
    kids = secretbox.SecretBox.token_kids(token)
    assert kids == (old.kid, vault.Vault.from_key(OLD).kid)
    assert box.open("noc:ref:ssh", token) == {"username": "noc", "password": "pw"}
    assert box.verify(b"lease", signature)
    resealed = box.seal("noc:ref:ssh", box.open("noc:ref:ssh", token))
    assert secretbox.SecretBox.token_kids(resealed) == (box.kid, vault.current().kid)
    assert not secretbox.SecretBox.from_key(NEW).verify(b"lease", signature)
