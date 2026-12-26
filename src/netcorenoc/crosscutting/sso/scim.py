"""SCIM 2.0's shapes: what a provider sends, what it is answered (ADR #572; RFC 7643, RFC 7644).

Pure: JSON in, values out. The two clients that matter do not agree on how to say one thing, and
both are right by the RFC, so both are read:

* *deactivate a person* — Microsoft Entra: ``{"op": "Replace", "path": "active", "value":
  "False"}``, the boolean as text and the verb capitalised; Okta: ``{"op": "replace", "value":
  {"active": false}}``, no path at all;
* *remove a member* — ``members[value eq "7"]``, or ``members`` with the values in a list.

**An attribute this appliance does not keep is ignored, not refused** (RFC 7644 §3.3): an identity
team maps what its directory has, and a refused title would stop the deactivation beside it. An
operation or a filter it cannot *understand* is refused, because guessing there changes people.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from netcorenoc.crosscutting.mailing import mail
from netcorenoc.crosscutting.sso.oidc import usable_name

__all__ = [
    "GROUP",
    "MAX_RESULTS",
    "USER",
    "GroupData",
    "ScimError",
    "UserData",
    "error_body",
    "group_from",
    "group_resource",
    "listing",
    "parse_filter",
    "patched_group",
    "patched_user",
    "project",
    "user_from",
    "user_resource",
]

USER = "urn:ietf:params:scim:schemas:core:2.0:User"
GROUP = "urn:ietf:params:scim:schemas:core:2.0:Group"
_MESSAGES = "urn:ietf:params:scim:api:messages:2.0:"
MAX_RESULTS = 200
MAX_OPERATIONS = 1000
_ATTRIBUTE = r"[A-Za-z][\w$-]*"
_PATH = re.compile(rf"^({_ATTRIBUTE})(?:\[(.+)\])?(?:\.({_ATTRIBUTE}))?$")
_TERM = re.compile(
    rf"\s*({_ATTRIBUTE}(?:\[[^\]]*\])?(?:\.{_ATTRIBUTE})?)\s+(\w+)\s+"
    r'("(?:[^"\\]|\\.)*"|true|false|-?\d+)\s*',
    re.IGNORECASE,
)


class ScimError(Exception):
    """A refusal, in the RFC's terms."""

    def __init__(self, status: int, detail: str, scim_type: str | None = None) -> None:
        super().__init__(detail)
        self.status, self.detail, self.scim_type = status, detail, scim_type


def error_body(error: ScimError) -> dict[str, Any]:
    body = {
        "schemas": [_MESSAGES + "Error"],
        "status": str(error.status),
        "detail": error.detail,
    }
    return {**body, "scimType": error.scim_type} if error.scim_type else body


def _bad(detail: str, scim_type: str = "invalidValue") -> ScimError:
    return ScimError(400, detail, scim_type)


@dataclass(frozen=True)
class UserData:
    username: str
    external_id: str | None = None
    name: str | None = None
    email: str | None = None
    active: bool = True


@dataclass(frozen=True)
class GroupData:
    name: str
    external_id: str | None = None
    members: frozenset[int] = frozenset()


# -- reading values ------------------------------------------------------------------------------


def _fold(body: Any) -> dict[str, Any]:
    """An object with its attribute names in lower case: SCIM's do not differ by case."""
    if not isinstance(body, dict):
        raise _bad("the body is not a JSON object", "invalidSyntax")
    return {str(key).lower(): value for key, value in body.items()}


def _text(value: Any, what: str, limit: int) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > limit or not value.isprintable():
        raise _bad(f"{what} is one line of at most {limit} characters")
    return value.strip() or None


