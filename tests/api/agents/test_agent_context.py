"""What a run sends its model, kept small (ADR #537).

* the tools' definitions are lean — no derived titles, no null defaults, the docstring's first
  paragraph — and a field called `title` is still a field;
* the toolset shows the core, a loader for the deferred groups, and each group loaded after them,
  so the definitions sent before never move; a deferred tool called by name runs and is shown;
* old tool answers are cleared together, once they are worth a cache miss, and the newest stay;
* a run's tokens have a budget: told to finish past 80 %, ended at 100 %, never resumed; the tokens
  a provider served from its cache are recorded apart, and priced never under what its admin set.

The provider is a scripted stand-in: no network, no key spent.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from netcorenoc.api.agents import (
    agent_context,
    agent_openai,
    agent_view,
    mcp_schema,
    mcp_tools,
)
from netcorenoc.api.agents.agent_context import (
    CLEAR_AT_LEAST,
    DEFERRED,
    KEEP_RESULTS,
    LOAD_TOOLS,
    SMALL,
    Answers,
    Toolset,
)
from netcorenoc.api.app import openapi_document
from netcorenoc.engine.noc import agent_loop, agents, routine_guide
from netcorenoc.store import Store

import authutil

STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}
ROUTINES = DEFERRED["routines"][1]


@pytest.fixture(scope="module")
def catalogue() -> dict[str, mcp_tools.Tool]:
    return mcp_tools.build(openapi_document())


def _keys(node: Any) -> set[str]:
    """Every schema keyword in ``node``, a property's name not being one."""
    if isinstance(node, list):
        return set().union(*(_keys(v) for v in node)) if node else set()
    if not isinstance(node, dict):
        return set()
    out = set(node)
    for key, value in node.items():
        if key == "properties" and isinstance(value, dict):
            out |= set().union(*(_keys(v) for v in value.values())) if value else set()
        else:
            out |= _keys(value)
    return out


def test_a_definition_is_lean_and_a_field_called_title_stays(
    catalogue: dict[str, mcp_tools.Tool],
) -> None:
    for tool in catalogue.values():
        assert "title" not in _keys(tool.schema), tool.name
        assert '"default": null' not in json.dumps(tool.schema), tool.name
    assert "title" in catalogue["noc_update_case"].schema["properties"], "a field, not a keyword"
    situations = catalogue["list_situations"].description
    assert situations.startswith("Situations with") and "v0.22.0" not in situations
    deferred = {n for _why, names in DEFERRED.values() for n in names}
    assert deferred <= set(catalogue), "every deferred tool is one of the catalogue's"


def test_an_answer_says_what_a_model_uses_and_nothing_a_screen_alone_reads() -> None:
    """Found in the lab: how each pair of alarms was scored was three fifths of a situation, and
    pushed its case past what a model is sent."""
    alarm = {"id": 5, "port": "Ots0/0/0/0", "severity": "major", "held_by": None}
    pair = {"alarm_a": 5, "alarm_b": 9, "score": 5.4, "phi": [2.1, 1.5]}
    detail = {"id": 36, "alarms": [alarm], "links": [pair], "case": {"owner": None}}
    assert mcp_schema.facts("get_situation", detail) == {
        "id": 36,
        "alarms": [{"id": 5, "port": "Ots0/0/0/0", "severity": "major"}],
        "case": {"owner": None},  # nobody has it: that is news, a column with nothing in it is not
    }
    assert mcp_schema.facts("graph", {"links": [pair]}) == {"links": [pair]}, "cables, there"


def test_the_toolset_shows_the_core_then_each_group_loaded(
    catalogue: dict[str, mcp_tools.Tool],
) -> None:
    toolset = Toolset(dict(catalogue))
    first = [t.name for t in toolset.shown()]
    assert "noc_get_case" in first and LOAD_TOOLS in first
    assert not set(first) & set(ROUTINES), "deferred until asked for"
    loader = toolset.loader()
    assert loader is not None and "noc_routine_guide" in loader.description
    said, failed = toolset.load(["routines"])
    assert not failed and "noc_check_playbook" in said
    after = [t.name for t in toolset.shown()]
    assert after[: len(first)] == first, "what was sent before never moves: the cache holds"
    assert after[len(first) :] == list(ROUTINES)
    assert toolset.loader() == loader, "the loader reads the same for the whole run"
    assert toolset.load(["nothing"])[1] and toolset.load("routines")[1]

    called = Toolset(dict(catalogue))
    called.reveal("list_maintenance_windows")
    assert called.loaded == ["maintenance"]


