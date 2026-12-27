"""What a person typed in the screen a document draws, checked against it (ADR #579).

Two halves are kept apart from the first line: what is no secret is stored as it is and shown
again; a secret is sealed for this plugin of this customer (:func:`binding`) and never comes back.
A sentence here names the field, never its value. Pure.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Mapping
from typing import Any

from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.plugins import template
from netcorenoc.engine.plugins.model import Field, Manifest

__all__ = ["SettingError", "binding", "clean", "complete", "image", "missing"]

_HOST = re.compile(
    r"(?:[A-Za-z0-9_](?:[A-Za-z0-9_.-]{0,252})|\[[0-9A-Fa-f:]{2,39}\])(?::[0-9]{1,5})?"
)
_IMAGE = re.compile(r"data:(image/(?:png|jpeg|gif|webp));base64,([A-Za-z0-9+/=]+)")
#: How each kind of picture begins, so that a file is what its name says.
_MAGIC = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
    "image/gif": b"GIF8",
    "image/webp": b"RIFF",
}
MAX_IMAGE = 300 * 1024
_LONGEST = {"text": 1000, "long": 8000, "url": 1000, "host": 260, "number": 30}


class SettingError(ValueError):
    """A value a field cannot take; ``field`` is its name, for the screen to point at."""

    def __init__(self, field: str, text: str) -> None:
        super().__init__(text)
        self.field = field


def binding(customer_id: int, ref: str) -> str:
    """What a plugin's secrets are sealed for: this plugin, of this customer. A row given another
    customer's number, or another plugin's seal, no longer opens."""
    return f"plugin:{customer_id}:{ref}"


def image(value: str) -> tuple[str, bytes]:
    """A stored picture's type and bytes."""
    found = _IMAGE.fullmatch(value)
    if found is None:
        raise ValueError("not a picture")
    return found.group(1), base64.b64decode(found.group(2))


def _image(field: Field, value: str) -> str:
    try:
        kind, raw = image(value)
    except ValueError, binascii.Error:
        raise SettingError(field.name, f"{field.label}: a PNG, JPEG, GIF or WebP file") from None
    if len(raw) > MAX_IMAGE:
        raise SettingError(field.name, f"{field.label}: at most {MAX_IMAGE // 1024} KB")
    if not raw.startswith(_MAGIC[kind]):
        raise SettingError(field.name, f"{field.label}: the file is not the picture it says")
    return value


def _number(field: Field, value: Any) -> int | float:
    text = template.written(value).strip()
    if not re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,6})?", text):
        raise SettingError(field.name, f"{field.label}: a number")
    return float(text) if "." in text else int(text)


def _one(field: Field, value: Any) -> Any:
    """One field's value as it is kept."""
    if field.type == "switch":
        if not isinstance(value, bool):
            raise SettingError(field.name, f"{field.label}: on or off")
        return value
    if field.type == "many":
        if not isinstance(value, list) or not {str(v) for v in value} <= set(field.choices):
            raise SettingError(field.name, f"{field.label}: from its list")
        return [v for v in field.choices if v in value]
    if field.type == "number":
        return _number(field, value)
    if not isinstance(value, str):
        raise SettingError(field.name, f"{field.label}: a text")
    if field.type == "image":
        return _image(field, value)
    said = value.strip()
    if len(said) > _LONGEST.get(field.type, 1000):
        raise SettingError(field.name, f"{field.label}: too long")
    if not said.replace("\n", "").replace("\t", "").isprintable() or (
        field.type != "long" and "\n" in said
    ):
        raise SettingError(field.name, f"{field.label}: it holds a character that does not print")
    if field.type == "one" and said not in field.choices:
        raise SettingError(field.name, f"{field.label}: from its list")
    if field.type == "url" and not outbound.well_formed(said):
        raise SettingError(field.name, f"{field.label}: an address, as in https://example.com/in")
    if field.type == "host" and not _HOST.fullmatch(said):
        raise SettingError(field.name, f"{field.label}: a host, as in api.example.com")
    return said


def clean(manifest: Manifest, given: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """``(settings, secrets)`` from what was given; an empty value is one not given."""
    unknown = sorted(set(given) - set(manifest.fields))
    if unknown:
        raise SettingError(unknown[0], f"there is no field {unknown[0][:40]!r}")
    plain: dict[str, Any] = {}
    secret: dict[str, str] = {}
    for name, value in given.items():
        if value is None or value == "":
            continue
        field = manifest.fields[name]
        (secret if field.secret else plain)[name] = _one(field, value)
    return plain, secret


def complete(manifest: Manifest, config: Mapping[str, Any]) -> dict[str, Any]:
    """The settings with every field in them: what was not given is its default, or empty."""
    empty: dict[str, Any] = {"switch": False, "many": []}
    out: dict[str, Any] = {}
    for name, field in manifest.fields.items():
        if field.secret:
            continue
        value = config.get(name, field.default)
        out[name] = empty.get(field.type, "") if value is None else value
    return out


def missing(manifest: Manifest, config: Mapping[str, Any], secrets: set[str]) -> list[str]:
    """The fields that must be filled before it can work, by label; one the screen does not show
    is not asked for."""
    values = complete(manifest, config)
    return [
        field.label
        for name, field in manifest.fields.items()
        if field.required
        and (name not in secrets if field.secret else values[name] in ("", []))
        and template.holds(field.shown_if, values)
    ]
