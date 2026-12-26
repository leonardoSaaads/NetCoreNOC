"""The lease an agent presents instead of a credential (ADRs #458, #567).

An agent never receives a password, a key or a community. It asks for a **lease** on one credential
and gets a short name — ``lease-k7m2q9xd4h`` — that stands for one row the appliance keeps: which
credential, which agent, until when. Whatever acts on the device for the agent (`executor.py`)
looks the row up, opens the seal itself and keeps the secret on its side; the agent only ever holds
the name.

**A name, not a signed token** (ADR #567). A language model carries the lease from one call to the
next by writing it out again, and small models garbled the ~400 characters a JWS takes. Its
signature proved nothing the row does not: every use already read the row.

Why each property is there:

* **Bound to the agent**: a use also needs that agent's own bearer token, so a lease copied out of
  its context is useless to anyone else — which is what lets the name be short.
* **Unguessable all the same**: 50 random bits, and the store keeps only their SHA-256.
* **Short-lived**: 15 minutes by default, one hour at most.
* **Bound to one credential as it was**: changing the credential — a new password, a new host — or
  switching agent access off ends its leases in the same commit.
* **Forgiving to read** (Crockford's base 32): no letter that reads as a digit; case, spaces, the
  prefix and quotes around it do not matter.
"""

from __future__ import annotations

import hashlib
import secrets

__all__ = [
    "DEFAULT_TTL_S",
    "MAX_LEASE_CHARS",
    "MAX_TTL_S",
    "MIN_TTL_S",
    "PREFIX",
    "digest",
    "new",
    "read",
]

DEFAULT_TTL_S = 900
MIN_TTL_S = 60
MAX_TTL_S = 3600
PREFIX = "lease-"
#: What a caller may send: the name, with room for the quotes or the sentence around it.
MAX_LEASE_CHARS = 64
#: Crockford's base 32: the digits and the lower-case letters without i, l, o and u.
_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
_CHARS = 10
_READ_AS = str.maketrans({"o": "0", "i": "1", "l": "1", "-": None, " ": None})


def new() -> str:
    """A new lease's name. Shown to the agent once; the store keeps its digest."""
    return PREFIX + "".join(secrets.choice(_ALPHABET) for _ in range(_CHARS))


def read(text: str) -> str | None:
    """The lease ``text`` names, written the one way :func:`new` writes it; None when it is not a
    lease's name at all."""
    name = text.strip().strip("\"'`<>").strip().lower().removeprefix(PREFIX).translate(_READ_AS)
    if len(name) != _CHARS or not set(name) <= set(_ALPHABET):
        return None
    return PREFIX + name


def digest(name: str) -> str:
    """What the store keeps of a lease."""
    return hashlib.sha256(name.encode("ascii")).hexdigest()
