"""What the API answers about a customer's plugins (ADRs #579, #581).

A secret is a name here: which ones are set, never what they hold. What a document does is read from
the document (`engine/plugins/trust.py`), and "official" is worked out from its text, so neither can
be claimed by it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.plugins import live, model, official, settings, template, trust
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import Field, Manifest

__all__ = [
    "catalogue",
    "described",
    "detail",
    "reached",
    "summary",
    "tools_digest",
    "vocabulary",
]


def _field(field: Field) -> dict[str, Any]:
    """One field as the screen draws it."""
    return {
        "name": field.name,
        "label": field.label,
        "type": field.type,
        "secret": field.secret,
        "required": field.required,
        "placeholder": field.placeholder,
        "help": field.help,
        "link": None if field.link is None else {"label": field.link[0], "url": field.link[1]},
        "choices": [{"value": v, "label": words} for v, words in field.choices.items()],
        "generated": field.generated,
        "shown_if": dict(field.shown_if),
    }


def described(manifest: Manifest) -> dict[str, Any]:
    """What a document is and draws, before anybody filled it."""
    return {
        "plugin": manifest.id,
        "name": manifest.name,
        "about": manifest.about,
        "document_version": manifest.version,
        "places": list(manifest.places),
        "official": official.is_official(manifest),
        "fields": [_field(f) for f in manifest.fields.values()],
        "defaults": settings.complete(manifest, {}),
        "finds": sorted(manifest.find),
        "stocks": manifest.inventory is not None,
        "facts": trust.facts(manifest),
        "tries": manifest.test is not None or manifest.mcp is not None,
    }


def catalogue() -> list[dict[str, Any]]:
    """The plugins NetCoreNOC ships, to choose from."""
    return [
        {
            "plugin": m.id,
            "name": m.name,
            "about": m.about,
            "places": list(m.places),
            "document_version": m.version,
        }
        for _text, m in official.shipped().values()
    ]


def summary(row: Mapping[str, Any], waiting: int) -> dict[str, Any]:
    manifest = parse(str(row["document"]))
    return {
        "id": row["id"],
        "place": row["place"],
        "handle": row["handle"],
        "name": row["name"],
        "plugin": manifest.id,
        "about": manifest.about,
        "official": official.is_official(manifest),
        "state": trust.state(row),
        "error": row["error"],
        "error_at": row["error_at"],
        "next_at": row["next_at"],
        "used_at": row["used_at"],
        "waiting": waiting,
        "released": len(row["released"]),
    }


def tools_digest(tools: Mapping[str, Mapping[str, Any]]) -> str:
    """The name of a set of MCP tools: what a person who trusts them saw."""
    lines = [f"{name}={tool['digest']}" for name, tool in sorted(tools.items())]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def reached(manifest: Manifest, config: Mapping[str, Any], held: Mapping[str, str]) -> list[str]:
    """The hosts it sends to with these settings."""
    return trust.hosts(manifest, settings.complete(manifest, config) | dict(held))


def _secrets(row: Mapping[str, Any]) -> tuple[dict[str, str], str | None]:
    """Its secrets, for their names and the hosts they hold; or why they do not open."""
    try:
        return live.secrets_of(row), None
    except VaultError:
        return {}, "Its secrets do not open with the keys in use: type them again."


def _shipped(manifest: Manifest) -> str | None:
    """The version NetCoreNOC ships under this document's id, when that one says something else:
    a newer one to take, or the one this was made from to go back to."""
    known = official.shipped().get(manifest.id)
    return None if known is None or official.is_official(manifest) else known[1].version


def detail(
    row: Mapping[str, Any],
    waiting: int,
    may: Mapping[str, bool],
    deliveries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """One plugin, whole. ``may`` is what this caller may do to it."""
    manifest = parse(str(row["document"]))
    held, closed = _secrets(row)
    config = settings.complete(manifest, row["config"])
    offers = trust.offers(manifest, row["tools"])
    return {
        **described(manifest),
        **summary(row, waiting),
        "document": row["document"],
        "config": config,
        "secrets": sorted(set(held) & set(manifest.fields)),
        "secrets_error": closed,
        "missing": settings.missing(manifest, row["config"], set(held)),
        "hosts": reached(manifest, row["config"], held),
        "offers": offers,
        "released": [o["name"] for o in offers if o["name"] in row["released"]],
        "shipped": _shipped(manifest),
        "editors": row["editors"],
        "inside": row["inside"],
        "version": row["version"],
        "trusted_at": row["trusted_at"],
        "trusted_by": row["trusted_by"],
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"],
        "may": dict(may),
        "vocabulary": vocabulary(),
        "deliveries": [dict(d) for d in deliveries],
        "stock": row["stock"],
    }


def vocabulary() -> dict[str, Any]:
    """The words a document may use, for the editor's reference."""
    return {
        "events": [{"name": k, "about": v} for k, v in model.EVENTS.items()],
        "values": [{"name": k, "about": v} for k, v in model.VALUES.items()],
        "filters": [{"name": k, "about": v} for k, v in template.FILTER_WORDS.items()],
        "field_types": [{"name": k, "about": v} for k, v in model.FIELD_TYPES.items()],
        "files": [{"name": k, "about": v} for k, v in model.FILE_WORDS.items()],
        "inventory": [
            {"name": f"{part}.{k}", "about": about}
            for part, known in model.INVENTORY.items()
            for k, (_must, about) in known.items()
        ],
        "places": [{"name": k, "about": v} for k, v in model.PLACES.items()],
    }
