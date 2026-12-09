"""What a run sends its model, kept small (ADR #537).

Every turn of a run sends the model everything again: its prompt, the definition of every tool it
may call, and the conversation so far. Measured on the lab's Gemini agent before this: a prefix of
10 593 tokens — the NOC's rules and fifty tool definitions — sent with each of 8 to 14 turns, so a
run read 60 000 to 340 000 tokens, three in four of them that prefix again. What both in-process
adapters do about it, here once:

* **A toolset, not every tool.** The tools a case needs are shown from the first turn; the work
  most runs never do — writing a routine, the organization, the NOC at large, maintenance windows
  (`DEFERRED`) — is a group the model loads with `noc_load_tools`, and it is shown from
  the next turn on: tool search, after Anthropic's and OpenAI's deferred tools. A tool of a group
  not loaded that the model calls anyway is run — its key may call it — and its group loaded.
* **Old answers cleared** (observation masking): the newest `KEEP_RESULTS` tool results stay whole;
  older ones, once together they reach `CLEAR_AT_LEAST` characters, are replaced at once by a line
  naming the tool — one cut, so the provider's prompt cache is broken once, not each turn.
* **A budget per run**, after Paperclip's: past `WARN_AT` of the agent's `max_run_tokens` the model
  is told to finish; at the limit the run ends, failed, saying so, and is not resumed.

The prefix stays the same from turn to turn and from run to run — the prompt, then the tools in a
fixed order, then the groups loaded, in the order they were — so a provider's prompt cache can
serve it; what it served is recorded per run (`cached_tokens`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from netcorenoc.api.agents.mcp_tools import Tool
from netcorenoc.engine.noc import agents
from netcorenoc.engine.noc.agent_loop import Outcome

__all__ = [
    "CLEAR_AT_LEAST",
    "DEFERRED",
    "KEEP_RESULTS",
    "LOAD_TOOLS",
    "WARN_AT",
    "Answers",
    "Toolset",
    "Usage",
    "budget_note",
]

LOAD_TOOLS = "noc_load_tools"
#: The tool results that always stay whole: the newest five (the best of the pruning windows
#: measured in "Less Context, Better Agents", 2026).
KEEP_RESULTS = 5
#: How much older results must add up to before they are cleared, in characters: enough that the
#: one turn the provider's cache misses after it is worth it.
CLEAR_AT_LEAST = 12_000
#: A result this short is kept: clearing it would save nothing.
SMALL = 600
#: The share of a run's token budget at which the model is told to finish.
WARN_AT = 0.8
CLEARED = (
    "[{name}'s answer ({size} characters) was cleared to keep this run small: call {name} again "
    "if you need it.]"
)


#: ADR #537: the tools an agent the appliance runs is shown only once it asks for their group
#: (`noc_load_tools`) — work most runs never do, so their definitions
#: are not sent with every turn of every run. Each group: what it is for, and its tools.
DEFERRED: dict[str, tuple[str, tuple[str, ...]]] = {
    "routines": (
        "write, check or improve a routine",
        (
            "noc_routine_guide",
            "noc_check_playbook",
            "noc_create_playbook",
            "noc_update_playbook",
            "noc_get_playbook_version",
        ),
    ),
    "organization": (
        "the NOC's agents and their runs: who to delegate to, wake, pause or resume",
        (
            "noc_list_agents",
            "noc_get_agent",
            "noc_invoke_agent",
            "noc_pause_agent",
            "noc_resume_agent",
            "noc_get_run",
        ),
    ),
    "overview": (
        "the NOC and the network at large: its clocks, every situation, broker and customer",
        ("noc_overview", "noc_case_kpis", "list_situations", "list_brokers", "noc_list_customers"),
    ),
    "maintenance": (
        "maintenance windows: list them, plan one",
        ("list_maintenance_windows", "create_maintenance_window"),
    ),
}


@dataclass
class Usage:
    """A run's tokens as the provider reported them, and what they cost (ADR #472): uncached
    input, cache writes and cache reads apart, because each is priced apart. ``price_cached`` is
    what its admin set for a cache read (ADR #537); unset, a read costs what any input does."""

    model: str
    price: tuple[float, float] | None = None
    price_cached: float | None = None
    fresh: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0

    @property
    def input(self) -> int:
        return self.fresh + self.cache_write + self.cache_read

    @property
    def total(self) -> int:
        """What the run's budget counts: every token in and out (ADR #537)."""
        return self.input + self.output

    def cents(self) -> float:
        return agents.cost_cents(
            self.model,
            self.fresh,
            self.output,
            cache_write=self.cache_write,
            cache_read=self.cache_read,
            price=self.price,
            price_cached=self.price_cached,
        )

    def outcome(self, status: str, **said: Any) -> Outcome:
        return Outcome(
            status,
            input_tokens=self.input,
            output_tokens=self.output,
            cost_cents=self.cents(),
            cached_tokens=self.cache_read,
            **said,
        )

    def over_budget(self, agent: Mapping[str, Any]) -> bool:
        budget = int(agent["budget_month_cents"])
        return bool(budget) and float(agent["spent_cents"]) + self.cents() >= budget


@dataclass
class Toolset:
    """The tools a run's model is shown: those of no deferred group, then each group loaded."""

    allowed: dict[str, Tool]
    preload: tuple[str, ...] = ()
    loaded: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.loaded = [g for g in self.preload if g in self.offered()]

    def _members(self, group: str) -> list[str]:
        return [n for n in DEFERRED[group][1] if n in self.allowed]

    def offered(self) -> dict[str, list[str]]:
        """Each deferred group with at least one tool the run's key may call."""
        return {g: names for g in DEFERRED if (names := self._members(g))}

    def group_of(self, name: str) -> str | None:
        return next((g for g, (_why, names) in DEFERRED.items() if name in names), None)

    def loader(self) -> Tool | None:
        """`noc_load_tools`, while a group is left to load — described the same for the whole run,
        so loading a group adds definitions and changes none."""
        left = {g: n for g, n in self.offered().items() if g not in self.preload}
        if not left:
            return None
        groups = "; ".join(f"`{g}` — {DEFERRED[g][0]}: {', '.join(n)}" for g, n in left.items())
        return Tool(
            LOAD_TOOLS,
            "LOCAL",
            "",
            "Load a group of tools",
            read_only=True,
            idempotent=True,
            description=(
                "Load more tools, by group; you may call them from your next turn. Groups: "
                f"{groups}."
            ),
            schema={
                "type": "object",
                "properties": {
                    "groups": {"type": "array", "items": {"type": "string", "enum": list(left)}}
                },
                "required": ["groups"],
                "additionalProperties": False,
            },
        )

    def deferred_note(self) -> str:
        """The system prompt's line naming the groups left to load (seen live: a small model that
        was shown only the loader never loaded the group a person had asked it to use)."""
        left = {g: n for g, n in self.offered().items() if g not in self.preload}
        if not left:
            return ""
        groups = "; ".join(f"{g}: {', '.join(n)}" for g, n in left.items())
        return (
            f"Tools you load when you need them, by group, with `{LOAD_TOOLS}` — the turn before "
            f"you call them: {groups}."
        )

    def shown(self) -> list[Tool]:
        """What the model is shown this turn: the core in the catalogue's order, the loader, and
        each group loaded since, in the order it was — earlier definitions never move."""
        deferred = {n for _why, names in DEFERRED.values() for n in names}
        out = [t for n, t in self.allowed.items() if n not in deferred]
        loader = self.loader()
        if loader is not None:
            out.append(loader)
        for group in self.loaded:
            out += [self.allowed[n] for n in self._members(group)]
        return out

    def load(self, groups: Any) -> tuple[str, bool]:
        """`noc_load_tools`'s answer, and whether it failed."""
        offered = self.offered()
        asked = [str(g) for g in groups] if isinstance(groups, list) else []
        unknown = [g for g in asked if g not in offered]
        if not asked or unknown:
            return f"groups: one or more of {', '.join(offered)}", True
        new = [g for g in asked if g not in self.loaded]
        self.loaded += new
        names = [n for g in asked for n in offered[g]]
        return f"Loaded: {', '.join(names)} — call them from your next turn.", False

    def reveal(self, name: str) -> None:
        """A deferred tool the model called by name: its group is shown from now on."""
        group = self.group_of(name)
        if group is not None and group not in self.loaded and group in self.offered():
            self.loaded.append(group)


class Answers:
    """The tool results a run has sent its model, oldest first, to clear the old ones."""

    def __init__(self) -> None:
        self._held: list[tuple[dict[str, Any], str]] = []

    def add(self, holder: dict[str, Any], name: str) -> None:
        """``holder["content"]`` is the result text sent for tool ``name``."""
        self._held.append((holder, name))

    def clear(self) -> int:
        """Clear every result but the newest `KEEP_RESULTS`, once they reach `CLEAR_AT_LEAST`
        characters; how many characters were cleared (0: none)."""
        due = [
            (holder, name)
            for holder, name in self._held[:-KEEP_RESULTS]
            if isinstance(holder.get("content"), str) and len(holder["content"]) > SMALL
        ]
        size = sum(len(holder["content"]) for holder, _name in due)
        if size < CLEAR_AT_LEAST:
            return 0
        for holder, name in due:
            holder["content"] = CLEARED.format(name=name, size=len(holder["content"]))
        return size


def budget_note(used: int, limit: int) -> str:
    """What a model is told past `WARN_AT` of its run's budget."""
    return (
        f"This run has used {used} of its {limit} tokens. Finish now: post what you found on the "
        "case's feed, leave the case as it should be, and end your turn."
    )
