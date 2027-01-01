"""The `openai` adapter: the appliance runs an agent through any OpenAI-compatible API (ADR #471).

OpenAI, Google AI Studio (Gemini), xAI (Grok), Meta (the Llama API) and a local Ollama all serve
the Chat Completions API with function calling, each at its own base path (`providers.py`), so one
loop drives them: the system prompt and the first message as the `claude` adapter's
(`api/agents/agent_tools.py`), the MCP tools its key may call as functions, and the tool-calling
loop — ask, run each call **in process with the agent's own key**, answer with the results, until
the model answers in words, or the run runs out of turns, time or its token budget. What it is sent
each turn is kept small and the same from turn to turn (`api/agents/agent_context.py`, ADR #537).

The provider's key is a vault credential of its provider's kind, opened here and sent only to the
host it is bound to (`engine/noc/llm_http.py`: no redirects, TLS verified); every opening is an
audit row under the agent's token. Spend is priced at what its admin set per million tokens
(ADR #472) — the provider's contract is theirs to know — so its budget stops it as a Claude
agent's does; with no price set its tokens are counted and its spend is not.
"""

from __future__ import annotations

import contextlib
import json
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from typing import Any
from urllib.parse import urlsplit

from netcorenoc.api.agents.agent_context import WARN_AT, Answers, Toolset, Usage, budget_note
from netcorenoc.api.agents.agent_tools import (
    EMPTY_TURN,
    briefing,
    call_tool,
    first_message,
    open_keys,
    step,
    system_prompt,
    toolbox,
)
from netcorenoc.engine.noc import agents, llm_http, ollama_chat, providers
from netcorenoc.engine.noc.agent_loop import Outcome, Runner
from netcorenoc.engine.noc.llm_http import ProviderCallError
from netcorenoc.engine.noc.providers import Provider
from netcorenoc.store import Store

__all__ = ["openai_runner"]

#: One Chat Completions turn: (provider, base URL, key, payload, timeout) -> the answer.
Chat = Callable[..., Awaitable[dict[str, Any]]]


#: ADR #534, seen live on Gemini: a free-form object (`dict[str, Any]` — any nesting, no property
#: declared, a routine's `document`) is decoded against no shape and comes back garbled — keys
#: moved, values cut, or a `MALFORMED_FUNCTION` and an empty answer. Asked for as JSON text, the
#: model writes the whole document, and it is read back into the object its route takes.
AS_TEXT = "a JSON object, written as text"


def _free(schema: Any) -> bool:
    if isinstance(schema, dict) and "anyOf" in schema:
        # ADR #539: an optional one (`dict[str, Any] | None`), which FastAPI writes as `anyOf`
        # with no `default` — a routine's `document` once a draft may stand in for it, a `patch`.
        kinds = [k for k in schema["anyOf"] if k != {"type": "null"}]
        return len(kinds) == 1 and _free(kinds[0])
    return (
        isinstance(schema, dict)
        and schema.get("type") == "object"
        and schema.get("additionalProperties") is True
        and not schema.get("properties")
    )


def _parameters(schema: Mapping[str, Any]) -> dict[str, Any]:
    """A tool's input schema as a function's: each free-form object asked for as JSON text."""
    properties = {
        name: {"type": "string", "description": AS_TEXT} if _free(s) else s
        for name, s in schema.get("properties", {}).items()
    }
    return {**schema, "properties": properties}


def _objects(tool: Any, arguments: dict[str, Any]) -> dict[str, Any]:
    """Each free-form object's JSON text read back into the object; text that is not JSON is left
    as it is, and the route says what it expected."""
    properties = tool.schema.get("properties", {}) if tool is not None else {}
    for name, value in list(arguments.items()):
        if isinstance(value, str) and _free(properties.get(name)):
            with contextlib.suppress(ValueError):
                arguments[name] = json.loads(value)
    return arguments


def _functions(tools: Iterable[Any]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": (t.description or t.title)[:1024],
                "parameters": _parameters(t.schema),
            },
        }
        for t in tools
    ]


def _limit(provider: Provider, max_tokens: int) -> dict[str, int]:
    """OpenAI's newer models take `max_completion_tokens`; every other provider `max_tokens`."""
    return {"max_completion_tokens" if provider.id == "openai" else "max_tokens": max_tokens}


def _cached(usage: Mapping[str, Any]) -> int:
    """ADR #537: the prompt tokens a provider served from its cache — OpenAI's field, which Gemini's
    and xAI's compatible APIs fill too; 0 where none is reported (Ollama)."""
    details = usage.get("prompt_tokens_details")
    return int(details.get("cached_tokens") or 0) if isinstance(details, dict) else 0


def _finish(choice: Any) -> str:
    """` (finish_reason X)` for a step or an error, or nothing when the provider gave none."""
    reason = choice.get("finish_reason") if isinstance(choice, dict) else None
    return f" (finish_reason {str(reason)[:40]})" if reason else ""


