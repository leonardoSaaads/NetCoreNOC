"""SNMPv3's User-based Security Model, the half both directions share (RFC 3414, 3826, 7860).

A trap is checked with it (`usm.py`) and a device is asked with it (`snmpread.py`): the header's
bytes, the keys a password becomes at one engine, and what a cipher is given. **Not the cipher
itself** — the appliance has `cryptography`, a remote proxy has the OpenSSL its Python came with
(`libcrypto.py`) — so this module needs the standard library alone and travels with the proxy.
"""

from __future__ import annotations

import hashlib
import hmac
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from netcorenoc.ingest.wire import ber

__all__ = [
    "AUTH_PROTOCOLS",
    "FLAG_AUTH",
    "FLAG_PRIV",
    "FLAG_REPORTABLE",
    "MAX_BOOTS",
    "NONE",
    "PRIV_PROTOCOLS",
    "Cipher",
    "Hasher",
    "Header",
    "UsmError",
    "ciphering",
    "localize",
    "mac",
    "master_key",
    "parse_header",
    "privacy_key",
]

Hasher = Callable[..., Any]
#: ``cipher(name, key, iv, data, encrypt)``, ``name`` being ``aes-cfb`` or ``3des-cbc``.
Cipher = Callable[[str, bytes, bytes, bytes, bool], bytes]

USM_SECURITY_MODEL = 3
FLAG_AUTH, FLAG_PRIV, FLAG_REPORTABLE = 0x01, 0x02, 0x04
MAX_BOOTS = 2_147_483_647
NONE = "none"

#: Authentication protocol → (hash, truncated MAC length). RFC 3414 (MD5, SHA-1), RFC 7860 (SHA-2).
AUTH_PROTOCOLS: dict[str, tuple[Hasher, int]] = {
    "MD5": (hashlib.md5, 12),
    "SHA": (hashlib.sha1, 12),
    "SHA-224": (hashlib.sha224, 16),
    "SHA-256": (hashlib.sha256, 24),
    "SHA-384": (hashlib.sha384, 32),
    "SHA-512": (hashlib.sha512, 48),
}
#: Privacy protocols. `-C` is the Reeder key extension Cisco uses for AES-192/256; the plain names
#: are the Blumenthal extension Net-SNMP uses. The names match what equipment configuration says.
PRIV_PROTOCOLS: tuple[str, ...] = (
    "DES",
    "3DES",
    "AES-128",
    "AES-192",
    "AES-256",
    "AES-192-C",
    "AES-256-C",
)
_KEY_SIZE = {
    "DES": 16,
    "3DES": 32,
    "AES-128": 16,
    "AES-192": 24,
    "AES-256": 32,
    "AES-192-C": 24,
    "AES-256-C": 32,
}
_REEDER = frozenset({"3DES", "AES-192-C", "AES-256-C"})


