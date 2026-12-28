"""The plugins NetCoreNOC ships: documents like any other, reviewed with its code (ADR #579).

A customer's copy is official while its document says what the shipped one says; the first change
makes it theirs, and its screen says so. ``starter.yaml`` is what "Create your own" opens with.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import Manifest

__all__ = ["is_official", "shipped", "starter"]

_HERE = Path(__file__).with_name("official")
#: In the order a person is offered them.
_ORDER = (
    "telegram",
    "slack",
    "jira",
    "servicenow",
    "tmf621",
    "pagerduty",
    "netbox",
    "webhook",
    "rest-api",
    "mcp-server",
)


@lru_cache(maxsize=1)
def shipped() -> dict[str, tuple[str, Manifest]]:
    """Each shipped document by its id: its text, and what it is."""
    out = {}
    for name in _ORDER:
        text = (_HERE / f"{name}.yaml").read_text("utf-8")
        out[name] = (text, parse(text))
    return out


def starter() -> str:
    return (_HERE / "starter.yaml").read_text("utf-8")


def is_official(manifest: Manifest) -> bool:
    """Whether it says exactly what the shipped document of its id says."""
    known = shipped().get(manifest.id)
    return known is not None and known[1].digest == manifest.digest
