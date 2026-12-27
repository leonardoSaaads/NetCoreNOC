"""An agent that advises (ADR #519): it reads, posts and mentions — it never takes or works a case.

A NOC's Tier 2 supervisor helps its Tier 1 without doing Tier 1's work: it reads the case, its
alarms and its feed, and answers on the feed — what to verify, what the provider's words do not
prove, when to escalate — naming the agent that owns the case. Taking the case, writing the
customer update, setting it pending, resolving it, emailing, delegating or escalating it, leasing
a credential, running a command on a device and using a customer's plugin are the owner's, and are
refused to an advisor here, at the perimeter: through MCP, through the appliance's own loop or
straight over HTTP, the same sentence. The tools that would be refused are not offered to it either
(`hidden`).

Routing never gives an advisor a case (`engine/noc/routing.py`): it is never an entry agent, a
case is never assigned to it, and an escalation climbs past it — waking it to advise.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException

from netcorenoc.crosscutting.identity import auth
from netcorenoc.store import Store

__all__ = ["REFUSED", "hidden", "refuse"]

#: What works a case, or a device: the owner's, never an advisor's.
REFUSED: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/api/noc/cases/{sid}"),
        ("POST", "/api/noc/cases/{sid}/open"),
        ("POST", "/api/noc/cases/{sid}/take"),
        ("POST", "/api/noc/cases/{sid}/release"),
        ("POST", "/api/noc/cases/{sid}/status"),
        ("POST", "/api/noc/cases/{sid}/resolve"),
        ("POST", "/api/noc/cases/{sid}/customer-update"),
        ("POST", "/api/noc/cases/{sid}/email"),
        ("POST", "/api/noc/cases/{sid}/assign"),
        ("POST", "/api/noc/cases/{sid}/escalate"),
        ("POST", "/api/noc/cases/{sid}/plugins"),
        ("POST", "/api/noc/secrets/{secret_id}/lease"),
        ("POST", "/api/noc/exec"),
    }
)


def hidden(tool_method: str, tool_path: str, agent: Mapping[str, Any] | None) -> bool:
    """Is this tool kept from ``agent`` because it advises?"""
    return bool(agent and agent.get("advises")) and (tool_method, tool_path) in REFUSED


async def refuse(store: Store, principal: auth.Principal) -> None:
    """403 when ``principal`` is an advising agent's token; nothing for anyone else."""
    if not principal.is_token or principal.token_id is None:
        return
    async with store.reading():
        agent = await store.noc_agent_by_token(principal.token_id)
    if agent is not None and agent.get("advises"):
        raise HTTPException(
            status_code=403,
            detail=f"{agent['name']} advises: it reads the case and answers on its feed, and "
            "never takes or works a case itself (ADR #519)",
        )
