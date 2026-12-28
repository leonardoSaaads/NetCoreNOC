"""Opening what a broker reads its devices with (ADR #612).

A broker's access is sealed by the same box as the NOC's credentials, under a binding of its own: it
begins with ``broker``, which no binding of the vault does, so a value copied from one table to the
other opens in neither. This is the one place that says what the binding holds.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from netcorenoc.crosscutting.sealing import secretbox

__all__ = ["binding", "opened", "sealed"]


def binding(row: Mapping[str, Any]) -> str:
    """What the secret is valid for: this broker, this address and port, this way of signing in."""
    return json.dumps(
        {
            "broker": int(row["broker_id"]),
            "host": row["host"],
            "kind": row["kind"],
            "port": int(row["port"]),
            "ref": row["ref"],
            "v": row["protocol_version"],
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def sealed(row: Mapping[str, Any], fields: Mapping[str, str]) -> str:
    return secretbox.current().seal(binding(row), dict(fields))


def opened(row: Mapping[str, Any]) -> dict[str, str]:
    """The secret of a stored access. Raises ``VaultError`` when it was changed or moved."""
    return secretbox.current().open(binding(row), str(row["sealed"]))
