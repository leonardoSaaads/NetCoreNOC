"""Routing a case to an agent, and the climb up the chain (ADR #467).

The acts, once each, for every caller — the API (a person or an agent assigns or escalates), the
agent loop (routing a queued case, escalating one that was not concluded in time):

* **assign** routes a case to an agent and, if it wakes on assignment, queues it a run about the
  case. Routing is not taking: the take clock runs until the agent takes the case, as it would for
  a person;
* **escalate** sends the case to the next agent up — the first manager in the chain who can still
  work, at the next tier (the handbook's "With NOC Tier 2…4") — and past the top to the NOC team:
  a case the agent had taken goes back to the queue for the people, a new cycle (`escalated`);
* **route** picks the agent for a queued case: the one with the fewest live cases — an entry
  agent, or one at the case's tier when it had climbed (ADR #481).

**The tiers are filters** (ADR #523). The lowest tier takes a case first, except a critical one: a
minor or major case starts at Tier 1, a critical one at Tier 2. A case climbs one tier at a time —
when its agent escalates it or its time runs out — and never past its priority's ceiling: a minor
case stops at Tier 2, a major one at Tier 3; Tier 4 is for critical cases alone. Past the ceiling,
or with nobody at the next tier, it is the NOC team's.

Each act posts an `internal` event to the case feed. The caller holds the lock and commits; nothing
here commits or audits (as `case_ops`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import case_ops
from netcorenoc.engine.noc.agents import WORKING
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.noc.cases import CaseError, priority_of

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = [
    "CEILING_TIER",
    "START_TIER",
    "WORKING",
    "anyone_ready",
    "assign",
    "escalate",
    "next_up",
    "not_served",
    "pick_entry",
    "serves",
    "tier_label",
    "tiers_for",
    "with_people",
]

#: ADR #523: the tier a new case starts at, by its priority. The lowest tier takes cases first;
#: a critical case starts at Tier 2.
START_TIER: dict[str, int] = {"minor": 1, "major": 1, "critical": 2}
#: ...and the highest it may climb to. A minor case stops at Tier 2, a major one at Tier 3; Tier 4
#: works critical cases alone — a backbone, an intercontinental cable. Past it: the NOC team.
CEILING_TIER: dict[str, int] = {"minor": 2, "major": 3, "critical": 4}


def tiers_for(priority: str | None) -> tuple[int, int]:
    """``(start, ceiling)`` for a case's priority (anything but critical or major is minor)."""
    level = priority_of(priority)
    return START_TIER[level], CEILING_TIER[level]


def _tier(agent: Mapping[str, Any]) -> int:
    return int(agent.get("tier") or 1)


def _least_loaded(
    agents_: list[Mapping[str, Any]], loads: Mapping[int, int] | None
) -> Mapping[str, Any]:
    return min(agents_, key=lambda a: ((loads or {}).get(int(a["id"]), 0), int(a["id"])))


def _chain(
    everyone: Mapping[int, Mapping[str, Any]], holder: Mapping[str, Any] | None
) -> list[Mapping[str, Any]]:
    """The managers above ``holder``, nearest first (a forest: no loops, ADR #465)."""
    out: list[Mapping[str, Any]] = []
    boss = None if holder is None else holder.get("reports_to")
    while boss is not None and (manager := everyone.get(int(boss))) is not None:
        if any(int(m["id"]) == int(manager["id"]) for m in out):
            break  # never loop, whatever a row says
        out.append(manager)
        boss = manager.get("reports_to")
    return out


def serves(agent: Mapping[str, Any], case: Mapping[str, Any]) -> bool:
    """ADR #515: an agent hired for some customers works their cases and no other's — so none with
    an element of a customer it does not serve in it (ADR #586); one hired for every customer
    (``customers`` NULL) works any."""
    allowed, theirs = agent.get("customers"), case.get("customers") or ()
    return allowed is None or (bool(theirs) and set(theirs) <= set(allowed))


def not_served(agent: Mapping[str, Any], case: Mapping[str, Any]) -> str | None:
    """Why ``agent`` may not work ``case`` — its customer is not one it serves — or None. One
    sentence for every way a case reaches an agent: routed, assigned, woken on it (ADR #531)."""
    if serves(agent, case):
        return None
    whose = case.get("customer_name")
    cases_ = f"{whose}'s cases" if whose else "every customer in this case"
    return f"{agent['name']} does not serve {cases_}"


