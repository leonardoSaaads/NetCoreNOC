"""The certificate this appliance signed itself, for a proxy to trust: `/proxy/ca.pem` (ADR #562).

An appliance installed on a LAN serves HTTPS with a certificate it signed itself, which no other
host trusts. A proxy's host would have to be given the file by hand, and the command the broker's
page shows would fail there. So the appliance publishes that certificate — every TLS handshake
already sends it to whoever connects — with its **pin** in the first line: the SHA-256 of its public
key, in curl's ``--pinnedpubkey`` form. The page puts the pin in the command, the person carries it
over their own signed-in session, and the installer takes the file only from a server holding that
key: nobody on the way can put another in its place.

A certificate signed by an authority is not published here: a public one is trusted already, and
one's own private CA is a file its owner has (``--ca-file``). A pin on it would also break when the
certificate is renewed with a new key.
"""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from netcorenoc.crosscutting.process.settings import Settings, SettingsError

__all__ = ["pem", "pin"]

_NONE = b"# This appliance does not serve HTTPS with a certificate it signed itself.\n"


def pin(certificate: x509.Certificate) -> str:
    """``sha256//…``: what curl and wget take as ``--pinnedpubkey``."""
    key = certificate.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return "sha256//" + base64.b64encode(hashlib.sha256(key).digest()).decode("ascii")


def pem() -> bytes:
    """The certificate after its pin in a comment; a comment alone when there is none to give."""
    try:
        path = Settings.from_env().tls_cert
        if not path:
            return _NONE
        certificate = x509.load_pem_x509_certificate(Path(path).read_bytes())
    except OSError, ValueError, SettingsError:  # moved since the start: nothing to give now
        return _NONE
    if certificate.issuer != certificate.subject:
        return _NONE
    return f"# {pin(certificate)}\n".encode("ascii") + certificate.public_bytes(Encoding.PEM)
