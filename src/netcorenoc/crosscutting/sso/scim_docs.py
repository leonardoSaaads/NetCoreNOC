"""What this appliance tells a SCIM client about itself (ADR #572; RFC 7643 §5-§7): which parts of
the protocol it speaks, and the attributes it keeps. Pure data."""

from __future__ import annotations

from typing import Any

from netcorenoc.crosscutting.sso.scim import GROUP, MAX_RESULTS, USER

__all__ = ["resource_types", "schemas", "service_provider"]

_CORE = "urn:ietf:params:scim:schemas:core:2.0:"


def service_provider(base: str) -> dict[str, Any]:
    return {
        "schemas": [_CORE + "ServiceProviderConfig"],
        "patch": {"supported": True},
        "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0},
        "filter": {"supported": True, "maxResults": MAX_RESULTS},
        "changePassword": {"supported": False},
        "sort": {"supported": False},
        "etag": {"supported": False},
        "authenticationSchemes": [
            {
                "type": "oauthbearertoken",
                "name": "Provisioning token",
                "description": "The token made in Administer, Settings, Single sign-on",
                "primary": True,
            }
        ],
        "meta": {
            "resourceType": "ServiceProviderConfig",
            "location": f"{base}/ServiceProviderConfig",
        },
    }


def resource_types(base: str) -> list[dict[str, Any]]:
    return [
        {
            "schemas": [_CORE + "ResourceType"],
            "id": kind,
            "name": kind,
            "endpoint": f"/{kind}s",
            "schema": schema,
            "meta": {"resourceType": "ResourceType", "location": f"{base}/ResourceTypes/{kind}"},
        }
        for kind, schema in (("User", USER), ("Group", GROUP))
    ]


def _attribute(name: str, kind: str = "string", **more: Any) -> dict[str, Any]:
    base = {
        "name": name,
        "type": kind,
        "multiValued": False,
        "required": False,
        "caseExact": False,
        "mutability": "readWrite",
        "returned": "default",
        "uniqueness": "none",
    }
    return {**base, **more}


def schemas(base: str) -> list[dict[str, Any]]:
    value = _attribute("value")
    display = _attribute("display", mutability="readOnly")
    kept = {
        USER: (
            "User",
            [
                _attribute("userName", required=True, uniqueness="server"),
                _attribute("externalId", caseExact=True),
                _attribute("displayName"),
                _attribute("name", "complex", subAttributes=[_attribute("formatted")]),
                _attribute(
                    "emails",
                    "complex",
                    multiValued=True,
                    subAttributes=[value, _attribute("type"), _attribute("primary", "boolean")],
                ),
                _attribute("active", "boolean"),
                _attribute(
                    "groups",
                    "complex",
                    multiValued=True,
                    mutability="readOnly",
                    subAttributes=[value, display],
                ),
            ],
        ),
        GROUP: (
            "Group",
            [
                _attribute("displayName", required=True, uniqueness="server"),
                _attribute("externalId", caseExact=True),
                _attribute("members", "complex", multiValued=True, subAttributes=[value, display]),
            ],
        ),
    }
    return [
        {
            "schemas": [_CORE + "Schema"],
            "id": urn,
            "name": name,
            "attributes": attributes,
            "meta": {"resourceType": "Schema", "location": f"{base}/Schemas/{urn}"},
        }
        for urn, (name, attributes) in kept.items()
    ]
