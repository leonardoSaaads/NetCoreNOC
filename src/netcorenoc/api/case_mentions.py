"""What a mention on a case's feed does (ADR #518).

As in Salesforce's Chatter, typing ``@`` in a case's feed names a person or an agent:

* **an agent** is woken about the case — a run of its own (`mention`), whose first message points
  it at the feed — when it works and serves the case's customer (ADR #515); a mentioned agent that
  is paused, serves other customers or comes over MCP on its own (`external`, never woken) is not
  woken, and the answer says why;
* **a person** finds the mention under the bell until they read it — never themselves.

It runs inside the post's write transaction: the post, its notifications and its wake-ups are one
commit. An id that names nobody is refused before anything is written. A reader who may not be
shown who people are (a viewer, ADR #402) mentions the NOC's agents only, each offered to them as
"NOC agent" and its title — never a person's name (`candidates`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException

from netcorenoc.crosscutting import shaping
from netcorenoc.engine.noc import agents, feed, routing
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.store import Store

__all__ = ["candidates", "check", "deliver", "line"]


def line(row: Mapping[str, Any], role: str | None) -> str:
    """A mention under the bell, for its reader: who mentioned them only when they may be shown
    people (ADR #402), and the case's title with its addresses masked when they may not see them."""
    who = row["actor"] if shaping.sees_people(role) else "The NOC"
    title = str(row["text"])
    if not shaping.sees_raw_addresses(role):
        title = feed.mask_addresses(title)
    return f"{who} mentioned you on case #{row['situation_id']} — {title}"


async def candidates(
    store: Store, case: Mapping[str, Any], role: str | None
) -> list[dict[str, Any]]:
    """Who the composer offers after ``@``: the agents that serve this case's customer, then —
    for a reader who may be shown people — every enabled person."""
    named = shaping.sees_people(role)
    owner = case.get("agent_id")
    serving = [
        a
        for a in await store.noc_agents()
        if a["status"] in agents.WORKING and routing.serves(a, case.get("customer_id"))
    ]
    # The agent working the case first: a viewer, shown every agent as "NOC agent", picks it with
    # the first match — the lab's customer reached the advisor instead (ADR #518).
    serving.sort(key=lambda a: (owner is None or int(a["id"]) != int(owner), -int(a["tier"])))
    out = [
        {
            "kind": "agent",
            "id": int(a["id"]),
            "name": a["name"] if named else "NOC agent",
            "title": (
                "working this case · " if owner is not None and int(a["id"]) == int(owner) else ""
            )
            + ("advises · " if a.get("advises") else "")
            + str(a.get("title") or f"Tier {a['tier']}"),
        }
        for a in serving
    ]
    if named:
        out += [
            {"kind": "user", "id": int(p["id"]), "name": p["username"], "title": p["role"]}
            for p in await store.noc_people()
        ]
    return out


async def check(store: Store, text: str, role: str | None) -> list[tuple[str, int, str]]:
    """The mentions in ``text``, or a 400 naming one that names nobody — or a person, from a
    reader who may not be shown people."""
    found = feed.mentions(text)
    if not found:
        return []
    if any(kind == "user" for kind, _i, _l in found) and not shaping.sees_people(role):
        raise HTTPException(status_code=403, detail="you may mention the NOC's agents only")
    people = {int(p["id"]) for p in await store.noc_people()}
    working = {int(a["id"]) for a in await store.noc_agents()}
    for kind, ident, label in found:
        if ident not in (people if kind == "user" else working):
            raise HTTPException(status_code=400, detail=f"@{label}: no such {kind}")
    return found


async def deliver(
    store: Store,
    case: Mapping[str, Any],
    post_id: int,
    found: list[tuple[str, int, str]],
    actor: Actor,
    now: float,
    *,
    visibility: str,
) -> dict[str, list[Any]]:
    """Notify the people and wake the agents ``found`` names; what was done, and what was not."""
    sid = int(case["situation_id"])
    title = str(case.get("title") or f"case #{sid}")
    out: dict[str, list[Any]] = {"notified": [], "woken": [], "not_woken": []}
    everyone = {int(a["id"]): a for a in await store.noc_agents()} if found else {}
    for kind, ident, label in found:
        if kind == "user":
            if actor.ref == f"user:{ident}":
                continue
            await store.noc_notify(
                ident, situation_id=sid, post_id=post_id, actor=actor.name, text=title, now=now
            )
            out["notified"].append(ident)
            continue
        agent = everyone[ident]
        if visibility == "specified":
            out["not_woken"].append(
                {"id": ident, "why": f"a Specified post is not {label}'s to read"}
            )
        elif agent["status"] not in agents.WORKING:
            out["not_woken"].append({"id": ident, "why": f"{label} is {agent['status']}"})
        elif not routing.serves(agent, case.get("customer_id")):
            out["not_woken"].append({"id": ident, "why": f"{label} does not serve this customer"})
        elif agent["adapter"] == "external":
            out["not_woken"].append({"id": ident, "why": f"{label} comes over MCP on its own"})
        elif agent.get("token_id") is not None and actor.ref == f"token:{agent['token_id']}":
            continue  # an agent naming itself
        else:
            await store.noc_wake(ident, "mention", sid, actor.ref, now)
            out["woken"].append(ident)
    return out
