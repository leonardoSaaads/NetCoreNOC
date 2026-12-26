"""Every kind of destination, and what one's settings must be (ADR #580).

The console draws its form from :func:`describe`, and :func:`clean_config` and
:func:`clean_secrets` check what comes back with the same fields, so the two cannot disagree and a
new adapter needs neither changed.
"""

from __future__ import annotations

import secrets as entropy
from collections.abc import Mapping
from typing import Any

from netcorenoc.engine.integrations import pagerduty, slack, telegram, webhook
from netcorenoc.engine.integrations.model import EVENTS, IntegrationError, Kind

__all__ = ["KINDS", "binding", "clean_config", "clean_secrets", "describe", "new_ref"]

KINDS: dict[str, Kind] = {
    k.id: k for k in (telegram.KIND, slack.KIND, pagerduty.KIND, webhook.KIND)
}


def describe() -> dict[str, Any]:
    return {
        "kinds": [kind.describe() for kind in KINDS.values()],
        "events": [{"id": e, "label": words} for e, words in _shown()],
    }


def _shown() -> list[tuple[str, str]]:
    """The events in the order a case lives them, as a person reads a list."""
    order = ("opened", "late", "people", "raised", "moved", "resolved")
    return [(e, EVENTS[e]) for e in order]


def _values(kind: Kind, given: Mapping[str, str], *, secret: bool) -> dict[str, str]:
    """The fields of one half, each present, bounded, printable, and among its choices."""
    fields = {f.name: f for f in kind.fields if f.secret is secret}
    if unknown := set(given) - set(fields):
        raise IntegrationError(f"{kind.label} has no field {sorted(unknown)[0][:40]}")
    out: dict[str, str] = {}
    for name, field in fields.items():
        value = given.get(name, "").strip()
        if not value and field.choices:
            value = field.choices[0][0]
        if not value:
            raise IntegrationError(f"{field.label} is missing")
        if len(value) > field.max_len or not value.isprintable():
            raise IntegrationError(f"{field.label} is not valid")
        if field.choices and value not in {v for v, _ in field.choices}:
            raise IntegrationError(f"{field.label} is not one of its choices")
        out[name] = value
    return out


def clean_config(kind: Kind, config: Mapping[str, str]) -> dict[str, str]:
    """What is not a secret, as it is stored."""
    plain = _values(kind, config, secret=False)
    kind.clean(plain, {})
    return plain


def clean_secrets(kind: Kind, secrets: Mapping[str, str]) -> dict[str, str]:
    """The secrets, as they are sealed."""
    hidden = _values(kind, secrets, secret=True)
    kind.clean({}, hidden)
    return hidden


def binding(ref: str, kind: str) -> str:
    """What a destination's secret is sealed for: that destination, and no other."""
    return f"integration:{ref}:{kind}"


def new_ref() -> str:
    return "int_" + entropy.token_hex(8)
