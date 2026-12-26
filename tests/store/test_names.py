"""The database's address outlives the DNS that gave it (ADR #577): names.Loop."""

from __future__ import annotations

import asyncio
import socket
import threading
from collections.abc import Iterator
from typing import Any

import pytest

from netcorenoc.crosscutting.process import names
from netcorenoc.store.core import failover


class Dns:
    """What `socket.getaddrinfo` answers: an address, an error, or nothing until `woken`."""

    def __init__(self) -> None:
        self.address: str | None = "10.0.0.1"
        self.error: OSError | None = None
        self.woken = threading.Event()
        self.asked = 0

    def __call__(self, host: str, port: int, *_: int) -> list[Any]:
        self.asked += 1
        if self.error is not None:
            raise self.error
        if self.address is None:
            self.woken.wait(5)
        address = self.address or "10.0.0.9"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]


@pytest.fixture
def dns(monkeypatch: pytest.MonkeyPatch) -> Iterator[Dns]:
    dns = Dns()
    monkeypatch.setattr(socket, "getaddrinfo", dns)
    monkeypatch.setattr(names, "WAIT_S", 0.05)
    yield dns
    dns.woken.set()


@pytest.fixture
def loop(dns: Dns) -> Iterator[names.Loop]:
    loop = names.Loop({"db"})
    yield loop
    loop.close()


def ask(loop: names.Loop, host: str = "db") -> str:
    found = loop.run_until_complete(loop.getaddrinfo(host, 5432, type=socket.SOCK_STREAM))
    return str(found[0][4][0])


def test_the_last_address_serves_while_the_dns_fails_or_hangs(loop: names.Loop, dns: Dns) -> None:
    assert ask(loop) == "10.0.0.1"
    dns.error = socket.gaierror(socket.EAI_AGAIN, "Temporary failure in name resolution")
    assert ask(loop) == "10.0.0.1"
    dns.error, dns.address = None, None  # a dead server: no answer at all, for up to a minute
    assert ask(loop) == "10.0.0.1"
    asked = dns.asked
    assert ask(loop) == "10.0.0.1"
    assert dns.asked == asked, "a lookup under way is joined, not started again"


def test_a_new_address_wins_and_a_late_one_is_kept(loop: names.Loop, dns: Dns) -> None:
    ask(loop)
    dns.address = "10.0.0.2"
    assert ask(loop) == "10.0.0.2"
    dns.address = None
    assert ask(loop) == "10.0.0.2"
    dns.woken.set()  # the slow answer lands after the caller went on without it
    loop.run_until_complete(asyncio.sleep(0.05))
    dns.error = socket.gaierror(socket.EAI_AGAIN, "")
    assert ask(loop) == "10.0.0.9"


def test_a_name_that_is_gone_is_an_answer(loop: names.Loop, dns: Dns) -> None:
    ask(loop)
    dns.error = socket.gaierror(socket.EAI_NONAME, "Name or service not known")
    with pytest.raises(socket.gaierror):
        ask(loop)


def test_nothing_is_kept_for_any_other_name_nor_before_a_first_answer(
    loop: names.Loop, dns: Dns
) -> None:
    ask(loop, "mail")
    dns.error = socket.gaierror(socket.EAI_AGAIN, "")
    for host in ("mail", "db"):
        with pytest.raises(socket.gaierror):
            ask(loop, host)


def test_a_name_asked_once_is_asked_again(
    loop: names.Loop, dns: Dns, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A standby connects once and waits for months; the provider moves its load balancer."""
    monkeypatch.setattr(names, "REFRESH_S", 0.01)
    ask(loop)
    ask(loop)
    dns.address = "10.0.0.3"
    loop.run_until_complete(asyncio.sleep(0.1))
    assert dns.asked >= 4
    assert len(loop._again) == 1, "one timer per name, however often it is asked"
    dns.error = socket.gaierror(socket.EAI_AGAIN, "")
    assert ask(loop) == "10.0.0.3"


def test_the_names_are_the_url_s_hosts() -> None:
    url = "postgresql://u:p@pg-1:5432,pg-2/noc?target_session_attrs=read-write"
    assert failover.hosts(url) == {"pg-1", "pg-2"}
    assert failover.hosts("postgresql://u@db.example/noc") == {"db.example"}
