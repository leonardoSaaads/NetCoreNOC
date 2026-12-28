"""SNMPv3 traps: the User-based Security Model on the receiving side (v0.30.0).

RFC 3412 (message format), RFC 3414 (USM, HMAC-MD5/SHA, DES), RFC 3826 (AES-128), RFC 7860
(HMAC-SHA-2), and the AES-192/256 and 3DES drafts equipment ships (Blumenthal, Reeder).

**A trap's sender is the authoritative engine**, so the keys are localized to the engine ID the
message carries. That is what makes this plug-and-play where `snmptrapd` is not: an admin enters a
user's passphrases once and every device configured with that user is accepted, whatever its
engine ID — unless the user is pinned to one. Localized keys are cached per (user, engine),
bounded.

**Cost on the datagram path**: one HMAC over the message (C, in `hashlib`), one AES or DES
decryption when the message is private (C, in `cryptography`), and the BER decode every trap
already pays. No lock, no I/O, no await — `receiver.datagram_received` calls this exactly as it
calls the v2c parser.

Privacy uses `cryptography` (DECISIONS #444), a core dependency: ADR #453 seals secrets at rest
with it too.
"""

from __future__ import annotations

import hmac
import time
from collections import OrderedDict
from typing import Any

from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
from cryptography.hazmat.decrepit.ciphers.modes import CFB
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from pyasn1.codec.ber import decoder
from pysnmp.proto.mpmod.rfc3412 import ScopedPDU

from netcorenoc.ingest.wire import usmcore
from netcorenoc.ingest.wire.snmpconf import SnmpPolicy, UsmUser
from netcorenoc.ingest.wire.usmcore import (
    AUTH_PROTOCOLS,
    FLAG_AUTH,
    FLAG_PRIV,
    MAX_BOOTS,
    NONE,
    Header,
    UsmError,
    localize,
    parse_header,
)

__all__ = ["UsmError", "UsmState", "cipher", "decrypt", "localize", "parse_header", "process"]

#: RFC 3414 §2.2.3: a message more than 150 s behind the sender's clock is a replay.
TIME_WINDOW_S = 150
#: Per-engine clocks and per-(user, engine) localized keys kept; least recently used go first.
CACHE_ENTRIES = 4096


class UsmState:
    """What the receiver remembers between v3 messages: keys and each sender's clock. Bounded."""

    def __init__(self) -> None:
        self._keys: OrderedDict[tuple[str, bytes, bytes, bytes], tuple[bytes, bytes]] = (
            OrderedDict()
        )
        self._clocks: OrderedDict[bytes, tuple[int, int, float]] = OrderedDict()

    def keys(self, user: UsmUser, engine_id: bytes) -> tuple[bytes, bytes]:
        """(authentication key, privacy key), localized to `engine_id` once and then cached."""
        slot = (user.name, user.auth_key, user.priv_key, engine_id)
        found = self._keys.get(slot)
        if found is None:
            auth = localize(user.auth_key, engine_id, user.auth) if user.auth != NONE else b""
            priv = (
                usmcore.privacy_key(user.auth, user.priv, user.priv_key, engine_id)
                if user.priv != NONE
                else b""
            )
            found = (auth, priv)
            self._keys[slot] = found
            if len(self._keys) > CACHE_ENTRIES:
                self._keys.popitem(last=False)
        else:
            self._keys.move_to_end(slot)
        return found

    def in_window(self, engine_id: bytes, boots: int, engine_time: int, now: float) -> bool:
        """RFC 3414 §3.2.7 for a non-authoritative receiver: learn the sender's clock, and refuse
        a message from before a reboot it already announced or more than 150 s behind it."""
        if boots >= MAX_BOOTS:
            return False
        known = self._clocks.get(engine_id)
        if known is not None:
            known_boots, known_time, seen_at = known
            estimate = known_time + int(now - seen_at)
            behind = boots == known_boots and engine_time < estimate - TIME_WINDOW_S
            if boots < known_boots or behind:
                return False
            if boots == known_boots and engine_time <= estimate:
                self._clocks.move_to_end(engine_id)
                return True
        self._clocks[engine_id] = (boots, engine_time, now)
        self._clocks.move_to_end(engine_id)
        if len(self._clocks) > CACHE_ENTRIES:
            self._clocks.popitem(last=False)
        return True


def process(data: bytes, policy: SnmpPolicy, state: UsmState, now: float | None = None) -> Any:
    """Authenticate and decrypt one v3 message; return its PDU and the user it came from.

    Raises :class:`UsmError` with the reason the quarantine shows. The order follows RFC 3414
    §3.2: the user, the security level, the MAC, the clock, and only then the decryption — so an
    unauthenticated message never costs a decryption.
    """
    header = parse_header(data)
    user = policy.users.get(header.user)
    if user is None:
        raise UsmError("v3-unknown-user")
    if user.engine_id is not None and user.engine_id != header.engine_id:
        raise UsmError("v3-unknown-engine-id")
    level = 2 if header.flags & FLAG_PRIV else 1 if header.flags & FLAG_AUTH else 0
    if header.flags & FLAG_PRIV and not header.flags & FLAG_AUTH:
        raise UsmError("v3-malformed")
    if level < user.level:
        raise UsmError("v3-security-level-too-low")
    if level > user.level:
        raise UsmError("v3-unsupported-security-level")
    auth_key, priv_key = state.keys(user, header.engine_id)
    if level >= 1:
        if len(header.auth_params) != AUTH_PROTOCOLS[user.auth][1]:
            raise UsmError("v3-authentication-failed")
        mac = usmcore.mac(user.auth, auth_key, data, header.auth_offset)
        if not hmac.compare_digest(mac, header.auth_params):
            raise UsmError("v3-authentication-failed")
        clock = time.time() if now is None else now
        if policy.time_window and not state.in_window(
            header.engine_id, header.boots, header.engine_time, clock
        ):
            raise UsmError("v3-not-in-time-window")
    if level == 2:
        if header.data_tag != 0x04:
            raise UsmError("v3-malformed")
        scoped = decrypt(user.priv, priv_key, header)
    else:
        if header.data_tag != 0x30:
            raise UsmError("v3-malformed")
        scoped = header.data
    try:
        message, _rest = decoder.decode(scoped, asn1Spec=ScopedPDU())
        pdu = message["data"].getComponent()
    except Exception as exc:
        raise UsmError("v3-decryption-failed" if level == 2 else "v3-malformed") from exc
    return pdu, user


# -- privacy ---------------------------------------------------------------------------------


def cipher(name: str, key: bytes, iv: bytes, data: bytes, encrypt: bool) -> bytes:
    """`usmcore.Cipher`, by `cryptography`. The legacy one is what some equipment still speaks."""
    made: Cipher[Any] = (
        Cipher(TripleDES(key), modes.CBC(iv))  # nosec B304
        if name == "3des-cbc"
        else Cipher(algorithms.AES(key), CFB(iv))
    )
    engine = made.encryptor() if encrypt else made.decryptor()
    done: bytes = engine.update(data) + engine.finalize()
    return done


def decrypt(priv: str, key: bytes, header: Header) -> bytes:
    """What a private message holds."""
    if len(header.priv_params) != 8 or (priv in ("DES", "3DES") and len(header.data) % 8):
        raise UsmError("v3-decryption-failed")
    name, used, iv = usmcore.ciphering(
        priv, key, header.boots, header.engine_time, header.priv_params
    )
    return cipher(name, used, iv, header.data, False)