def _truth(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    raise _bad("active is true or false")


def _username(value: Any) -> str:
    if not isinstance(value, str) or not usable_name(value):
        raise _bad("userName is 1 to 120 characters with no spaces")
    return value


def _email(value: Any) -> str | None:
    """The primary address of `emails`, or the first; one that is no address is no address."""
    entries = value if isinstance(value, list) else [value]
    folded = [_fold(e) if isinstance(e, dict) else {"value": e} for e in entries]
    folded.sort(key=lambda e: e.get("primary") not in (True, "True", "true"))
    for entry in folded:
        given = entry.get("value")
        if isinstance(given, str) and mail.valid_address(given):
            return given
    return None


def _name(body: dict[str, Any]) -> str | None:
    """`displayName`, else what `name` spells."""
    if shown := _text(body.get("displayname"), "displayName", 200):
        return shown[:80]
    parts = _fold(body.get("name") or {})
    spelled = parts.get("formatted") or " ".join(
        str(parts[k]) for k in ("givenname", "familyname") if parts.get(k)
    )
    return (_text(spelled, "name", 200) or "")[:80] or None


def _member_ids(value: Any) -> Iterator[int]:
    """The members named; one that is no identifier of ours names nobody."""
    for entry in value if isinstance(value, list) else [value]:
        given = _fold(entry).get("value") if isinstance(entry, dict) else entry
        text = str(given or "")
        if text.isascii() and text.isdigit() and len(text) < 10:
            yield int(text)


def user_from(body: Any, *, active: bool = True) -> UserData:
    """A whole user (POST, PUT). ``active`` is what it is when the client does not say."""
    given = _fold(body)
    return UserData(
        username=_username(given.get("username")),
        external_id=_text(given.get("externalid"), "externalId", 255),
        name=_name(given),
        email=_email(given.get("emails") or []),
        active=active if given.get("active") is None else _truth(given["active"]),
    )


def group_from(body: Any) -> GroupData:
    given = _fold(body)
    return GroupData(
        name=_group_name(given.get("displayname")),
        external_id=_text(given.get("externalid"), "externalId", 255),
        members=frozenset(_member_ids(given.get("members") or [])),
    )


def _group_name(value: Any) -> str:
    name = _text(value, "displayName", 256)
    if name is None:
        raise _bad("displayName is missing")
    return name


# -- PATCH -----------------------------------------------------------------------------------------


def _path(text: str) -> tuple[str, str | None, str | None]:
    """``(attribute, filter, sub-attribute)`` of a path, its schema's prefix removed."""
    for schema in (USER, GROUP):
        if text.lower().startswith(schema.lower() + ":"):
            text = text[len(schema) + 1 :]
    if text.lower().startswith("urn:"):  # another schema's: an extension not kept here
        return "", None, None
    matched = _PATH.match(text.strip())
    if matched is None:
        raise _bad(f"the path {text[:80]!r} is not understood", "invalidPath")
    attribute, condition, sub = matched.groups()
    return attribute.lower(), condition, sub.lower() if sub else None


def _changes(body: Any) -> Iterator[tuple[str, str, str | None, str | None, Any]]:
    """``(op, attribute, filter, sub-attribute, value)``, an operation without a path split into
    one for each attribute of its value."""
    operations = _fold(body).get("operations")
    if not isinstance(operations, list) or not 0 < len(operations) <= MAX_OPERATIONS:
        raise _bad(f"Operations is a list of 1 to {MAX_OPERATIONS}", "invalidSyntax")
    for operation in map(_fold, operations):
        verb, path = str(operation.get("op", "")).lower(), operation.get("path")
        if verb not in ("add", "replace", "remove"):
            raise _bad("op is add, replace or remove", "invalidSyntax")
        value = operation.get("value")
        if path:
            yield (verb, *_path(str(path)), value)
        elif verb == "remove":
            raise _bad("remove needs a path", "noTarget")
        elif not isinstance(value, dict):
            raise _bad("an operation without a path has an object for its value", "invalidSyntax")
        else:
            for key, part in value.items():
                yield (verb, *_path(str(key)), part)


def patched_user(user: UserData, body: Any) -> UserData:
    """``user`` after a PATCH — all of it, or an error and none of it."""
    for verb, attribute, _condition, sub, value in _changes(body):
        if verb == "remove":
            value = None
        if attribute == "username":
            user = replace(user, username=_username(value))
        elif attribute == "externalid":
            user = replace(user, external_id=_text(value, "externalId", 255))
        elif attribute == "active" and verb != "remove":
            user = replace(user, active=_truth(value))
        elif attribute == "displayname":
            user = replace(user, name=(_text(value, "displayName", 200) or "")[:80] or None)
        elif attribute == "name" and sub == "formatted" and value:
            user = replace(user, name=_name({"name": {"formatted": value}}))
        elif attribute == "emails" and sub in (None, "value"):
            user = replace(user, email=_email(value) if value else None)
    return user


def patched_group(group: GroupData, body: Any) -> GroupData:
    """``group`` after a PATCH — all of it, or an error and none of it."""
    for verb, attribute, condition, _sub, value in _changes(body):
        if attribute == "displayname":
            group = replace(group, name=_group_name(value))
        elif attribute == "externalid":
            given = None if verb == "remove" else _text(value, "externalId", 255)
            group = replace(group, external_id=given)
        elif attribute == "members":
            group = replace(group, members=_patched_members(group.members, verb, condition, value))
    return group


def _patched_members(
    members: frozenset[int], verb: str, condition: str | None, value: Any
) -> frozenset[int]:
    if condition is not None:
        named = frozenset(_member_ids([v for a, v in parse_filter(condition) if a == "value"]))
        if verb != "remove":
            raise _bad("only remove takes members by a filter", "invalidPath")
        return members - named
    named = frozenset(_member_ids(value if value is not None else []))
    if verb == "remove":
        return members - named if value else frozenset()
    return named if verb == "replace" else members | named


# -- reading a query -------------------------------------------------------------------------------


def parse_filter(text: str) -> list[tuple[str, Any]]:
    """``attribute eq value`` terms joined by ``and`` — all that provisioning asks."""
    terms: list[tuple[str, Any]] = []
    rest = text
    while True:
        matched = _TERM.match(rest)
        if matched is None or matched.group(2).lower() != "eq":
            raise _bad("a filter is attribute eq value, joined by and", "invalidFilter")
        name = re.sub(r"\[[^\]]*\]", "", matched.group(1)).lower()
        terms.append(
            (
                name,
                json.loads(
                    matched.group(3).lower() if matched.group(3)[0] != '"' else matched.group(3)
                ),
            )
        )
        rest = rest[matched.end() :]
        if not rest:
            return terms
        if not rest.lower().startswith("and ") or len(terms) >= 8:
            raise _bad("a filter is attribute eq value, joined by and", "invalidFilter")
        rest = rest[4:]


# -- writing resources ----------------------------------------------------------------------------


def _when(epoch: float) -> str:
    return (
        datetime.fromtimestamp(epoch, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def _meta(kind: str, row: dict[str, Any], base: str) -> dict[str, Any]:
    return {
        "resourceType": kind,
        "created": _when(row["created_at"]),
        "lastModified": _when(row["updated_at"]),
        "location": f"{base}/{kind}s/{row['id']}",
    }


def user_resource(
    person: dict[str, Any], groups: list[tuple[int, str, str | None]], base: str
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "schemas": [USER],
        "id": str(person["id"]),
        "externalId": person["external_id"],
        "userName": person["username"],
        "displayName": person["display_name"],
        "name": {"formatted": person["display_name"]} if person["display_name"] else None,
        "emails": [{"value": person["email"], "type": "work", "primary": True}]
        if person["email"]
        else None,
        "active": bool(person["active"]),
        "groups": [
            {"value": str(gid), "display": name, "$ref": f"{base}/Groups/{gid}"}
            for gid, name, _external in groups
        ],
        "meta": _meta("User", person, base),
    }
    return {key: value for key, value in out.items() if value is not None}


def group_resource(
    group: dict[str, Any], members: list[tuple[int, str]] | None, base: str
) -> dict[str, Any]:
    """``members`` is None when the client asked for the group without them."""
    out: dict[str, Any] = {
        "schemas": [GROUP],
        "id": str(group["id"]),
        "externalId": group["external_id"],
        "displayName": group["display_name"],
        "members": None
        if members is None
        else [
            {"value": str(uid), "display": name, "$ref": f"{base}/Users/{uid}"}
            for uid, name in members
        ],
        "meta": _meta("Group", group, base),
    }
    return {key: value for key, value in out.items() if value is not None}


def listing(resources: list[dict[str, Any]], total: int, start: int) -> dict[str, Any]:
    return {
        "schemas": [_MESSAGES + "ListResponse"],
        "totalResults": total,
        "startIndex": start,
        "itemsPerPage": len(resources),
        "Resources": resources,
    }


def project(resource: dict[str, Any], only: str, without: str) -> dict[str, Any]:
    """``attributes`` and ``excludedAttributes`` (RFC 7644 §3.9), by top-level name; `id` and
    `schemas` are always there."""

    def names(text: str) -> set[str]:
        return {part.strip().split(":")[-1].split(".")[0].lower() for part in text.split(",")}

    always = {"id", "schemas"}
    if only:
        wanted = names(only) | always
        return {k: v for k, v in resource.items() if k.lower() in wanted}
    if without:
        unwanted = names(without) - always
        return {k: v for k, v in resource.items() if k.lower() not in unwanted}
    return resource
