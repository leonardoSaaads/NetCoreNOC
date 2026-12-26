"""An MQTT broker as small as the example's questions: who may connect, what is retained, what was
published. One thread per connection; :attr:`FakeBroker.live` is said to whoever subscribes."""

from __future__ import annotations

import socketserver
import struct
import threading
from typing import Any

USER, PASSWORD = "noc", "br0ker-pass"


def _text(raw: bytes, at: int) -> tuple[str, int]:
    end = at + 2 + struct.unpack("!H", raw[at : at + 2])[0]
    return raw[at + 2 : end].decode(), end


def _covers(asked: str, topic: str) -> bool:
    """`+` is one level and `#` the rest; neither reaches a `$` topic from the first level."""
    if topic.startswith("$") and asked[:1] in "+#":
        return False
    wanted, have = asked.split("/"), topic.split("/")
    for n, level in enumerate(wanted):
        if level == "#":
            return True
        if n >= len(have) or level not in ("+", have[n]):
            return False
    return len(wanted) == len(have)


class FakeBroker:
    def __init__(self) -> None:
        self.retained = {"$SYS/broker/clients/connected": "12", "site/7/state": "online"}
        self.live = {"site/7/temp": "21.5"}
        self.published: list[tuple[str, str, bool]] = []
        self.connections = 0
        outer = self

        class Handler(socketserver.StreamRequestHandler):
            def packet(self) -> tuple[int, bytes]:
                first = self.rfile.read(1)
                if not first:
                    return 0, b""
                size, place = 0, 0
                while True:
                    digit = self.rfile.read(1)[0]
                    size |= (digit & 0x7F) << (7 * place)
                    place += 1
                    if not digit & 0x80:
                        return first[0], self.rfile.read(size)

            def handle(self) -> None:
                outer.connections += 1
                _, hello = self.packet()
                _, at = _text(hello, 0)
                _, at = _text(hello, at + 4)  # the protocol's level, the flags, the keep-alive
                user, at = _text(hello, at) if hello[7] & 0x80 else ("", at)
                secret = _text(hello, at)[0] if hello[7] & 0x40 else ""
                known = (user, secret) == (USER, PASSWORD)
                self.wfile.write(bytes([0x20, 2, 0, 0 if known else 4]))
                while known:
                    kind, body = self.packet()
                    if kind >> 4 == 8:
                        self.subscribed(_text(body, 2)[0], body[:2])
                    elif kind >> 4 == 3:
                        topic, end = _text(body, 0)
                        outer.published.append((topic, body[end:].decode(), bool(kind & 1)))
                    else:
                        return

            def subscribed(self, asked: str, number: bytes) -> None:
                self.wfile.write(bytes([0x90, 3]) + number + b"\0")
                for flag, said in ((1, outer.retained), (0, outer.live)):
                    for topic, text in said.items():
                        if _covers(asked, topic):
                            raw = struct.pack("!H", len(topic)) + topic.encode() + text.encode()
                            self.wfile.write(bytes([0x30 | flag, len(raw)]) + raw)

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.server: Any = Server(("127.0.0.1", 0), Handler)
        self.port = int(self.server.server_address[1])
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