def next_up(
    everyone: Mapping[int, Mapping[str, Any]],
    case: Mapping[str, Any],
    loads: Mapping[int, int] | None = None,
) -> tuple[Mapping[str, Any] | None, list[Mapping[str, Any]]]:
    """Where an escalation takes ``case`` (ADR #523), without acting: the agent at the **next tier
    up** that works and serves its customer — its holder's manager when the chain reaches that
    tier, else the least loaded there — never past the priority's ceiling; None for the NOC team.
    And the advisors in the holder's chain it passes on the way, who are asked to advise (#519).

    A case nobody's agent holds (a person took it, or it is the team's) has no chain to climb: it
    is the NOC team's, as before."""
    holder = None if case.get("agent_id") is None else everyone.get(int(case["agent_id"]))
    if holder is None:
        return None, []
    _start, ceiling = tiers_for(case.get("priority"))
    level = max(int(case.get("tier") or 1), _tier(holder))
    chain = _chain(everyone, holder)
    able = [
        a
        for a in everyone.values()
        if a["status"] in WORKING
        and serves(a, case)
        and not a.get("advises")
        and int(a["id"]) != int(holder["id"])
        and level < _tier(a) <= ceiling
    ]
    target: Mapping[str, Any] | None = None
    if able:
        nearest = min(_tier(a) for a in able)
        at_tier = [a for a in able if _tier(a) == nearest]
        in_chain = [m for m in chain if any(int(m["id"]) == int(a["id"]) for a in at_tier)]
        target = in_chain[0] if in_chain else _least_loaded(at_tier, loads)
    reach = _tier(target) if target is not None else 4
    advisors = [
        m
        for m in chain
        if m.get("advises") and m["status"] in WORKING and serves(m, case) and _tier(m) <= reach
    ]
    return target, advisors


def climbs_to(everyone: Mapping[int, Mapping[str, Any]], case: Mapping[str, Any]) -> dict[str, Any]:
    """Where an escalation would take the case now (`escalate`, without acting): the agent at the
    next tier within its priority's ceiling, else the NOC team — and the advisors it passes, who
    are asked to advise (ADR #519, #523)."""
    target, advisors = next_up(everyone, case)
    names = [str(m["name"]) for m in advisors]
    if target is None:
        return {"to": "the NOC team", "advisors": names}
    return {"to": f"{target['name']} (Tier {target['tier']})", "advisors": names}


def sid_of(case: Mapping[str, Any]) -> int:
    return int(case["situation_id"])


async def assign(
    store: Store,
    case: Mapping[str, Any],
    agent: Mapping[str, Any],
    actor: Actor,
    now: float,
    *,
    trigger: str = "assignment",
    tier: int | None = None,
    escalated: bool = False,
    note: str = "",
) -> None:
    """Route ``case`` to ``agent``; wake it if it wakes on assignment."""
    sid = int(case["situation_id"])
    if str(case["status"]) in ("resolved", "closed"):
        raise CaseError("a resolved case is not routed")
    if why := not_served(agent, case):
        raise CaseError(why)
    if agent["status"] not in WORKING:
        raise CaseError(f"{agent['name']} is {agent['status']}: it takes no cases now")
    if agent.get("advises"):
        raise CaseError(f"{agent['name']} advises: it takes no case (ADR #519)")
    level = max(int(case.get("tier") or 1), int(tier or agent["tier"]))
    await store.noc_case_assign(sid, int(agent["id"]), now, tier=level, escalated=escalated)
    verb = "Escalated" if escalated else "Assigned"
    text = f"{verb} to {agent['name']} — With NOC Tier {level}. {note}".strip()
    await case_ops.event(store, sid, text, now, actor)
    if agent["wake_on_assignment"] and agent["adapter"] != "external":
        await store.noc_wake(int(agent["id"]), trigger, sid, actor.ref, now)


