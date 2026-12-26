"""An OpenID Connect provider on a local port, over TLS with a certificate authority of its own.

The appliance talks to it exactly as it talks to Keycloak: it reads the discovery document and the
keys, exchanges a code at the token endpoint (client secret, PKCE and redirect address checked), and
may read the userinfo endpoint. What a *browser* does at a provider — the person typing a password —
is :meth:`FakeIdp.authorize`, which a test calls with the address the appliance sent the browser to
and who signs in; it returns where the provider would send that browser back.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import ipaddress
import json
import ssl
import tempfile
import threading
import time
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509.oid import NameOID

from netcorenoc.crosscutting.sso import oidc, provider
from netcorenoc.crosscutting.sso.config import SsoConfig, fingerprint
from netcorenoc.crosscutting.sso.rules import GroupRule
from netcorenoc.store import Store

CLIENT_ID, CLIENT_SECRET = "netcorenoc", "s%cret: with / signs"
PUBLIC_URL = "https://noc.example.test"
#: What everyone the provider signs in says, unless a test says otherwise.
CLAIMS: dict[str, Any] = {
    "sub": "ana-0001",
    "preferred_username": "ana",
    "name": "Ana Souza",
    "email": "ana@isp.example",
    "groups": ["noc-operators"],
    "amr": ["pwd", "otp"],
    "sid": "provider-session-1",
}
RULES = (
    GroupRule("noc-admins", "admin"),
    GroupRule("noc-operators", "editor"),
    GroupRule("noc-viewers", "viewer"),
)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@cache
def _rsa(name: str) -> rsa.RSAPrivateKey:
    del name  # one key per name: generating them is the slowest thing here
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@cache
def _tls() -> tuple[str, str]:
    """``(the authority's PEM, a file with the server's certificate and key)``."""
    now = datetime.datetime.now(datetime.UTC)
    ca_key, key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fake provider CA")])

    def certificate(subject: x509.Name, public: Any) -> x509.CertificateBuilder:
        return (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(ca_name)
            .public_key(public)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30))
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False
            )
        )

    ca = (
        certificate(ca_name, ca_key.public_key())
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), False)
        .add_extension(
            x509.KeyUsage(False, False, False, False, False, True, True, False, False), True
        )
        .sign(ca_key, hashes.SHA256())
    )
    names = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    leaf = (
        certificate(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "idp")]), key.public_key())
        .add_extension(x509.SubjectAlternativeName(names), False)
        .sign(ca_key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    path = Path(tempfile.mkdtemp(prefix="fakeidp-")) / "server.pem"
    path.write_bytes(
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + leaf.public_bytes(pem)
    )
    return ca.public_bytes(pem).decode(), str(path)


class FakeIdp:
    """``with FakeIdp() as idp:``. What a test changes is a plain attribute."""

    def __init__(self) -> None:
        self.ca_pem, chain = _tls()
        self.kid = "key-1"
        self.published = ["key-1"]
        #: Written over the discovery document, over an ID token's claims, over its header.
        self.discovery: dict[str, Any] = {}
        self.claims: dict[str, Any] = {}
        self.header: dict[str, Any] = {}
        self.userinfo: dict[str, Any] = {}
        self.says_iss = True
        #: Cleared, it accepts a connection and says nothing until it is set again.
        self.speaks = threading.Event()
        self.speaks.set()
        #: What it was asked: the path of every request, and the authorization requests' queries.
        self.requests: list[str] = []
        self.asked: list[dict[str, str]] = []
        self._codes: dict[str, dict[str, Any]] = {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                outer._answer(self, "")

            def do_POST(self) -> None:
                outer._answer(self, self.rfile.read(int(self.headers["Content-Length"])).decode())

            def log_message(self, *_args: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain)
        self._server.socket = context.wrap_socket(self._server.socket, server_side=True)
        self.issuer = f"https://localhost:{self._server.server_address[1]}/realms/isp"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> FakeIdp:
        provider.forget()
        self._thread.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.speaks.set()
        self._server.shutdown()
        self._server.server_close()

    # -- the provider's own side ------------------------------------------------------------------

    def _answer(self, handler: BaseHTTPRequestHandler, body: str) -> None:
        path = urlsplit(handler.path).path.removeprefix("/realms/isp")
        self.requests.append(path)
        self.speaks.wait(20)
        status: int
        answer: dict[str, Any]
        status, answer = 404, {"error": "not_found"}
        if path == "/.well-known/openid-configuration":
            status, answer = 200, self._document()
        elif path == "/jwks":
            status, answer = 200, {"keys": [self._jwk(kid) for kid in self.published]}
        elif path == "/token":
            status, answer = self._token(handler.headers.get("Authorization", ""), body)
        elif path == "/userinfo" and handler.headers.get("Authorization") == "Bearer access":
            status, answer = 200, self.userinfo
        raw = json.dumps(answer).encode()
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)

    def _document(self) -> dict[str, Any]:
        return {
            "issuer": self.issuer,
            "authorization_endpoint": self.issuer + "/auth",
            "token_endpoint": self.issuer + "/token",
            "jwks_uri": self.issuer + "/jwks",
            "userinfo_endpoint": self.issuer + "/userinfo",
            "token_endpoint_auth_methods_supported": ["client_secret_basic", "client_secret_post"],
            "authorization_response_iss_parameter_supported": self.says_iss,
            **self.discovery,
        }

    @staticmethod
    def _jwk(kid: str) -> dict[str, str]:
        numbers = _rsa(kid).public_key().public_numbers()
        return {
            "kty": "RSA",
            "use": "sig",
            "alg": "RS256",
            "kid": kid,
            "n": _b64(numbers.n.to_bytes(256)),
            "e": _b64(numbers.e.to_bytes(3)),
        }

    def _token(self, authorization: str, body: str) -> tuple[int, dict[str, Any]]:
        form = {k: v[0] for k, v in parse_qs(body).items()}
        pair = base64.b64decode(authorization.removeprefix("Basic ")).decode().split(":")
        if [unquote(p) for p in pair] != [CLIENT_ID, CLIENT_SECRET]:
            return 401, {"error": "invalid_client"}
        held = self._codes.pop(form.get("code", ""), None)
        if held is None:
            return 400, {"error": "invalid_grant", "error_description": "code not valid"}
        challenge = _b64(hashlib.sha256(form.get("code_verifier", "").encode()).digest())
        if held["challenge"] != challenge or held["redirect_uri"] != form.get("redirect_uri"):
            return 400, {"error": "invalid_grant", "error_description": "PKCE or redirect"}
        return 200, {
            "access_token": "access",
            "token_type": "Bearer",
            "id_token": self.sign(held["claims"]),
        }

    def sign(self, claims: dict[str, Any]) -> str:
        """A token of this provider's; a claim whose value is None is left out."""
        header = {"alg": "RS256", "kid": self.kid, "typ": "JWT", **self.header}
        kept = {k: v for k, v in claims.items() if v is not None}
        signed = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(kept).encode())}"
        signature = _rsa(self.kid).sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{signed}.{_b64(signature)}"

    def logout_token(self, **claims: Any) -> str:
        now = time.time()
        events: dict[str, Any] = {oidc.LOGOUT_EVENT: {}}
        base = {"iss": self.issuer, "aud": CLIENT_ID, "iat": now, "jti": "1", "events": events}
        return self.sign({**base, **claims})

    # -- the person at the provider ---------------------------------------------------------------

    def authorize(self, url: str, **claims: Any) -> str:
        """Someone signs in at the address the browser was sent to: where it is sent back."""
        assert url.startswith(self.issuer + "/auth?"), url
        asked = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.asked.append(asked)
        now = time.time()
        code = f"code-{len(self.asked)}"
        self._codes[code] = {
            "challenge": asked["code_challenge"],
            "redirect_uri": asked["redirect_uri"],
            "claims": {
                "iss": self.issuer,
                "aud": asked["client_id"],
                "iat": now,
                "exp": now + 300,
                "auth_time": now,
                "nonce": asked["nonce"],
                **CLAIMS,
                **self.claims,
                **claims,
            },
        }
        back = {"code": code, "state": asked["state"]}
        if self.says_iss:
            back["iss"] = self.issuer
        return asked["redirect_uri"].removeprefix(PUBLIC_URL) + "?" + urlencode(back)


# -- an appliance that trusts it ------------------------------------------------------------------


def config_for(idp: FakeIdp, **fields: Any) -> SsoConfig:
    """A configuration as a passed test leaves it."""
    config = SsoConfig(
        **{
            "enabled": True,
            "name": "Fake ID",
            "issuer": idp.issuer,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "ca_pem": idp.ca_pem.strip(),  # as the settings route keeps it
            "public_url": PUBLIC_URL,
            "rules": RULES,
            **fields,
        }
    )
    return SsoConfig(**{**config.__dict__, "proven": fingerprint(config)})


async def trust(store: Store, idp: FakeIdp, **fields: Any) -> SsoConfig:
    """Keep that configuration, as the settings screen would."""
    config = config_for(idp, **fields)
    async with store.lock:
        await store.set_sso_config(config)
        await store.commit()
    return config


async def sign_in(client: httpx.AsyncClient, idp: FakeIdp, **claims: Any) -> httpx.Response:
    """The whole sign-in, from the button to the page the browser lands on."""
    begun = await client.post("/api/login/sso", json={})
    assert begun.status_code == 200, begun.text
    return await client.get(idp.authorize(begun.json()["url"], **claims))
