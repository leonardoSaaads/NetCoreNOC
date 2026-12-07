"""Autonomy as the console reads it: one broker's state, and every broker's at a glance (ADR #514).

Split from `autonomy.py` at the 400-line guard when autonomy became each broker's own: that module
acts, this one only reads — a broker's grades, its agreement and who decides there, and for the top
bar whether autonomy acts in any broker and where it stopped itself.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.operate.autonomy import Settings

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.engine.operate.engine import Engine
    from netcorenoc.store import Store

__all__ = ["overall", "status"]


async def status(engine: Engine, broker_id: int = 1) -> dict[str, Any]:
    """A broker's autonomy (ADR #514): what its page shows."""
    settings = Settings.from_row(await engine.store.autonomy_setting(broker_id))
    verdicts = await engine.store.recent_verdicts(settings.window, broker_id)
    agreed = verdicts.count("agreed")
    decider = engine.lanes.of(broker_id).decider_ref
    return {
        "broker_id": broker_id,
        "active": bool(settings.enabled),
        "grades": list(settings.enabled),
        "suspended": settings.suspended,
        "set_by": settings.set_by,
        "reason": settings.reason,
        "decider": decider,
        "model_decider": not decider.startswith("additive"),
        "agreement": {
            "judged": len(verdicts),
            "agreed": agreed,
            "rate": agreed / len(verdicts) if verdicts else None,
            "floor": settings.agreement_floor,
            "window": settings.window,
            "min_judged": settings.min_judged,
        },
    }


async def overall(store: Store, visible: Collection[int] | None = None) -> dict[str, Any]:
    """What every screen's top bar shows: acting in any broker, which grades, and the brokers
    where it stopped itself — one setting row per broker, no situation named (ADR #514).

    ``visible`` is the brokers the reader sees (None: every one). A person limited to some
    customers is told about their brokers alone — another network's name, and whether autonomy
    acts there, are not theirs."""
    brokers = []
    for row in await store.brokers():
        if visible is not None and int(row["id"]) not in visible:
            continue
        settings = Settings.from_row(await store.autonomy_setting(int(row["id"])))
        brokers.append(
            {
                "id": int(row["id"]),
                "name": row["name"],
                "active": bool(settings.enabled),
                "grades": list(settings.enabled),
                "suspended": settings.suspended,
                "reason": settings.reason if settings.suspended else "",
            }
        )
    return {
        "active": any(b["active"] for b in brokers),
        "grades": sorted({g for b in brokers for g in b["grades"]}),
        "suspended": any(b["suspended"] for b in brokers),
        "brokers": brokers,
    }
