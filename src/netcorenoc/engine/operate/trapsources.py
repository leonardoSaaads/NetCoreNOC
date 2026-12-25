"""Availability's check on where traps come from (ADR #546).

When the devices' addresses were rewritten on the way in (SNAT), every trap arrives from an address
of the platform's own (`crosscutting/process/hostnet.py`): all devices become one element, their
alarms one fingerprint, and correlation groups what it should keep apart. Nothing in a trap says so,
so it is checked here, once a minute, against the elements heard from in the last hour.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Sequence
from typing import Any

from netcorenoc.crosscutting.process.hostnet import Network
from netcorenoc.engine.operate.availdb import check

__all__ = ["WINDOW_S", "check_sources"]

#: How far back the elements heard from are looked at.
WINDOW_S = 3600.0
_FIX = (
    "Keep the devices' addresses on the way in — externalTrafficPolicy: Local with a load "
    "balancer that preserves them (MetalLB, a cloud NLB with client IP preservation), or Docker's "
    "published port without its userland proxy — or send the traps through a broker proxy, which "
    "records each device's address before any NAT (docs/troubleshoot.md)."
)


def check_sources(
    sources: Sequence[dict[str, Any]], platform: Sequence[tuple[Network, str]]
) -> dict[str, Any]:
    """``sources``: rows of ``ip`` and ``broker`` heard from in the window."""
    label = "Trap sources"
    if not platform:
        return check("sources", "off", label, "Not checked: not in a container or a pod.")
    found: list[str] = []
    for row in sources:
        try:
            address = ipaddress.ip_address(str(row["ip"]))
        except ValueError:
            continue
        why = next(
            (w for net, w in platform if address.version == net.version and address in net), None
        )
        if why is not None:
            found.append(f"{address} ({why}, broker {row.get('broker') or '?'})")
    if not found:
        heard = f"{len(sources)} element(s) heard from in the last hour"
        return check("sources", "ok", label, f"{heard}; none from the platform's own addresses.")
    shown = ", ".join(found[:3]) + (f" and {len(found) - 3} more" if len(found) > 3 else "")
    return check(
        "sources",
        "warn",
        label,
        f"Traps arrive from {shown}: an address of the platform itself, not a device's. The "
        "devices' source addresses were rewritten (SNAT), so every device looks like one and its "
        f"alarms are grouped as one. {_FIX}",
        count=len(found),
    )
