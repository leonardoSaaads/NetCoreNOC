"""The proxy reached by address, heard on both stacks, explained without its secret (ADR #527).

* ``server`` may be a name, an IPv4 address or an IPv6 address — typed bare or as a URL — and is
  refused when it carries credentials or an unbracketed IPv6 address that would be misread;
* an IPv4 device heard on a dual-stack socket is its IPv4 address, so ``allowed_sources`` written in
  IPv4 still applies and the appliance sees one device, not two;
* the HTTP proxy is the configuration's alone — ``HTTPS_PROXY`` in the environment is ignored, so
  ``test`` checks the path the batches really take;
* ``report`` and ``test`` say where the path breaks in one line, and the report never carries the
  token, even when the log does.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from netcorenoc.proxy import config, diagnose, report
from netcorenoc.proxy.forwarder import Forwarder
from netcorenoc.proxy.link import Link

TOKEN = "ncp_" + "B" * 43


@pytest.mark.parametrize(
    ("typed", "url"),
    [
        ("noc.example.com", "https://noc.example.com"),
        ("203.0.113.10", "https://203.0.113.10"),
        ("203.0.113.10:8443", "https://203.0.113.10:8443"),
        ("2001:db8::10", "https://[2001:db8::10]"),
        ("[2001:db8::10]:8443", "https://[2001:db8::10]:8443"),
        ("https://[2001:db8::10]:8443/", "https://[2001:db8::10]:8443"),
        ("http://[::1]:8080", "http://[::1]:8080"),
        ("http://127.0.0.2:8080", "http://127.0.0.2:8080"),
    ],
)
def test_a_server_may_be_a_name_or_an_address(typed: str, url: str) -> None:
    assert config.check_server(config.normalize_server(typed)) == url


@pytest.mark.parametrize(
    ("url", "said"),
    [
        ("http://203.0.113.10", "must be an https:// URL"),
        ("http://127.0.0.1.evil.example", "must be an https:// URL"),
        ("https://2001:db8::10:8443", "brackets"),
        ("https://user:secret@noc.example.com", "only scheme, host, port and path"),
        ("https://noc.example.com/?x=1", "only scheme, host, port and path"),
    ],
)
def test_a_server_that_would_be_misread_is_refused_by_name(url: str, said: str) -> None:
    with pytest.raises(config.ConfigError, match="") as caught:
        config.check_server(url)
    assert said in str(caught.value)


def test_an_ipv4_device_on_a_dual_stack_socket_is_its_ipv4_address(tmp_path: Path) -> None:
    assert config.plain_source("::ffff:10.20.0.5") == "10.20.0.5"
    assert config.plain_source("2001:db8::5") == "2001:db8::5"
    assert config.plain_source("fe80::1%eth0") == "fe80::1%eth0"
    sent: list[bytes] = []

    def post(body: bytes) -> tuple[int, dict[str, Any]]:
        sent.append(body)
        return 200, {"accepted": json.loads(body)["last"]}

    forwarder = Forwarder(
        config.ProxyConfig(
            server="https://[2001:db8::10]",
            token=TOKEN,
            spool_dir=tmp_path / "spool",
            host="::",
            allowlist="10.20.0.0/16",
        ),
        post=post,
    )
    try:
        forwarder.admit([(b"trap", "::ffff:10.20.0.5", 50000), (b"trap", "::ffff:10.99.0.1", 1)])
        assert (forwarder.received, forwarder.denied) == (1, 1)
        status = forwarder.status()
        assert status["listen"] == "[::]:162" and status["sources"] == ["10.20.0.5"]
        forwarder.send_once()
        records = json.loads(sent[-1])["records"]
        assert len(records) == 1  # the IPv4 device, as IPv4
    finally:
        forwarder.close()


def test_the_http_proxy_is_the_configurations_never_the_environments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://203.0.113.99:3128")
    direct = Link(config.ProxyConfig(server="https://noc.example.com", token=TOKEN))
    assert not _proxies(direct)
    named = Link(
        config.ProxyConfig(
            server="https://noc.example.com", token=TOKEN, http_proxy="http://10.0.0.1:3128"
        )
    )
    assert _proxies(named) == {"https": "http://10.0.0.1:3128", "http": "http://10.0.0.1:3128"}
    assert config._http_proxy("http://10.0.0.1:3128/") == "http://10.0.0.1:3128"
    for wrong in ("10.0.0.1:3128", "http://u:p@10.0.0.1:3128", "socks5://10.0.0.1:1080"):
        with pytest.raises(config.ConfigError):
            config._http_proxy(wrong)


def _proxies(link: Link) -> dict[str, str]:
    import urllib.request

    # An empty ProxyHandler has nothing to open with, so the opener drops it — and, having been
    # given one, never adds the default that reads the environment.
    every = link.opener.handlers  # type: ignore[attr-defined]  # set by OpenerDirector.__init__
    handlers = [h for h in every if isinstance(h, urllib.request.ProxyHandler)]
    return dict(handlers[0].proxies) if handlers else {}  # type: ignore[attr-defined]


def test_a_certificate_for_another_address_says_which_entry_it_needs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket
    import ssl

    error = ssl.SSLCertVerificationError()
    error.verify_message = "IP address mismatch, certificate is not valid for '203.0.113.10'."

    def refusing(*_: Any, **__: Any) -> socket.socket:
        raise error

    monkeypatch.setattr(socket, "create_connection", refusing)
    check = diagnose._tls("203.0.113.10", 443, None)
    assert check.state == "fail" and "IP:203.0.113.10" in check.fix


def test_the_report_carries_everything_but_the_token(tmp_path: Path) -> None:
    log = tmp_path / "proxy.log"
    log.write_text(f"ERROR refused, header Bearer {TOKEN}\nERROR other ncp_{'C' * 43}\n")
    status = tmp_path / "status.json"
    status.write_text(
        json.dumps(
            {
                "pid": 7,
                "written_at": time.time(),
                "listen": "0.0.0.0:162",
                "sources": ["10.20.0.5"],
                "received": 3,
                "server": "https://203.0.113.10",
            }
        )
    )
    cfg = config.ProxyConfig(
        server="https://203.0.113.10",
        token=TOKEN,
        log_file=str(log),
        status_file=status,
        source="/etc/netcorenoc-proxy/proxy.conf",
    )
    failing = [diagnose.Check("ok", "DNS", "x"), diagnose.Check("fail", "TCP", "y", "open 443")]
    text = report.build(lambda: cfg, "9.9.9", lambda: failing)
    assert TOKEN not in text and "ncp_C" not in text and "ncp_…(hidden)" in text
    assert "RESULT: blocked at TCP — open 443" in text
    assert "https://203.0.113.10" in text and "10.20.0.5" in text
    assert "== log" in text and "refused, header Bearer" in text


def test_the_verdict_is_one_line_in_three_shapes() -> None:
    ok = diagnose.Check("ok", "TCP", "")
    warn = diagnose.Check("warn", "buffer", "")
    assert diagnose.verdict([ok]) == "RESULT: traps from this host reach NetCoreNOC."
    assert "warnings on: buffer" in diagnose.verdict([ok, warn])
    assert diagnose.verdict([diagnose.Check("fail", "TLS", "d")]) == "RESULT: blocked at TLS — d"