async def with_people(
    store: Store, case: Mapping[str, Any], actor: Actor, now: float, *, why: str
) -> None:
    """Past the agents: the case is the NOC team's. One an agent had taken goes back to the queue
    for a person to take (a new cycle, `escalated`); one still queued stays where it is."""
    sid = int(case["situation_id"])
    if str(case["status"]) == "working" and str(case.get("owner_kind")) == "agent":
        await store.noc_cycle_left(sid, now)
        await store.noc_case_enqueue(sid, "escalated", now)
    await store.noc_case_assign(sid, None, now, escalated=True, with_people=True)
    await case_ops.event(store, sid, f"Escalated to the NOC team: {why}", now, actor)


async def escalate(
    store: Store,
    case: Mapping[str, Any],
    everyone: Mapping[int, Mapping[str, Any]],
    actor: Actor,
    now: float,
    *,
    why: str,
    loads: Mapping[int, int] | None = None,
) -> str:
    """Up one tier (ADR #523): to the agent at the next tier within the priority's ceiling, else
    to the NOC team. The advisors passed are asked to advise. Returns who has the case now."""
    target, advisors = next_up(everyone, case, loads)
    for advisor in advisors:
        # ADR #519: an advisor is told, never given the case — it climbs on past it.
        if advisor["adapter"] != "external":
            await store.noc_wake(int(advisor["id"]), "escalation", sid_of(case), actor.ref, now)
        await case_ops.event(
            store, sid_of(case), f"{advisor['name']} was asked to advise: {why}", now, actor
        )
    if target is not None:
        await assign(
            store,
            case,
            target,
            actor,
            now,
            trigger="escalation",
            tier=_tier(target),
            escalated=True,
            note=why,
        )
        return str(target["name"])
    holder = None if case.get("agent_id") is None else everyone.get(int(case["agent_id"]))
    _start, ceiling = tiers_for(case.get("priority"))
    if holder is not None and max(int(case.get("tier") or 1), _tier(holder)) >= ceiling:
        level = priority_of(case.get("priority"))
        why = f"{why} — a {level} case climbs no higher than Tier {ceiling}"
    await with_people(store, case, actor, now, why=why)
    return "the NOC team"


def pick_entry(
    everyone: Mapping[int, Mapping[str, Any]],
    loads: Mapping[int, int],
    tier: int = 1,
    case: Mapping[str, Any] | None = None,
    *,
    priority: str | None = None,
) -> Mapping[str, Any] | None:
    """The agent a queued case is routed to, or None (ADR #523): the least loaded (the lowest id on
    a tie) **at the lowest tier** its priority starts at — an entry agent, Tier 1 for a minor or
    major case; for a critical one, Tier 2 and up, an entry agent first, else whoever works there,
    and with nobody working above Tier 1, the entry agent (ADR #533: a critical case is never left
    in the queue while an agent could take it). A case that had climbed (ADR #481: back from the
    customer) goes to an agent at its tier first. Never above the priority's ceiling. ADR #515:
    only one that serves the customers in ``case`` — any, without one: the quick "is anyone at all
    ready?" before the cases are read."""
    start, ceiling = tiers_for(priority)
    team = [
        a
        for a in everyone.values()
        if (case is None or serves(a, case))
        and not a.get("advises")  # ADR #519
        and a["status"] in WORKING
        and _tier(a) <= ceiling
    ]
    if tier > start:
        at_tier = [a for a in team if _tier(a) == min(tier, ceiling)]
        if at_tier:
            return _least_loaded(at_tier, loads)
    ready = [a for a in team if a["entry"] and _tier(a) >= start]
    if not ready and start > 1:
        ready = [a for a in team if _tier(a) >= start]  # the critical desk: Tier 2 and up
    if not ready and start > 1:
        ready = [a for a in team if a["entry"]]  # ADR #533: no critical desk — the entry point
    if not ready:
        return None
    lowest = min(_tier(a) for a in ready)
    return _least_loaded([a for a in ready if _tier(a) == lowest], loads)


def anyone_ready(everyone: Mapping[int, Mapping[str, Any]], loads: Mapping[int, int]) -> bool:
    """Whether any agent could take a queued case of some priority — the loop's quick check."""
    return any(pick_entry(everyone, loads, priority=level) is not None for level in START_TIER)


def tier_label(tier: int | None, with_team: bool) -> str:
    """The handbook's Working status for a case's level."""
    return "With the NOC team" if with_team else f"With NOC Tier {tier or 1}"