def openai_runner(app: Any, store: Store, *, chat: Chat = llm_http.chat) -> Runner:
    """The runner the agent loop calls for an `openai` agent's run."""

    async def run_one(run: Mapping[str, Any], agent: Mapping[str, Any]) -> Outcome:
        config = json.loads(agent["adapter_config"])
        try:
            keys = await open_keys(store, agent, config, run, adapter="openai")
        except PermissionError as exc:
            return Outcome("failed", error=str(exc))
        headers, tools = await toolbox(app, keys.token, agent)
        toolset = Toolset(tools, preload=("organization",) if agent.get("advises") else ())
        answers = Answers()
        case = await briefing(store, run)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt(agent, toolset)},
            {
                "role": "user",
                "content": first_message(run, case, advises=bool(agent.get("advises"))),
            },
        ]
        model = str(config["model"])
        deadline = time.monotonic() + int(agent["run_timeout_s"])
        # ADR #472: priced at what its admin set per million tokens; unset, its tokens are counted
        # and it costs nothing. Cached prompt tokens are priced as any other: never under.
        used = Usage(
            model,
            (float(config.get("price_in", 0)), float(config.get("price_out", 0))),
            price_cached=config.get("price_cached"),
        )
        ended = used.outcome
        limit = int(config.get("max_run_tokens") or agents.MAX_RUN_TOKENS)
        warned = False

        nudged = False
        for _turn in range(int(config.get("max_turns", 20))):
            left = deadline - time.monotonic()
            if left <= 0:
                return ended("timed_out", error="past the agent's time limit")
            if used.over_budget(agent):
                return ended("failed", error="its monthly budget is spent")
            if used.total >= limit:  # ADR #537: a hard stop, never resumed
                return ended("failed", error=f"past its budget for one run: {used.total} tokens")
            if cleared := answers.clear():
                said = f"{cleared} characters of old tool answers cleared"
                await step(store, run, "text", "cleared", True, said)
            functions = _functions(toolset.shown())
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                **_limit(keys.provider, int(config.get("max_tokens", 16000))),
            }
            if functions:
                payload |= {"tools": functions, "tool_choice": "auto"}
            if keys.provider.ollama:
                # ADR #487: the context window, which only Ollama's own API takes.
                payload["num_ctx"] = int(config.get("num_ctx") or ollama_chat.DEFAULT_NUM_CTX)
            try:
                answer = await chat(
                    keys.provider, keys.base_url, keys.api_key, payload, timeout=left
                )
            except ProviderCallError as exc:
                if time.monotonic() >= deadline:  # The agent's limit cut it, not the provider.
                    return ended("timed_out", error="past the agent's time limit")
                # ADR #478: a local Ollama at 127.0.0.1, called from a container, says why.
                hint = providers.loopback_hint(urlsplit(keys.base_url).hostname or "")
                # ADR #520, #533: still busy after its pauses, or not reachable — the run resumes
                # later, from the feed, rather than leave the case with an agent that never ran.
                return ended(
                    "failed",
                    error=f"{keys.provider.label}: {exc}{hint}"[:500],
                    resume_after=max(60.0, exc.retry_after or 0.0) if exc.transient else None,
                )
            usage = answer.get("usage") or {}
            cached = _cached(usage)
            used.fresh += max(int(usage.get("prompt_tokens") or 0) - cached, 0)
            used.cache_read += cached
            used.output += int(usage.get("completion_tokens") or 0)
            choices = answer.get("choices") or []
            message = (
                choices[0].get("message") if choices and isinstance(choices[0], dict) else None
            )
            if not isinstance(message, dict):
                return ended("failed", error=f"{keys.provider.label} answered with no message")
            calls = [c for c in message.get("tool_calls") or [] if isinstance(c, dict)]
            text = str(message.get("content") or "").strip()
            if not calls and not text:
                # ADR #533: nothing at all — asked once to go on, never a success that did nothing.
                # The provider's finish reason is kept: an empty answer is a symptom, and the
                # reason (`length`, `content_filter`, a malformed tool call) is its diagnosis.
                why = _finish(choices[0])
                if nudged:
                    return ended("failed", error=f"it answered nothing, twice{why}")
                nudged = True
                said = f"an empty answer{why}; asked to go on"
                await step(store, run, "text", "empty", False, said)
                messages.append({"role": "user", "content": EMPTY_TURN})
                continue
            if not calls:
                await step(store, run, "text", "summary", True, text[:4000])
                return ended("succeeded", summary=text[:8000])
            messages.append({"role": "assistant", "content": text or None, "tool_calls": calls})
            for call in calls:
                function = call.get("function") or {}
                name = str(function.get("name") or "")
                try:
                    arguments = json.loads(function.get("arguments") or "{}")
                except ValueError:
                    arguments = None
                if not isinstance(arguments, dict):
                    result, _failed = f"the arguments to {name!r} are not a JSON object", True
                else:
                    arguments = _objects(toolset.allowed.get(name), arguments)
                    result, _failed = await call_tool(
                        app, store, run, toolset, name, arguments, headers
                    )
                held = {"role": "tool", "tool_call_id": str(call.get("id") or "")}
                held["content"] = result
                messages.append(held)
                answers.add(held, name)
            if not warned and used.total >= WARN_AT * limit:
                warned = True
                note = budget_note(used.total, limit)
                await step(store, run, "text", "budget", True, note)
                messages.append({"role": "user", "content": note})
        return ended("failed", error="out of turns before it finished", resume_after=5.0)

    return run_one
