"""ADR #605 — a broker's devices are asked by its proxy, which is where they are.

The server says what to ask in the answers it gives; the proxy opens every connection. What these
hold: the list reaches the proxy once and again only when it changes; what it heard reaches the
server once; a server or a proxy that knows nothing of it goes on working; a restart keeps the
list.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from netcorenoc.ingest.wire.echo import Sweep
from netcorenoc.proxy import forwarder
from netcorenoc.proxy.orders import Orders


class Server:
    """The door's half: a revision in every answer, the list to one that holds another."""

    def __init__(self, knows: bool = True) -> None:
        self.knows = knows
        self.asked: dict[str, Any] = {"revision": "a1", "watch": {"every_s": 60, "hosts": {}}}
        self.bodies: list[dict[str, Any]] = []

    def post(self, body: bytes) -> tuple[int, dict[str, object]]:
        batch = json.loads(body)
        self.bodies.append(batch)
        if not self.knows:
            return (422, {"detail": []}) if "orders" in batch else (200, {"accepted": 0})
        held = batch.get("orders")
        new = held is not None and held != self.asked["revision"]
        orders = self.asked if new else self.asked["revision"]
        return 200, {"accepted": batch["last"], "orders": orders}


def _proxy(tmp_path: Path, server: Server) -> forwarder.Forwarder:
    config = forwarder.ProxyConfig(
        server="http://127.0.0.1:8080", token="ncp_test", spool_dir=tmp_path / "spool"
    )
    return forwarder.Forwarder(config, post=server.post)


def _answer(wanted: Mapping[str, str]) -> Sweep:
    return Sweep({ip: (1.234, "icmp") for ip in wanted if ip != "10.0.0.2"}, frozenset())


def test_the_list_arrives_and_what_was_heard_goes_back_once(tmp_path: Path) -> None:
    server = Server()
    server.asked["watch"]["hosts"] = {"10.0.0.1": "icmp", "10.0.0.2": "icmp"}
    proxy = _proxy(tmp_path, server)
    proxy.orders.sweep = _answer
    proxy.heartbeat()
    assert "orders" not in server.bodies[0], "nothing new is sent before the server names it"
    assert proxy.orders.due(), "the server named a list this proxy does not hold"
    proxy.heartbeat()
    assert server.bodies[1]["orders"] == ""
    assert not proxy.orders.due()

    proxy.orders.turn(1000.0)
    assert proxy.orders.due(), "what was heard waits to be told"
    proxy.heartbeat()
    assert server.bodies[2]["heard"] == {
        "at": 1000.0,
        "answers": {"10.0.0.1": [1.2, "icmp"]},
        "silent": ["10.0.0.2"],
    }
    assert not proxy.orders.due(), "and is told once"
    proxy.close()


def test_a_restart_keeps_the_list_and_asks_for_nothing(tmp_path: Path) -> None:
    server = Server()
    server.asked["watch"]["hosts"] = {"10.0.0.1": "icmp"}
    first = _proxy(tmp_path, server)
    first.heartbeat()
    first.heartbeat()
    first.close()
    again = _proxy(tmp_path, server)
    again.orders.sweep = _answer
    assert again.orders.revision == "a1"
    again.orders.turn(1.0)  # with the link still down
    assert again.orders.results is not None
    again.heartbeat()
    assert "orders" not in server.bodies[-1]
    again.heartbeat()
    assert server.bodies[-1]["heard"]["answers"], "told as soon as the server is back"
    again.close()


def test_a_server_that_knows_nothing_of_it_is_sent_nothing_new(tmp_path: Path) -> None:
    server = Server(knows=False)
    proxy = _proxy(tmp_path, server)
    proxy.orders.sweep = _answer
    proxy.orders.held = {"revision": "old", "watch": {"hosts": {"10.0.0.1": "icmp"}}}
    proxy.heartbeat()
    proxy.orders.turn(1.0)
    assert not proxy.orders.due()
    # A server put back to an older version after this proxy learned of the orders.
    proxy.orders.named = "a1"
    proxy.heartbeat()
    assert "orders" in server.bodies[-2] and "orders" not in server.bodies[-1]
    assert not proxy.orders.due()
    proxy.close()


def test_a_failure_while_asking_never_reaches_the_traps(tmp_path: Path) -> None:
    import threading

    def broken(_wanted: Mapping[str, str]) -> Sweep:
        stop.set()
        raise OSError("no buffer space")

    stop = threading.Event()
    orders = Orders(tmp_path, sweep=broken)
    orders.held = {"revision": "a", "watch": {"every_s": 60, "hosts": {"10.0.0.1": "icmp"}}}
    orders.run(stop)  # returns: the failure was logged, not raised
    assert orders.results is None


def test_syslog_is_let_in_as_the_server_says_and_counted(tmp_path: Path) -> None:
    """ADR #606: the gate stands beside the devices: a flood never crosses the customer's link."""
    server = Server()
    proxy = _proxy(tmp_path, server)
    line = b"<187>1: %LINK-3-UPDOWN: Interface Gi0/1, changed state to down"
    proxy.admit([(line, "10.0.0.1", 514)])
    assert proxy.received == 0, "none until the server asks for it"
    server.asked["syslog"] = [4, True, 5, 100.0]
    proxy.heartbeat()
    proxy.heartbeat()
    proxy.admit([(line, "10.0.0.1", 514), (b"<191>debug", "10.0.0.1", 514)])
    assert proxy.received == 1
    proxy.heartbeat()
    assert server.bodies[-1]["syslog"] == [1, 0, 1, 0]
    proxy.close()
    again = _proxy(tmp_path, server)
    again.admit([(line, "10.0.0.1", 514)])
    assert again.received == 1, "a restart keeps what the server said"
    again.close()
