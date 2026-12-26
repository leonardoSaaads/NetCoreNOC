"""A signed token, checked against the provider's published keys (ADR #570).

Just the part of JOSE a relying party needs — a compact JWS (RFC 7515) under an **asymmetric**
algorithm — on `cryptography`, which the appliance already carries. What is refused, and why:

* ``none`` and every ``HS*``: the first is no signature, and the second would accept a token signed
  with a *public* key read as a shared secret (RFC 8725 §2.1). The list of algorithms is this
  module's, never the token's;
* a key of another family than the algorithm's, a key published for encryption, RSA under 2048
  bits, and a token whose header names an extension it marks as critical (``crit``).

A failed check raises :class:`TokenError` with the reason — for the log and the audit row; the
person signing in is told only that the answer could not be trusted.
"""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

__all__ = ["ALGORITHMS", "TokenError", "UnknownKeyError", "verify"]

MAX_TOKEN = 64 * 1024
MIN_RSA_BITS = 2048

_SHA: dict[str, hashes.HashAlgorithm] = {
    "256": hashes.SHA256(),
    "384": hashes.SHA384(),
    "512": hashes.SHA512(),
}
_CURVES: dict[str, tuple[str, ec.EllipticCurve, int]] = {
    "ES256": ("P-256", ec.SECP256R1(), 32),
    "ES384": ("P-384", ec.SECP384R1(), 48),
    "ES512": ("P-521", ec.SECP521R1(), 66),
}
#: What a provider may sign with, and the key family each needs.
ALGORITHMS: dict[str, str] = {
    **{f"{kind}{size}": "RSA" for kind in ("RS", "PS") for size in _SHA},
    **dict.fromkeys(_CURVES, "EC"),
    "EdDSA": "OKP",
}


class TokenError(Exception):
    """A token that is not what it must be."""


class UnknownKeyError(TokenError):
    """The token names a key the provider had not published when its keys were read."""


def _decode(text: str) -> bytes:
    try:
        return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise TokenError("a part of the token is not base64url") from exc


def _object(text: str) -> dict[str, Any]:
    try:
        value = json.loads(_decode(text))
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise TokenError("a part of the token is not JSON") from exc
    if not isinstance(value, dict):
        raise TokenError("a part of the token is not a JSON object")
    return value


def _number(jwk: dict[str, Any], name: str) -> int:
    value = jwk.get(name)
    if not isinstance(value, str):
        raise TokenError(f"the key has no {name}")
    return int.from_bytes(_decode(value))


def _candidates(jwks: dict[str, Any], alg: str, kid: str | None) -> list[dict[str, Any]]:
    """The published keys that may have signed this: the named one, or every one that fits."""
    published = jwks.get("keys")
    usable = [
        jwk
        for jwk in (published if isinstance(published, list) else [])
        if isinstance(jwk, dict)
        and jwk.get("kty") == ALGORITHMS[alg]
        and jwk.get("use", "sig") == "sig"
        and jwk.get("alg", alg) == alg
    ]
    return usable if kid is None else [jwk for jwk in usable if jwk.get("kid") == kid]


def _check(jwk: dict[str, Any], alg: str, signature: bytes, signed: bytes) -> None:
    """Raises :class:`InvalidSignature` when ``jwk`` did not sign ``signed``."""
    if ALGORITHMS[alg] == "RSA":
        rsa_key = rsa.RSAPublicNumbers(_number(jwk, "e"), _number(jwk, "n")).public_key()
        if rsa_key.key_size < MIN_RSA_BITS:
            raise TokenError(f"the key has {rsa_key.key_size} bits, under {MIN_RSA_BITS}")
        digest = _SHA[alg[2:]]
        scheme: padding.AsymmetricPadding = (
            padding.PKCS1v15()
            if alg.startswith("RS")
            else padding.PSS(padding.MGF1(digest), digest.digest_size)
        )
        rsa_key.verify(signature, signed, scheme, digest)
    elif ALGORITHMS[alg] == "EC":
        name, curve, size = _CURVES[alg]
        if jwk.get("crv") != name or len(signature) != 2 * size:
            raise InvalidSignature
        point = ec.EllipticCurvePublicNumbers(_number(jwk, "x"), _number(jwk, "y"), curve)
        pair = int.from_bytes(signature[:size]), int.from_bytes(signature[size:])
        ecdsa = ec.ECDSA(_SHA[alg[2:]])
        point.public_key().verify(encode_dss_signature(*pair), signed, ecdsa)
    else:
        if jwk.get("crv") != "Ed25519":
            raise InvalidSignature
        ed_key = ed25519.Ed25519PublicKey.from_public_bytes(_decode(str(jwk.get("x", ""))))
        ed_key.verify(signature, signed)


def verify(token: str, jwks: dict[str, Any]) -> dict[str, Any]:
    """The claims of ``token``, once one of the provider's keys is shown to have signed it."""
    if len(token) > MAX_TOKEN or token.count(".") != 2:
        raise TokenError("this is not a signed token")
    head, body, tail = token.split(".")
    header = _object(head)
    alg, kid = header.get("alg"), header.get("kid")
    if not isinstance(alg, str) or alg not in ALGORITHMS:
        raise TokenError(f"signed with {alg!r}, which is not accepted")
    if "crit" in header:
        raise TokenError("the token requires an extension this appliance does not know")
    keys = _candidates(jwks, alg, kid if isinstance(kid, str) else None)
    if not keys:
        raise UnknownKeyError(f"no published key fits (alg {alg}, kid {kid!r})")
    signature, signed = _decode(tail), f"{head}.{body}".encode("ascii")
    for jwk in keys:
        try:
            _check(jwk, alg, signature, signed)
        except InvalidSignature:
            continue
        except ValueError as exc:  # numbers that are not a point, or not a key
            raise TokenError("a published key is malformed") from exc
        return _object(body)
    raise TokenError("the signature does not match")
