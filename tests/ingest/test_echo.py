"""ADR #605 — asking many addresses at once: what an answer is, and what is not one.

* a refused TCP connection is an answer: only something that is there can refuse;
* one that answers echoes is asked by echo alone, so a firewall cannot speak for a device that is
  off; where ICMP is not permitted it is *not asked*, which is not silence;
* an address nobody answers for is asked three times in one sweep;
* one that never answered is asked now, after ten minutes, then once an hour.
"""

from __future__ import annotations

import socket

import pytest

from netcorenoc.ingest.wire import echo


def test_a_refused_connection_is_an_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(echo, "_icmp", lambda version: None)
    monkeypatch.setattr(echo, "PORTS", (1,))  # nothing listens there: this host refuses
    heard = echo.sweep({"127.0.0.1": ""}, wait=0.5)
    assert heard.answers["127.0.0.1"][1] == "tcp/1"


def test_a_listening_port_is_an_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(echo, "_icmp", lambda version: None)
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = int(server.getsockname()[1])
        monkeypatch.setattr(echo, "PORTS", (port,))
        heard = echo.sweep({"127.0.0.1": f"tcp/{port}"}, wait=0.5)
    assert heard.answers["127.0.0.1"][1] == f"tcp/{port}"


def test_a_real_echo_is_heard_where_icmp_is_permitted() -> None:
    sock = echo._icmp(4)
    if sock is None:
        pytest.skip("unprivileged ICMP is not permitted here")
    sock.close()
    heard = echo.sweep({"127.0.0.1": "icmp", "127.0.0.2": ""}, wait=0.5)
    assert {ip: via for ip, (_ms, via) in heard.answers.items()} == {
        "127.0.0.1": "icmp",
        "127.0.0.2": "icmp",
    }


def test_without_icmp_one_that_echoes_is_not_asked_rather_than_silent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(echo, "_icmp", lambda version: None)
    monkeypatch.setattr(echo, "_knock", lambda addresses, port, wait: {})
    heard = echo.sweep({"192.0.2.1": "icmp", "192.0.2.2": "tcp/22", "192.0.2.3": ""})
    assert heard.answers == {}
    assert heard.unasked == {"192.0.2.1"}, "the one known by its echo could not be asked"


class _Socket:
    def __enter__(self) -> _Socket:
        return self

    def __exit__(self, *_: object) -> None:
        return None


def test_an_echo_is_asked_again_and_a_firewall_does_not_speak_for_the_device(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rounds: list[list[str]] = []
    knocked: list[str] = []

    def ping(_sock: object, _version: int, addresses: list[str], _wait: float) -> echo.Answers:
        rounds.append(list(addresses))
        return {"192.0.2.1": (1.0, "icmp")} if len(rounds) == 2 else {}

    def knock(addresses: list[str], _port: int, _wait: float) -> echo.Answers:
        knocked.extend(addresses)
        return dict.fromkeys(addresses, (1.0, "tcp/22"))

    monkeypatch.setattr(echo, "_icmp", lambda version: _Socket())
    monkeypatch.setattr(echo, "_ping", ping)
    monkeypatch.setattr(echo, "_knock", knock)
    heard = echo.sweep({"192.0.2.1": "icmp", "192.0.2.2": "icmp"})
    assert rounds == [["192.0.2.1", "192.0.2.2"]] * 2 + [["192.0.2.2"]]
    assert set(heard.answers) == {"192.0.2.1"} and not heard.unasked
    assert knocked == [], "a refused connection could be a firewall's, for a device that is off"


@pytest.mark.parametrize("address", ["0.0.0.0", "255.255.255.255", "224.0.0.1", "::", "ff02::1"])  # nosec B104
def test_nobodys_address_is_never_asked(address: str) -> None:
    assert not echo.askable(address)
    assert echo.sweep({address: ""}) == echo.Sweep({}, frozenset())


def test_one_that_never_answers_is_asked_less_and_less() -> None:
    patience = echo.Patience()
    asked = [t for t in range(0, 4 * 3600, 60) if patience.due("192.0.2.1", 1e9 + t)]
    assert asked == [0, 600, 1200, 4800, 8400, 12000]
    assert patience.due("192.0.2.2", 1e9 + 60), "each address has its own"
