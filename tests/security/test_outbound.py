"""The shared outbound client keeps its rules whatever the address says (ADR #581).

An admin types the address, but the appliance opens it from inside the network: what is refused here
is what a typed address, a name that resolves elsewhere or an answer that points elsewhere could
otherwise reach.
"""

from __future__ import annotations

import datetime
import ipaddress
import socket
import ssl
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from netcorenoc.crosscutting.net import outbound


class Server:
    """Answers what its path asks for, and keeps what it was sent."""

    def __init__(self, context: ssl.SSLContext | None = None) -> None:
        self.seen: list[tuple[str, str, dict[str, str]]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.do_GET()

            def do_GET(self) -> None:
                outer.seen.append((self.command, self.path, dict(self.headers)))
                if self.path.startswith("/moved"):
                    self.send_response(302)
                    self.send_header("Location", "/stolen")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                size = outbound.MAX_BYTES + 1 if self.path.startswith("/large") else 0
                body = b"x" * size or b'{"ok": true}'
                self.send_response(429 if self.path.startswith("/busy") else 200)
                self.send_header("Retry-After", "7")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args: Any) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        if context is not None:
            self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.port = int(self.server.server_address[1])
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture(autouse=True)
def _direct(monkeypatch: pytest.MonkeyPatch) -> None:
    """Whatever proxy this machine uses is not what is tested."""
    for name in ("http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def server() -> Iterator[Server]:
    running = Server()
    yield running
    running.close()


@pytest.fixture
def tls(tmp_path: Path) -> Iterator[tuple[Server, str]]:
    """The same server behind a certificate only its own authority signed, and that authority."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Acme internal")])
    now = datetime.datetime.now(datetime.UTC)
    here = x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))])
    made = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(here, critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem = made.public_bytes(serialization.Encoding.PEM)
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    file = tmp_path / "server.pem"
    file.write_bytes(pem + private)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(file)
    running = Server(context)
    yield running, pem.decode()
    running.close()


def test_an_answer_comes_back_whatever_its_status(server: Server) -> None:
    said = outbound.request("GET", f"http://127.0.0.1:{server.port}/fine")
    assert said.ok and said.json() == {"ok": True}
    busy = outbound.request("POST", f"http://127.0.0.1:{server.port}/busy", body=b"{}")
    assert (busy.status, busy.ok, busy.retry_after) == (429, False, 7.0)


def test_a_redirect_is_never_followed(server: Server) -> None:
    with pytest.raises(outbound.OutboundError, match="redirect, which is not followed"):
        outbound.request("GET", f"http://127.0.0.1:{server.port}/moved", headers={"X-Key": "k"})
    assert [path for _method, path, _headers in server.seen] == ["/moved"]


def test_an_answer_is_bounded(server: Server) -> None:
    with pytest.raises(outbound.OutboundError, match="more than 512 KiB"):
        outbound.request("GET", f"http://127.0.0.1:{server.port}/large")


def test_an_error_names_the_host_and_never_the_token_in_the_address(server: Server) -> None:
    for path in ("/moved/bot-t0ken", "/large/bot-t0ken"):
        with pytest.raises(outbound.OutboundError) as refused:
            outbound.request("GET", f"http://127.0.0.1:{server.port}{path}")
        assert "t0ken" not in str(refused.value) and "127.0.0.1" in str(refused.value)
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))  # nothing listens there
        port = taken.getsockname()[1]
        with pytest.raises(outbound.OutboundError, match=r"did not answer") as silent:
            outbound.request("GET", f"http://127.0.0.1:{port}/bot-t0ken")
    assert "t0ken" not in str(silent.value)


def test_a_name_is_judged_by_where_it_really_leads(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check reads the connection, so a second answer from the DNS changes nothing."""
    peers = iter([("169.254.169.254", server.port), ("93.184.215.14", server.port)])

    class Elsewhere(socket.socket):
        def getpeername(self) -> Any:
            return next(peers)

    def connect(_address: Any, *_args: Any, **_kwargs: Any) -> socket.socket:
        reached = Elsewhere()
        reached.connect(("127.0.0.1", server.port))
        return reached

    monkeypatch.setattr(socket, "create_connection", connect)
    with pytest.raises(outbound.OutboundError, match="reserved for the machine"):
        outbound.request("GET", "http://hooks.example/a")
    with pytest.raises(outbound.OutboundError, match="outside this network: use https"):
        outbound.request("GET", "http://hooks.example/a")
    assert server.seen == [], "refused before a request was sent"


@pytest.mark.parametrize(
    ("peer", "plain", "refused"),
    [
        ("169.254.169.254", False, True),  # AWS, Azure, Google Cloud
        ("::ffff:169.254.169.254", False, True),
        ("fe80::1%eth0", False, True),
        ("fd00:ec2::254", False, True),
        ("100.100.100.200", False, True),
        ("0.0.0.0", False, True),
        ("224.0.0.1", False, True),
        ("8.8.8.8", True, True),
        ("8.8.8.8", False, False),
        ("10.1.2.3", True, False),  # a receiver in the same network
        ("127.0.0.1", True, False),
        ("fd12::1", True, False),
    ],
)
def test_where_a_request_may_go(peer: str, plain: bool, refused: bool) -> None:
    assert (outbound._refusal(peer, plain=plain) is not None) is refused


@pytest.mark.parametrize(
    "peer", ["10.1.2.3", "127.0.0.1", "fd12::1", "100.64.0.1", "::ffff:10.0.0.1"]
)
def test_a_customers_plugin_never_reaches_inside(peer: str) -> None:
    assert outbound._refusal(peer, plain=False, public=True) == "is inside this network"
    assert outbound._refusal(peer, plain=False) is None


def test_outside_alone_is_judged_before_and_at_the_connection(
    tls: tuple[Server, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    server, authority = tls
    url = f"https://127.0.0.1:{server.port}/fine"
    with pytest.raises(outbound.OutboundError, match="without https"):
        outbound.request("GET", url.replace("https", "http"), public_only=True)
    with pytest.raises(outbound.OutboundError, match="is inside this network"):
        outbound.request("GET", url, ca_pem=authority, public_only=True)
    # A name that says it is outside, and leads inside: the connection is what is believed.
    monkeypatch.setattr(outbound, "where", lambda _host: "outside")
    with pytest.raises(outbound.OutboundError, match="is inside this network"):
        outbound.request("GET", url, ca_pem=authority, public_only=True)
    assert server.seen == []


def test_a_certificate_is_always_checked(tls: tuple[Server, str]) -> None:
    server, authority = tls
    url = f"https://127.0.0.1:{server.port}/fine"
    with pytest.raises(outbound.OutboundError, match="certificate is not trusted here"):
        outbound.request("GET", url)
    assert outbound.request("GET", url, ca_pem=authority).json() == {"ok": True}
    with pytest.raises(outbound.OutboundError, match="not a certificate in PEM form"):
        outbound.request("GET", url, ca_pem="-----BEGIN nothing")


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/a",
        "file:///etc/passwd",
        "https://",
        "https://user:pw@example.com/",
        "https://example.com/#part",
        "https://example.com\\@evil.example/",
        "https://example.com/a b",
        "https://example.com:notaport/",
        "https://example.com/\r\nHost: evil",
    ],
)
def test_what_is_not_an_address_is_refused(url: str) -> None:
    assert not outbound.well_formed(url)
    with pytest.raises(outbound.OutboundError, match="not an http"):
        outbound.request("GET", url)
