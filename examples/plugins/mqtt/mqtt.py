"""As much of MQTT 3.1.1 as looking at a broker takes: connect, read topics for a while, publish.

https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/mqtt-v3.1.1.html — the numbers in the comments are its
sections. Nothing but the standard library, so there is nothing to keep up to date. One connection
serves one question and is closed: a troubleshooting check leaves nothing behind on the broker.
"""

from __future__ import annotations

import contextlib
import socket
import ssl
import struct
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

#: 3.2.2.3: why a broker refuses a connection.
REFUSED = {
    1: "it does not speak MQTT 3.1.1",
    2: "it refuses this client's name",
    3: "it is not accepting connections",
    4: "wrong user or password",
    5: "this user is not allowed to connect",
}
CONNECT, CONNACK, PUBLISH, SUBSCRIBE, SUBACK, DISCONNECT = 1, 2, 3, 8, 9, 14
#: The largest packet read: a broker cannot fill this process's memory.
MAX_PACKET = 1024 * 1024


class MqttError(Exception):
    """The broker could not be asked, in a sentence."""


@dataclass(frozen=True)
class Broker:
    host: str
    port: int = 1883
    user: str = ""
    password: str = ""
    tls: bool = False
    timeout_s: float = 10.0


@dataclass(frozen=True)
class Message:
    topic: str
    text: str
    retained: bool


def _text(value: str) -> bytes:
    raw = value.encode()
    return struct.pack("!H", len(raw)) + raw


def _packet(kind: int, body: bytes, flags: int = 0) -> bytes:
    length, size = b"", len(body)
    while True:  # 2.2.3: seven bits a byte, the eighth says there is another
        size, digit = divmod(size, 128)
        length += bytes([digit | (0x80 if size else 0)])
        if not size:
            return bytes([kind << 4 | flags]) + length + body


class Client:
    """One connection, open while the ``with`` block lasts."""

    def __init__(self, broker: Broker) -> None:
        self.broker = broker
        self.connected_ms = 0.0

    def __enter__(self) -> Client:
        broker, started = self.broker, time.monotonic()
        try:
            self.sock = socket.create_connection((broker.host, broker.port), broker.timeout_s)
            if broker.tls:
                context = ssl.create_default_context()
                self.sock = context.wrap_socket(self.sock, server_hostname=broker.host)
            flags = 0x02 | (0x80 if broker.user else 0) | (0x40 if broker.password else 0)
            body = _text("MQTT") + bytes([4, flags]) + struct.pack("!H", 60)
            body += _text(f"netcorenoc-{uuid.uuid4().hex[:10]}")
            body += _text(broker.user) if broker.user else b""
            body += _text(broker.password) if broker.password else b""
            self.sock.sendall(_packet(CONNECT, body))
            kind, _, answer = self._read()
        except OSError as exc:
            raise MqttError(f"{broker.host}:{broker.port} does not answer: {exc}") from exc
        if kind != CONNACK or len(answer) != 2:
            raise MqttError("it answered something that is not MQTT")
        if answer[1]:
            raise MqttError(REFUSED.get(answer[1], f"it refused the connection ({answer[1]})"))
        self.connected_ms = round((time.monotonic() - started) * 1000, 1)
        return self

    def __exit__(self, *_exc: object) -> None:
        with contextlib.suppress(OSError):
            self.sock.sendall(_packet(DISCONNECT, b""))
        self.sock.close()

    def _exactly(self, size: int) -> bytes:
        out = b""
        while len(out) < size:
            part = self.sock.recv(size - len(out))
            if not part:
                raise MqttError("it closed the connection")
            out += part
        return out

    def _read(self) -> tuple[int, int, bytes]:
        first, size = self._exactly(1)[0], 0
        for place in range(4):
            digit = self._exactly(1)[0]
            size |= (digit & 0x7F) << (7 * place)
            if not digit & 0x80:
                break
        else:
            raise MqttError("it answered something that is not MQTT")
        if size > MAX_PACKET:
            raise MqttError("a message is larger than 1 MB")
        return first >> 4, first & 0x0F, self._exactly(size)

    def listen(self, topic: str, seconds: float) -> Iterator[Message]:
        """What arrives on ``topic`` (``+`` and ``#`` allowed) within ``seconds``."""
        self.sock.sendall(_packet(SUBSCRIBE, struct.pack("!H", 1) + _text(topic) + b"\0", 2))
        until = time.monotonic() + seconds
        while (left := until - time.monotonic()) > 0:
            self.sock.settimeout(left)
            try:
                kind, flags, body = self._read()
            except TimeoutError:
                return
            except OSError as exc:
                raise MqttError(f"the connection broke: {exc}") from exc
            if kind == SUBACK and body[2:] == b"\x80":
                raise MqttError(f"this user may not read {topic}")
            if kind == PUBLISH:
                end = 2 + struct.unpack("!H", body[:2])[0]
                named = body[2:end].decode(errors="replace")
                start = end + (2 if flags & 0x06 else 0)
                yield Message(named, body[start:].decode(errors="replace"), bool(flags & 1))

    def publish(self, topic: str, text: str, retain: bool) -> None:
        self.sock.sendall(_packet(PUBLISH, _text(topic) + text.encode(), int(retain)))