class UsmError(Exception):
    """A v3 message refused, with the quarantine reason an operator reads."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Header:
    """The parts of an SNMPv3 message USM reads, with where the MAC sits in the bytes."""

    msg_id: int
    flags: int
    engine_id: bytes
    boots: int
    engine_time: int
    user: bytes
    auth_params: bytes
    auth_offset: int
    priv_params: bytes
    data_tag: int
    data: bytes


def parse_header(data: bytes) -> Header:
    """Walk the message's BER by hand, because the MAC check needs byte offsets, not values."""
    try:
        outer = ber.tlv(data, 0, 0x30)
        version = ber.tlv(data, outer.start, 0x02)
        if ber.integer(data, version) != 3:
            raise UsmError("v3-malformed")
        globl = ber.tlv(data, version.end, 0x30)
        msg_id = ber.tlv(data, globl.start, 0x02)
        max_size = ber.tlv(data, msg_id.end, 0x02)
        flags = ber.tlv(data, max_size.end, 0x04)
        model = ber.tlv(data, flags.end, 0x02)
        if ber.integer(data, model) != USM_SECURITY_MODEL:
            raise UsmError("v3-unsupported-security-model")
        params = ber.tlv(data, globl.end, 0x04)
        usm = ber.tlv(data, params.start, 0x30)
        engine = ber.tlv(data, usm.start, 0x04)
        boots = ber.tlv(data, engine.end, 0x02)
        clock = ber.tlv(data, boots.end, 0x02)
        user = ber.tlv(data, clock.end, 0x04)
        auth = ber.tlv(data, user.end, 0x04)
        priv = ber.tlv(data, auth.end, 0x04)
        body = ber.tlv(data, params.end)
        boots_value, time_value = ber.integer(data, boots), ber.integer(data, clock)
        number = ber.integer(data, msg_id)
    except ber.BerError as exc:
        raise UsmError("v3-malformed") from exc
    if body.tag not in (0x30, 0x04) or flags.end - flags.start != 1:
        raise UsmError("v3-malformed")
    if not (0 <= boots_value <= MAX_BOOTS and 0 <= time_value <= MAX_BOOTS):
        raise UsmError("v3-malformed")
    return Header(
        msg_id=number,
        flags=data[flags.start],
        engine_id=data[engine.start : engine.end],
        boots=boots_value,
        engine_time=time_value,
        user=data[user.start : user.end],
        auth_params=data[auth.start : auth.end],
        auth_offset=auth.start,
        priv_params=data[priv.start : priv.end],
        data_tag=body.tag,
        data=data[body.start : body.end] if body.tag == 0x04 else data[body.offset : body.end],
    )


def master_key(secret: bytes, auth: str) -> bytes:
    """RFC 3414 A.2: Ku, the hash of `secret` repeated to 1 MiB with the user's auth hash."""
    hasher = AUTH_PROTOCOLS[auth][0](b"")
    hasher.update((secret * (1_048_576 // len(secret) + 1))[:1_048_576])
    digest: bytes = hasher.digest()
    return digest


def localize(master: bytes, engine_id: bytes, auth: str) -> bytes:
    """RFC 3414 A.2: Kul = H(Ku || engineID || Ku)."""
    digest: bytes = AUTH_PROTOCOLS[auth][0](master + engine_id + master).digest()
    return digest


def privacy_key(auth: str, priv: str, master: bytes, engine_id: bytes) -> bytes:
    """The localized privacy key, extended to the cipher's size by the scheme its name implies."""
    key = localize(master, engine_id, auth)
    size = _KEY_SIZE[priv]
    if priv in _REEDER:
        while len(key) < size:  # Reeder: repeat password-to-key over the key so far
            key += localize(master_key(key, auth), engine_id, auth)
    else:
        for _ in range(1, math.ceil(size / len(key))):  # Blumenthal: append H(key so far)
            key += AUTH_PROTOCOLS[auth][0](key).digest()
    return key[:size]


def mac(auth: str, key: bytes, message: bytes, offset: int) -> bytes:
    """The message's authentication code, computed with its own bytes at ``offset`` zeroed."""
    hasher, length = AUTH_PROTOCOLS[auth]
    zeroed = message[:offset] + bytes(length) + message[offset + length :]
    return hmac.new(key, zeroed, hasher).digest()[:length]


def ciphering(
    priv: str, key: bytes, boots: int, engine_time: int, salt: bytes
) -> tuple[str, bytes, bytes]:
    """Which cipher, with which key and initial vector: RFC 3414 §8 (DES-CBC), the Reeder draft
    (3DES-EDE-CBC), RFC 3826 (AES-CFB128)."""
    if priv in ("DES", "3DES"):
        size = 8 if priv == "DES" else 24
        iv = bytes(a ^ b for a, b in zip(key[size : size + 8], salt))  # noqa: B905 - 3.10 too
        # DES is 3DES with K1 = K2 = K3. A legacy cipher: the equipment's protocol chose it.
        return "3des-cbc", key[:8] * 3 if priv == "DES" else key[:24], iv
    return "aes-cfb", key, boots.to_bytes(4, "big") + engine_time.to_bytes(4, "big") + salt
