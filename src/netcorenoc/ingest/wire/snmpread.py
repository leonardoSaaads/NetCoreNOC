"""Asking a device over SNMP: v1, v2c and v3, and only ever asking (ADR #612).

GET, GETNEXT and GETBULK: there is no SET in this module, so nothing that reads through it can
change a device. It is the broker's own way to its devices, used alike by this appliance and by a
remote proxy, where the devices of a customer's site are: hence the standard library alone, and a
socket and a thread instead of an event loop. A caller with many devices uses many threads.

**What a device answers is bounded**: a time and a number of objects for one reading, so an agent
that answers in circles, or one with a hundred thousand interfaces, costs that much and no more.
**And checked**: an answer counts when it is to the request that was sent, from the address it was
sent to, and — where the access is authenticated — signed with the same key.
"""

from __future__ import annotations

import hmac
import secrets
import socket
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from netcorenoc.ingest.wire import ber, usmcore
from netcorenoc.ingest.wire.libcrypto import NoCipherError
from netcorenoc.ingest.wire.snmppdu import (
    REPORT,
    RESPONSE,
    Answer,
    Value,
    arcs_of,
    name_of,
    read_answer,
    tlv,
    whole,
)
from netcorenoc.ingest.wire.usmcore import FLAG_AUTH, FLAG_PRIV, FLAG_REPORTABLE, NONE

__all__ = ["MAX_OBJECTS", "Access", "SnmpError", "Value", "Values", "read"]

Values = dict[str, Value]

#: Every object of one reading, all its tables together.
MAX_OBJECTS = 40_000
#: Objects asked for in one GETBULK, and in one GET: an answer that fits one datagram.
REPETITIONS, AT_ONCE = 25, 20
MAX_MESSAGE = 65_507

_GET, _GETNEXT, _GETBULK = 0xA0, 0xA1, 0xA5
_NO_SUCH_NAME, _TOO_BIG = 2, 1
_ERRORS = {
    3: "bad value",
    5: "the device refused (genErr)",
    6: "this access may not read there",
    16: "this access may not read there",
}
#: `usmStats`: why an engine reports instead of answering (RFC 3414 §5).
_STATS = "1.3.6.1.6.3.15.1.1."
_NOT_IN_TIME = f"{_STATS}2.0"
_REPORTS = {
    f"{_STATS}1.0": "the device does not take this user at this security level",
    f"{_STATS}3.0": "the device does not know this user",
    f"{_STATS}4.0": "the device did not say its engine ID",
    f"{_STATS}5.0": "wrong authentication password or protocol",
    f"{_STATS}6.0": "wrong privacy password or protocol",
}


class SnmpError(Exception):
    """The device did not answer, or refused; the message says which, and never a secret."""


@dataclass(frozen=True)
class Access:
    """What to sign in with. A secret is never part of what this prints as."""

    version: str  # v1, v2c or v3
    community: str = field(default="", repr=False)
    user: str = ""
    auth: str = NONE
    auth_key: str = field(default="", repr=False)
    priv: str = NONE
    priv_key: str = field(default="", repr=False)

    @classmethod
    def of(cls, version: str, fields: Mapping[str, str]) -> Access:
        if version != "v3":
            return cls(version, community=fields["community"])
        return cls(
            "v3",
            user=fields["username"],
            auth=fields.get("auth_protocol") or NONE,
            auth_key=fields.get("auth_key") or "",
            priv=fields.get("priv_protocol") or NONE,
            priv_key=fields.get("priv_key") or "",
        )


