"""What an admin sets on an AI agent, checked before it is stored (ADRs #465, #467, #519).

Pure: the fields as sent and the agent as it is in, the fields to store out — or a 400 naming the
field. Role and icon from their fixed lists; the adapter's configuration validated for that adapter
(a webhook is never multicast nor link-local, ADR #531); a heartbeat off or between a minute and a
day; an advisor that takes no cases (#519); and an escalation delay of 0 back to the handbook's.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException

from netcorenoc.engine.noc import agents

__all__ = ["checked"]


def _refusal(exc: agents.AgentError) -> HTTPException:
    """The HTTP answer for what the agents engine refused."""
    return HTTPException(status_code=exc.status, detail=str(exc))


def checked(fields: dict[str, Any], current: dict[str, Any] | None) -> dict[str, Any]:
    """Check what is being set, against the agent as it is: role, icon, adapter."""
    out = dict(fields)
    if "role" in out and out["role"] not in agents.ROLES:
        raise HTTPException(400, f"role: one of {', '.join(agents.ROLES)}")
    if "icon" in out and out["icon"] not in agents.ICONS:
        raise HTTPException(400, f"icon: one of {', '.join(agents.ICONS)}")
    if "adapter" in out or "adapter_config" in out:
        adapter = out.get("adapter") or (current or {}).get("adapter", "")
        given = out.get("adapter_config")
        config = (
            given if given is not None else json.loads((current or {}).get("adapter_config", "{}"))
        )
        try:
            out["adapter_config"] = json.dumps(
                agents.validate_config(adapter, config), sort_keys=True
            )
        except agents.AgentError as exc:
            raise _refusal(exc) from exc
    if out.get("heartbeat_s") and not 60 <= out["heartbeat_s"] <= 86400:
        raise HTTPException(400, "heartbeat_s: 0 (off) or 60 to 86400 seconds")
    try:
        agents.check_advisor(out, current)  # ADR #519
    except agents.AgentError as exc:
        raise _refusal(exc) from exc
    if out.get("escalate_after_s") == 0:
        out["escalate_after_s"] = None  # back to the handbook's per priority
    return out
