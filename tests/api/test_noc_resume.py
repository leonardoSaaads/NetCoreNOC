"""A busy provider is waited for, and a run it cut short is resumed (ADR #520).

The lab's Gemini free tier refused the sixteenth call of a run with HTTP 429 — "Please retry in
36s" — while the appliance gave up after 23 seconds of pauses; the run failed, and nothing woke the
agent again: the case sat taken and half worked until its escalation clock.

* a rate limit is waited out with longer pauses than a busy server, honouring the wait the provider
  writes in its body; a quota spent for the day is not waited for at all;
* a run that still could not finish — the provider still busy, or out of turns — is queued again
  on the same case, not before the pause, and tells the agent to carry on from the feed;
* at most `MAX_RESUMES` an hour per case: then escalation or a person.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from netcorenoc.api import agent_tools
from netcorenoc.engine.noc import agent_loop, case_loop, llm_http, providers
from netcorenoc.engine.noc.agent_loop import Outcome
from netcorenoc.engine.noc.llm_http import ProviderCallError
from netcorenoc.store import Store

import authutil
import util

GOOGLE_429 = (
    b'[{"error": {"code": 429, "message": "You exceeded your current quota. Please retry in '
    b'36.4s.", "status": "RESOURCE_EXHAUSTED", "details": [{"@type": '
    b'"type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": '
    b'"GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]}, {"@type": '
    b'"type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "36s"}]}}]'
)


def test_the_wait_a_provider_writes_in_its_refusal_is_read() -> None:
    assert llm_http.provider_wait(GOOGLE_429) == (36.0, False)
    daily = GOOGLE_429.replace(b"PerMinute", b"PerDay")
    assert llm_http.provider_wait(daily) == (36.0, True)
    assert llm_http.provider_wait(b'{"error": {"message": "slow down"}}') == (None, False)


async def test_a_rate_limit_is_waited_out_and_a_spent_quota_is_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []

    async def no_wait(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(llm_http, "_sleep", no_wait)
    answers: list[Any] = [
        ProviderCallError("HTTP 429: quota", status=429, retry_after=36.0),
        ProviderCallError("HTTP 429: quota", status=429),
        ProviderCallError("HTTP 429: quota", status=429),
        {"choices": [{"message": {"content": "ok"}}]},
    ]

    def call(*_args: Any) -> dict[str, Any]:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return dict(answer)

    monkeypatch.setattr(llm_http, "_call", call)
    google = providers.PROVIDERS["google"]
    base = "https://generativelanguage.googleapis.com/v1beta/openai"
    got = await llm_http.chat(google, base, "k", {})
    assert got["choices"][0]["message"]["content"] == "ok"
    assert waits == [36.0, *llm_http.RATE_DELAYS_S[1:]], "its own wait, then past a minute"
    assert sum(llm_http.RATE_DELAYS_S) > 60, "a per-minute limit is outwaited"

    waits.clear()
    answers[:] = [ProviderCallError("HTTP 429: daily", status=429, exhausted=True)]
    with pytest.raises(ProviderCallError, match="daily"):
        await llm_http.chat(google, base, "k", {})
    assert waits == [], "a quota spent for the day is not waited for"


async def _case_and_agent(store: Store) -> tuple[int, dict[str, Any]]:
    _e, _q, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post(
            "/api/noc/agents",
            json={"name": "Kai", "role": "engineer", "entry": True, "adapter": "external"},
        )
        assert made.status_code == 200, made.text
    finally:
        await admin.aclose()
    now = time.time()
    async with store.lock:
        sid = await store.create_situation(now, None)
        alarm = await store.ingest(util.event(device="10.0.0.1", ts=now))
        await store.add_alarm_to_situation(sid, alarm.alarm_id)
        await store.promote_situation(sid, now, "promote")
        await store.noc_case_open(sid, now)
        await store.commit()
    await case_loop.tick(store)
    async with store.reading():
        agent = await store.noc_agent(int(made.json()["agent"]["id"]))
    assert agent is not None
    return sid, agent


async def _one_run(store: Store, agent: dict[str, Any], sid: int, outcome: Outcome) -> None:
    """A run of ``agent`` on case ``sid`` that ends as ``outcome``."""
    async with store.lock:
        run_id = await store.noc_wake(int(agent["id"]), "assignment", sid, "test", time.time())
        await store.noc_agent_run_start(run_id, time.time())
        await store.commit()
        run = {"id": run_id, "situation_id": sid, "trigger": "assignment"}

    async def runner(_run: Any, _agent: Any) -> Outcome:
        return outcome

    await agent_loop._run_in_process(store, run, agent, runner)


async def test_a_run_cut_short_is_resumed_after_the_pause(store: Store) -> None:
    sid, agent = await _case_and_agent(store)
    busy = Outcome("failed", error="Google AI Studio: HTTP 429", resume_after=60.0)
    await _one_run(store, agent, sid, busy)
    async with store.reading():
        runs = await store.noc_agent_runs(int(agent["id"]))
        now = time.time()
        ready_now = await store.noc_agent_runs_ready(now=now)
        ready_later = await store.noc_agent_runs_ready(now=now + 61)
    resumed = runs[0]
    assert (resumed["trigger"], resumed["situation_id"], resumed["status"]) == (
        "resume",
        sid,
        "queued",
    )
    assert int(resumed["id"]) not in {int(r["id"]) for r in ready_now}, "not before the pause"
    assert int(resumed["id"]) in {int(r["id"]) for r in ready_later}
    case = {"situation_id": sid, "priority": "major", "status": "working", "title": ""}
    assert "carry on from there" in agent_tools.first_message(dict(resumed), case)


async def test_resumptions_stop_at_the_hours_limit(store: Store) -> None:
    sid, agent = await _case_and_agent(store)
    turns = Outcome("failed", error="out of turns before it finished", resume_after=5.0)
    for _ in range(agent_loop.MAX_RESUMES + 1):
        async with store.lock:  # the previous resumption has run and ended
            await store.conn.execute(
                "UPDATE noc_agent_run SET status = 'failed' WHERE status = 'queued'"
            )
            await store.commit()
        await _one_run(store, agent, sid, turns)
    async with store.reading():
        runs = await store.noc_agent_runs(int(agent["id"]))
        last = await store.noc_agent_run_steps(int(runs[0]["id"]))
    assert sum(1 for r in runs if r["trigger"] == "resume") == agent_loop.MAX_RESUMES
    assert any(s["name"] == "resume" and not s["ok"] for s in last), "it says why it stopped"


async def test_a_resolved_case_is_not_resumed(store: Store) -> None:
    sid, agent = await _case_and_agent(store)
    async with store.lock:
        await store.conn.execute(
            "UPDATE noc_case SET status = 'resolved' WHERE situation_id = ?", (sid,)
        )
        await store.commit()
    await _one_run(store, agent, sid, Outcome("failed", error="busy", resume_after=60.0))
    async with store.reading():
        runs = await store.noc_agent_runs(int(agent["id"]))
    assert all(r["trigger"] != "resume" for r in runs)


async def test_a_wake_up_about_another_case_is_not_lost(store: Store) -> None:
    """ADR #521: merged into a run about case 2, the customer's mention on case 1 was lost."""
    first, agent = await _case_and_agent(store)
    now = time.time()
    async with store.lock:
        second = await store.create_situation(now, None)
        await store.noc_case_open(second, now)
        aid = int(agent["id"])
        a = await store.noc_wake(aid, "assignment", second, "test", now)
        b = await store.noc_wake(aid, "mention", first, "test", now)
        c = await store.noc_wake(aid, "mention", first, "test", now)
        d = await store.noc_wake(aid, "timer", None, "test", now)
        await store.commit()
        runs = await store.noc_agent_runs(aid)
    assert a != b and b == c, "another case gets its own run; the same case is merged"
    assert d in {a, b}, "a wake-up about no case joins a queued one"
    assert {r["situation_id"] for r in runs if r["status"] == "queued"} == {first, second}
