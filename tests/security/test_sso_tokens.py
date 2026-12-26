"""The signature on a token (ADR #570): each algorithm accepted, each way to fake one refused."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from netcorenoc.crosscutting.sso import config, fetch, jose
from netcorenoc.crosscutting.sso.rules import GroupRule, access_for

CLAIMS = {"sub": "ana"}
HASHES = {"256": hashes.SHA256(), "384": hashes.SHA384(), "512": hashes.SHA512()}
CURVES = {
    "ES256": (ec.SECP256R1(), "P-256", 32),
    "ES384": (ec.SECP384R1(), "P-384", 48),
    "ES512": (ec.SECP521R1(), "P-521", 66),
}
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _rsa_jwk(key: rsa.RSAPrivateKey) -> dict[str, Any]:
    n = key.public_key().public_numbers()
    return {"kty": "RSA", "n": b64(n.n.to_bytes(key.key_size // 8)), "e": b64(b"\x01\x00\x01")}


def _made(alg: str) -> tuple[str, dict[str, Any]]:
    """A token signed under ``alg``, and the key that verifies it."""
    signed = (
        f"{b64(json.dumps({'alg': alg, 'kid': 'k'}).encode())}.{b64(json.dumps(CLAIMS).encode())}"
    )
    data = signed.encode()
    if alg == "EdDSA":
        ed = ed25519.Ed25519PrivateKey.generate()
        raw = ed.public_key().public_bytes_raw()
        jwk, signature = {"kty": "OKP", "crv": "Ed25519", "x": b64(raw)}, ed.sign(data)
    elif alg in CURVES:
        curve, crv, size = CURVES[alg]
        key = ec.generate_private_key(curve)
        r, s = decode_dss_signature(key.sign(data, ec.ECDSA(HASHES[alg[2:]])))
        point = key.public_key().public_numbers()
        jwk = {"kty": "EC", "crv": crv, "x": b64(point.x.to_bytes(size))}
        jwk["y"], signature = b64(point.y.to_bytes(size)), r.to_bytes(size) + s.to_bytes(size)
    else:
        digest = HASHES[alg[2:]]
        pss = padding.PSS(padding.MGF1(digest), digest.digest_size)
        scheme = padding.PKCS1v15() if alg.startswith("RS") else pss
        jwk, signature = _rsa_jwk(RSA_KEY), RSA_KEY.sign(data, scheme, digest)
    return f"{signed}.{b64(signature)}", {"keys": [{**jwk, "kid": "k", "use": "sig"}]}


@pytest.mark.parametrize("alg", sorted(jose.ALGORITHMS))
def test_every_algorithm_verifies_and_a_changed_claim_does_not(alg: str) -> None:
    token, keys = _made(alg)
    assert jose.verify(token, keys) == CLAIMS
    head, _body, tail = token.split(".")
    forged = f"{head}.{b64(json.dumps({'sub': 'admin'}).encode())}.{tail}"
    with pytest.raises(jose.TokenError):
        jose.verify(forged, keys)


def _token(header: dict[str, Any], signature: bytes = b"") -> str:
    return f"{b64(json.dumps(header).encode())}.{b64(json.dumps(CLAIMS).encode())}.{b64(signature)}"


def test_no_signature_is_not_one() -> None:
    _good, keys = _made("RS256")
    for alg in ("none", "None", "", None, 5, ["RS256"]):
        with pytest.raises(jose.TokenError, match="not accepted"):
            jose.verify(_token({"alg": alg}), keys)


def test_a_public_key_is_not_a_shared_secret() -> None:
    """RFC 8725 §2.1: the token says HS256, signed with the bytes of the published RSA key."""
    _good, keys = _made("RS256")
    public = RSA_KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    head, body, _tail = _token({"alg": "HS256", "kid": "k"}).split(".")
    mac = hmac.new(public, f"{head}.{body}".encode(), hashlib.sha256).digest()
    with pytest.raises(jose.TokenError, match="not accepted"):
        jose.verify(f"{head}.{body}.{b64(mac)}", keys)


def test_a_key_the_provider_did_not_publish_is_not_one() -> None:
    """A key inside the token's own header is an invitation to trust the token."""
    token, keys = _made("RS256")
    with pytest.raises(jose.UnknownKeyError):
        jose.verify(token, {"keys": []})
    with pytest.raises(jose.UnknownKeyError):
        jose.verify(token, {"keys": [{**keys["keys"][0], "use": "enc"}]})
    with pytest.raises(jose.UnknownKeyError):
        jose.verify(token, {"keys": [{**keys["keys"][0], "alg": "PS256"}]})
    with pytest.raises(jose.UnknownKeyError):
        jose.verify(_token({"alg": "RS256", "kid": "x", "jwk": keys["keys"][0]}), keys)