def test_an_advisor_starts_with_the_organization_and_a_narrow_key_with_no_loader(
    catalogue: dict[str, mcp_tools.Tool],
) -> None:
    advisor = Toolset(dict(catalogue), preload=("organization",))
    shown = {t.name for t in advisor.shown()}
    assert "noc_list_agents" in shown
    loader = advisor.loader()
    assert loader is not None and "noc_list_agents" not in loader.description
    narrow = Toolset({n: catalogue[n] for n in ("noc_get_case", "noc_case_feed")})
    assert narrow.loader() is None and [t.name for t in narrow.shown()] == [
        "noc_get_case",
        "noc_case_feed",
    ]


def test_old_answers_are_cleared_together_once_worth_it() -> None:
    answers = Answers()
    big = CLEAR_AT_LEAST - 1000
    held = [{"content": "x" * big}, {"content": "short"}]
    held += [{"content": "y" * 1000} for _ in range(KEEP_RESULTS)]
    for i, h in enumerate(held):
        answers.add(h, f"tool{i}")
    assert answers.clear() == 0, "under the threshold: not worth a cache miss yet"
    assert held[0]["content"] == "x" * big
    newest = {"content": "ok"}
    answers.add(newest, "last")
    assert answers.clear() == big + 1000, "the two that left the newest five, together"
    assert held[0]["content"].startswith(f"[tool0's answer ({big} characters) was cleared")
    assert held[2]["content"].startswith("[tool2's answer (1000 characters) was cleared")
    assert len(held[0]["content"]) < SMALL, "a cleared answer is never cleared again"
    assert held[1]["content"] == "short", "too short to be worth clearing"
    assert all(h["content"] == "y" * 1000 for h in held[3:]) and newest["content"] == "ok"
    assert answers.clear() == 0


def test_a_cache_read_is_priced_never_under_what_its_admin_set() -> None:
    assert agents.cost_cents("x", 0, 0, cache_read=1_000_000, price=(2.0, 8.0)) == 200.0
    cheap = agents.cost_cents("x", 0, 0, cache_read=1_000_000, price=(2.0, 8.0), price_cached=0.5)
    assert cheap == 50.0
    published = agents.cost_cents("claude-opus-5-5", 0, 0, cache_read=1_000_000)
    assert published == pytest.approx(40.0), "Anthropic's read: a tenth of its input rate"


def test_a_run_budget_has_bounds_and_a_default() -> None:
    base = {"provider": "google", "model": "gemini-x", "secret_id": 1}
    config = agents.validate_config("openai", base)
    assert config["max_run_tokens"] == agents.MAX_RUN_TOKENS and "price_cached" not in config
    set_ = agents.validate_config("openai", {**base, "max_run_tokens": 50_000, "price_cached": 0.1})
    assert set_["max_run_tokens"] == 50_000 and set_["price_cached"] == 0.1
    for wrong in ({"max_run_tokens": 10}, {"max_run_tokens": "1e9"}, {"price_cached": -1}):
        with pytest.raises(agents.AgentError):
            agents.validate_config("openai", {**base, **wrong})
    claude = agents.validate_config("claude", {"secret_id": 1})
    assert claude["max_run_tokens"] == agents.MAX_RUN_TOKENS


class _Script:
    """A provider that answers from a script of (tool call or text, usage), recording each turn."""

    def __init__(self, turns: list[tuple[Any, dict[str, Any]]]) -> None:
        self.turns = turns
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, _provider: Any, _base: str, _key: str, payload: Any, **_: Any) -> Any:
        self.calls.append(json.loads(json.dumps(payload)))  # as sent, not as later changed
        act, usage = self.turns[min(len(self.calls), len(self.turns)) - 1]
        if isinstance(act, str):
            message: dict[str, Any] = {"role": "assistant", "content": act}
        else:
            name, arguments = act
            function = {"name": name, "arguments": json.dumps(arguments)}
            call = {"id": f"c{len(self.calls)}", "type": "function", "function": function}
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
        return {"choices": [{"message": message, "finish_reason": "stop"}], "usage": usage}