class _Device:
    """One device being read: its socket, its request numbers and, in v3, its engine."""

    def __init__(
        self, host: str, port: int, access: Access, cipher: usmcore.Cipher, until: float,
        timeout: float, tries: int,
    ) -> None:  # fmt: skip
        family, kind, proto, _name, address = socket.getaddrinfo(
            host, port, type=socket.SOCK_DGRAM
        )[0]
        self.access, self.cipher, self.until = access, cipher, until
        self.timeout, self.tries = timeout, tries
        self.number = secrets.randbelow(2**30)
        self.engine, self.boots, self.clock, self.clock_at = b"", 0, 0, 0.0
        self.auth_key = self.priv_key = b""
        self.sock = socket.socket(family, kind, proto)
        self.sock.connect(address)  # only this address is heard, and its refusals are

    def close(self) -> None:
        self.sock.close()

    # -- one exchange ------------------------------------------------------------------------------

    def ask(self, tag: int, oids: Sequence[str], first: int = 0, second: int = 0) -> Answer:
        """Ask once, again when nothing comes, and return the answer to it."""
        if self.access.version == "v3" and not self.engine:
            self._discover()
        renewed = False
        while True:
            answer = self._exchange(tag, oids, first, second)
            if answer.tag == RESPONSE:
                return answer
            said = next((oid for oid, _value in answer.binds), "")
            if said == _NOT_IN_TIME and not renewed:  # it restarted, or its clock had run ahead
                renewed = True
                continue
            raise SnmpError(_REPORTS.get(said, "the device refused the message"))

    def _exchange(
        self, tag: int, oids: Sequence[str], first: int, second: int, *, asking: bool = False
    ) -> Answer:
        for _ in range(self.tries):  # each time a new number: a late answer is not mistaken
            self.number = self.number % (2**31 - 1) + 1
            self._send(self._message(self._pdu(tag, oids, first, second), asking))
            answer = self._hear(asking)
            if answer is not None:
                return answer
        if self.engine and self.access.priv != NONE:  # it answered before the question was private
            raise SnmpError("no answer to this user: check its privacy password and protocol")
        raise SnmpError("no answer")

    def _pdu(self, tag: int, oids: Sequence[str], first: int, second: int) -> bytes:
        binds = (tlv(0x30, name_of(oid), b"\x05\x00") for oid in oids)
        return tlv(tag, whole(self.number), whole(first), whole(second), tlv(0x30, *binds))

    def _send(self, message: bytes) -> None:
        if time.monotonic() >= self.until:
            raise SnmpError("not read in time")
        try:
            self.sock.send(message)
        except ConnectionRefusedError as exc:
            raise SnmpError("nothing listens on that UDP port") from exc
        except OSError as exc:
            raise SnmpError(f"cannot be reached ({exc.strerror or type(exc).__name__})") from exc

    def _hear(self, asking: bool) -> Answer | None:
        end = min(time.monotonic() + self.timeout, self.until)
        while (left := end - time.monotonic()) > 0:
            self.sock.settimeout(left)
            try:
                data = self.sock.recv(MAX_MESSAGE + 1)
            except TimeoutError:
                return None
            except ConnectionRefusedError as exc:
                raise SnmpError("nothing listens on that UDP port") from exc
            except OSError as exc:
                raise SnmpError(f"cannot be reached ({exc.strerror or 'network'})") from exc
            try:
                answer = self._open(data, asking)
            except (ber.BerError, usmcore.UsmError, ValueError, IndexError) as exc:
                del exc  # not an answer to this: a late one, another's, or noise
                continue
            if answer is not None:
                return answer
        return None

    # -- the message -------------------------------------------------------------------------------

    def _message(self, pdu: bytes, asking: bool) -> bytes:
        access = self.access
        if access.version != "v3":
            version = 0 if access.version == "v1" else 1
            return tlv(0x30, whole(version), tlv(0x04, access.community.encode()), pdu)
        flags, user, clock = FLAG_REPORTABLE, b"", 0
        signed = private = b""
        body = tlv(0x30, tlv(0x04, self.engine), tlv(0x04), pdu)
        if not asking:
            user = access.user.encode()
            clock = self.clock + int(time.monotonic() - self.clock_at)
            if access.auth != NONE:
                flags |= FLAG_AUTH
                signed = bytes(usmcore.AUTH_PROTOCOLS[access.auth][1])
            if access.priv != NONE:
                flags |= FLAG_PRIV
                private = secrets.token_bytes(8)
                name, key, iv = usmcore.ciphering(
                    access.priv, self.priv_key, self.boots, clock, private
                )
                if name == "3des-cbc":
                    body += bytes(-len(body) % 8)
                body = tlv(0x04, self.cipher(name, key, iv, body, True))
        header = tlv(0x30, whole(self.number), whole(MAX_MESSAGE), tlv(0x04, bytes((flags,))),
                      whole(usmcore.USM_SECURITY_MODEL))  # fmt: skip
        security = tlv(0x30, tlv(0x04, self.engine), whole(self.boots if user else 0),
                        whole(clock), tlv(0x04, user), tlv(0x04, signed),
                        tlv(0x04, private))  # fmt: skip
        message = tlv(0x30, whole(3), header, tlv(0x04, security), body)
        if not signed:
            return message
        at = usmcore.parse_header(message).auth_offset
        code = usmcore.mac(access.auth, self.auth_key, message, at)
        return message[:at] + code + message[at + len(code) :]

    def _open(self, data: bytes, asking: bool) -> Answer | None:
        """The answer in a message, once it is known to be one; None for another request's."""
        if self.access.version != "v3":
            outer = ber.tlv(data, 0, 0x30)
            version = ber.tlv(data, outer.start, 0x02)
            community = ber.tlv(data, version.end, 0x04)
            answer = read_answer(data, community.end)
            return answer if answer.request == self.number else None
        header = usmcore.parse_header(data)
        if header.msg_id != self.number:
            return None
        if asking:
            self._learn(header)
            return Answer(REPORT, self.number, 0, 0, ())
        plain = header.data
        if header.flags & FLAG_AUTH and self.access.auth != NONE:
            code = usmcore.mac(self.access.auth, self.auth_key, data, header.auth_offset)
            if not hmac.compare_digest(code, header.auth_params):
                raise SnmpError("wrong authentication password or protocol")
            self._learn(header)
            if header.flags & FLAG_PRIV:
                name, key, iv = usmcore.ciphering(
                    self.access.priv, self.priv_key, header.boots, header.engine_time,
                    header.priv_params,
                )  # fmt: skip
                plain = self.cipher(name, key, iv, header.data, False)
        scoped = ber.tlv(plain, 0, 0x30)
        engine = ber.tlv(plain, scoped.start, 0x04)
        context = ber.tlv(plain, engine.end, 0x04)
        answer = read_answer(plain, context.end)
        if answer.tag == RESPONSE and self.access.auth != NONE and not header.flags & FLAG_AUTH:
            raise usmcore.UsmError("an unsigned answer to a signed question")
        return answer

    # -- the engine --------------------------------------------------------------------------------

    def _discover(self) -> None:
        """Ask the device which engine it is (RFC 3414 §4), and make the keys for it."""
        self._exchange(_GET, (), 0, 0, asking=True)
        if not self.engine:
            raise SnmpError("the device did not say its engine ID")

    def _learn(self, header: usmcore.Header) -> None:
        self.boots, self.clock = header.boots, header.engine_time
        self.clock_at = time.monotonic()
        if self.engine:
            return
        self.engine, access = header.engine_id, self.access
        if access.auth != NONE:
            master = usmcore.master_key(access.auth_key.encode(), access.auth)
            self.auth_key = usmcore.localize(master, self.engine, access.auth)
            if access.priv != NONE:
                master = usmcore.master_key(access.priv_key.encode(), access.auth)
                self.priv_key = usmcore.privacy_key(access.auth, access.priv, master, self.engine)

    # -- readings ----------------------------------------------------------------------------------

    def get(self, oids: Sequence[str]) -> Iterator[tuple[str, Value]]:
        for at in range(0, len(oids), AT_ONCE):
            asked = list(oids[at : at + AT_ONCE])
            while asked:
                answer = self.ask(_GET, asked)
                if answer.status == _NO_SUCH_NAME and 0 < answer.index <= len(asked):
                    del asked[answer.index - 1]  # SNMPv1 refuses the whole for the one it lacks
                    continue
                _refused(answer)
                yield from ((oid, value) for oid, value in answer.binds if value is not None)
                break

    def walk(self, root: str) -> Iterator[tuple[str, Value]]:
        """Every object under ``root``. A device that has none of it says the next thing it has."""
        inside, last, several = arcs_of(root), arcs_of(root), REPETITIONS
        while True:
            at = ".".join(map(str, last))
            if self.access.version == "v1":
                answer = self.ask(_GETNEXT, (at,))
            else:
                answer = self.ask(_GETBULK, (at,), 0, several)
            if answer.status == _NO_SUCH_NAME or not answer.binds:
                return
            if answer.status == _TOO_BIG and several > 1:
                several //= 2
                continue
            _refused(answer)
            for oid, value in answer.binds:
                arcs = arcs_of(oid)
                if arcs[: len(inside)] != inside or arcs <= last or value is None:
                    return  # past the table, back over it, or at the end of all there is
                last = arcs
                yield oid, value


def _refused(answer: Answer) -> None:
    if answer.status:
        raise SnmpError(_ERRORS.get(answer.status, f"the device refused (error {answer.status})"))


def read(
    host: str,
    port: int,
    access: Access,
    cipher: usmcore.Cipher,
    *,
    get: Iterable[str] = (),
    walk: Iterable[str] = (),
    within: float = 60.0,
    timeout: float = 3.0,
    tries: int = 2,
) -> Values:
    """The objects named by ``get``, and every one under each of ``walk``. What the device does not
    have is absent."""
    found: Values = {}
    try:
        device = _Device(host, port, access, cipher, time.monotonic() + within, timeout, tries)
    except OSError as exc:
        raise SnmpError(f"cannot be reached ({exc.strerror or type(exc).__name__})") from exc
    try:
        found.update(device.get(list(get)))
        for root in walk:
            for oid, value in device.walk(root):
                found[oid] = value
                if len(found) > MAX_OBJECTS:
                    raise SnmpError(f"more than {MAX_OBJECTS} objects")
    except NoCipherError as exc:
        raise SnmpError(str(exc)) from exc
    finally:
        device.close()
    return found