def test_a_short_key_and_a_malformed_one_are_refused() -> None:
    weak = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    head, body, _tail = _token({"alg": "RS256"}).split(".")
    signature = weak.sign(f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())
    with pytest.raises(jose.TokenError, match="1024 bits"):
        jose.verify(f"{head}.{body}.{b64(signature)}", {"keys": [_rsa_jwk(weak)]})
    token, keys = _made("ES256")
    off_the_curve = {**keys["keys"][0], "y": b64(b"\x01" * 32)}
    with pytest.raises(jose.TokenError, match="malformed"):
        jose.verify(token, {"keys": [off_the_curve]})


@pytest.mark.parametrize(
    "token", ["", "a.b", "a.b.c.d", "!.!.!", "e30.e30.", "W10.e30.", "x" * 70_000]
)
def test_what_is_not_a_token_is_refused_in_a_sentence(token: str) -> None:
    with pytest.raises(jose.TokenError):
        jose.verify(token, {"keys": []})


def test_a_critical_extension_is_refused() -> None:
    _good, keys = _made("RS256")
    with pytest.raises(jose.TokenError, match="extension"):
        jose.verify(_token({"alg": "RS256", "crit": ["exp"], "exp": 1}), keys)


# -- where the appliance may be sent, and what the groups give -------------------------------------


@pytest.mark.parametrize(
    ("url", "fine"),
    [
        ("https://id.example/realms/isp", True),
        ("http://localhost:8080/realms/isp", True),
        ("http://id.example/realms/isp", False),
        ("https://user:pass@id.example/", False),
        ("https://id.example/#x", False),
        ("https://id.example\\@evil.example/", False),
        ("https://id.example/a b", False),
        ("https://id.example:99999/", False),
        ("file:///etc/passwd", False),
        ("//id.example", False),
        ("", False),
    ],
)
def test_only_https_addresses_are_called(url: str, fine: bool) -> None:
    assert fetch.acceptable_url(url) is fine


def test_the_highest_role_wins_and_its_reach_is_its_own_groups() -> None:
    rules = (
        GroupRule("tier1", "viewer"),
        GroupRule("south", "editor", brokers=(1,), customers=(7,)),
        GroupRule("north", "editor", brokers=(2,), customers=(8, 9)),
        GroupRule("leads", "editor", brokers=(1,)),
        GroupRule("admins", "admin"),
    )
    assert access_for(rules, ["sales"]) is None and access_for(rules, []) is None
    both = access_for(rules, ["tier1", "south", "north"])
    assert both is not None and (both.role, both.brokers, both.customers) == (
        "editor",
        (1, 2),
        (7, 8, 9),
    )
    lead = access_for(rules, ["south", "leads"])
    assert lead is not None and (lead.brokers, lead.customers) == ((1,), None)
    admin = access_for(rules, ["south", "admins"])
    assert admin is not None and (admin.role, admin.brokers, admin.customers) == (
        "admin",
        None,
        None,
    )


def test_a_configuration_that_cannot_be_read_is_off() -> None:
    kept = config.SsoConfig(enabled=True, name="X", rules=(GroupRule("g", "viewer", (1,), None),))
    assert config.from_document(config.to_document(kept)) == kept
    for text in (None, "", "{", "[]", '{"rules": [{"role": "admin"}]}', '{"rules": 5}', "null"):
        assert config.from_document(text) == config.SsoConfig()


def test_the_public_view_holds_no_secret() -> None:
    held = config.SsoConfig(
        issuer="https://id.example",
        client_secret="hush",
        scim_hash="digest",
        public_url="https://n",
    )
    shown = config.public_view(held)
    assert "hush" not in json.dumps(shown) and "digest" not in json.dumps(shown)
    assert shown["client_secret_set"] and shown["scim"]["token_set"]
    assert shown["paths"]["redirect"] == "/api/login/sso/callback"