async def _run(store: Store, script: _Script, **config: Any) -> tuple[dict[str, Any], list[str]]:
    """Hire an `openai` agent on a local Ollama, wake it, run it on ``script``: its run and
    steps."""
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post(
            "/api/noc/secrets",
            json={
                "name": "ollama",
                "kind": "ai_ollama",
                "access_level": "view_only",
                "host": "127.0.0.1",
                "port": None,
                "monitor": False,
                "fields": {},
            },
        )
        sid = int(made.json()["id"])
        await admin.post(f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP})
        hired = await admin.post(
            "/api/noc/agents",
            json={
                "name": "Lean",
                "role": "engineer",
                "adapter": "openai",
                "adapter_config": {
                    "provider": "ollama",
                    "model": "llama3.1",
                    "secret_id": sid,
                    **config,
                },
            },
        )
        assert hired.status_code == 200, hired.text
        aid = int(hired.json()["agent"]["id"])
        assert (await admin.post(f"/api/noc/agents/{aid}/invoke", json={})).status_code == 200
    finally:
        await admin.aclose()
    runner = agent_openai.openai_runner(app, store, chat=script)
    running: dict[int, asyncio.Task[None]] = {}
    assert await agent_loop.start_ready(store, running, None, runner) == 1
    await asyncio.gather(*running.values())
    async with store.reading():
        run = (await store.noc_agent_runs(aid))[0]
        steps = await store.noc_agent_run_steps(int(run["id"]))
    return run, [str(s["name"]) for s in steps]


def _usage(prompt: int, cached: int = 0) -> dict[str, Any]:
    return {
        "prompt_tokens": prompt,
        "completion_tokens": 100,
        "prompt_tokens_details": {"cached_tokens": cached},
    }


async def test_a_run_is_told_to_finish_then_stopped_and_its_cache_reads_kept(
    store: Store,
) -> None:
    me: tuple[str, dict[str, Any]] = ("noc_me", {})
    script = _Script([(me, _usage(9000, 6000)), (me, _usage(8000, 7000)), (me, _usage(4000))])
    run, steps = await _run(store, script, max_run_tokens=20_000)
    assert len(script.calls) == 3, "the fourth turn is past the budget: never asked"
    note = script.calls[2]["messages"][-1]
    assert note["role"] == "user" and "Finish now" in note["content"], "past 80 %: told"
    assert all("Finish now" not in str(m.get("content")) for m in script.calls[1]["messages"])
    assert run["status"] == "failed" and "past its budget for one run" in run["error"]
    assert run["input_tokens"] == 21_000 and run["cached_tokens"] == 13_000
    assert steps.count("budget") == 1


async def test_a_group_is_loaded_and_old_answers_cleared(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Two guides reach the threshold and one does not, however long the guide grows.
    size = len(json.dumps(routine_guide.guide()))
    monkeypatch.setattr(agent_context, "CLEAR_AT_LEAST", size * 3 // 2)
    load = (LOAD_TOOLS, {"groups": ["routines"]})
    guide: tuple[str, dict[str, Any]] = ("noc_routine_guide", {})
    me: tuple[str, dict[str, Any]] = ("noc_me", {})
    turns: list[tuple[Any, dict[str, Any]]] = [(load, _usage(100))]
    turns += [(guide, _usage(100))] * 3 + [(me, _usage(100))] * 5 + [("Done.", _usage(100))]
    script = _Script(turns)
    run, steps = await _run(store, script)
    assert run["status"] == "succeeded", run["error"]
    before = [t["function"]["name"] for t in script.calls[0]["tools"]]
    after = [t["function"]["name"] for t in script.calls[1]["tools"]]
    assert after[: len(before)] == before and after[len(before) :] == list(ROUTINES)
    last = script.calls[-1]["messages"]
    answers = [m["content"] for m in last if m["role"] == "tool"]
    assert len(answers) == 9
    # Before the ninth turn the two oldest guides left the newest five and reached the threshold
    # together; the third left after, alone under it, and waits for the next cut.
    assert all("was cleared" in a for a in answers[1:3]), answers[1:3]
    assert "was cleared" not in answers[3]
    assert all("was cleared" not in a for a in answers[4:]), "the newest five stay whole"
    assert steps.count("cleared") == 1, "cleared once, together"
    assert steps.count(LOAD_TOOLS) == 1


async def test_a_refused_tool_call_is_counted_beside_the_run(store: Store) -> None:
    """ADR #564: a run that succeeded can still have been told no, and its page says so."""
    script = _Script(
        [
            (("noc_me", {}), _usage(10)),
            (("noc_case_feed", {"sid": 999_999}), _usage(10)),
            ("Nothing to do.", _usage(10)),
        ]
    )
    run, steps = await _run(store, script)
    assert run["status"] == "succeeded" and {"noc_me", "noc_case_feed"} <= set(steps)
    assert run["tool_calls"] == 2 and run["tool_refused"] == 1
    assert agent_view.run_view(run)["tool_refused"] == 1
