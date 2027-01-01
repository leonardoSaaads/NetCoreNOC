"""A busy provider is waited for, and a run it cut short is resumed (ADR #520).

The lab's Gemini free tier refused the sixteenth call of a run with HTTP 429 — "Please retry in
36s" — while the appliance gave up after 23 seconds of pauses; the run failed, and nothing woke the
agent again: the case sat taken and half worked until its escalation clock.

* a rate limit is waited out with longer pauses than a busy server, honouring the wait the provider
  writes in its body; a quota spent for the day is not waited for at all;
* a run that still could not finish — the provider still busy, or out of turns — is queued again
  on the same case, not before the pause, and tells the agent to carry on from the feed;
* at most `MAX_RESUMES` an hour per case: then escalation or a person;
* ADR #533: a provider not reachable at all (refused, reset, timed out) is as transient as a busy
  one — before, the case stayed routed to an agent that never ran until its escalation clock.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import asyncpg
import pytest

from netcorenoc.api.agents import agent_tools
from netcorenoc.engine.noc import agent_loop, case_loop, llm_http, providers
from netcorenoc.engine.noc.agent_loop import Outcome
from netcorenoc.engine.noc.llm_http import ProviderCallError
from netcorenoc.engine.operate import takeover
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


def test_a_provider_not_reachable_is_transient_and_a_refusal_is_not() -> None:
    """ADR #533: what the lab saw when the provider's relay was down — `Connection refused`."""
    assert ProviderCallError("unreachable: refused", unreachable=True).transient
    assert ProviderCallError("HTTP 503: busy", status=503).transient
    assert not ProviderCallError("HTTP 401: bad key", status=401).transient
    assert not ProviderCallError("the answer is not JSON").transient
    assert not ProviderCallError("HTTP 429: daily", status=429, exhausted=True).transient


def test_an_sdk_that_cannot_connect_resumes_and_a_bug_does_not() -> None:
    class APIConnectionError(Exception):
        pass

    class OverloadedError(Exception):
        status_code = 529

    assert agent_loop._transient(APIConnectionError("no route"))
    assert agent_loop._transient(ConnectionRefusedError())
    assert agent_loop._transient(TimeoutError())
    assert agent_loop._transient(OverloadedError())
    assert not agent_loop._transient(KeyError("model"))


async def test_an_unreachable_provider_resumes_the_run(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The OpenAI-compatible runner itself turns `unreachable` into a resumption."""
    from netcorenoc.api.agents import agent_openai
    from netcorenoc.api.agents.agent_tools import Keys

    sid, agent = await _case_and_agent(store)

    async def refused(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise ProviderCallError("unreachable: [Errno 111] Connection refused", unreachable=True)

    keys = Keys("t", "k", providers.PROVIDERS["google"], "https://x.invalid/v1beta/openai")

    async def opened(*_args: Any, **_kwargs: Any) -> Any:
        return keys

    async def no_tools(*_args: Any) -> tuple[list[tuple[str, str]], dict[str, Any]]:
        return [], {}

    monkeypatch.setattr(agent_openai, "open_keys", opened)
    monkeypatch.setattr(agent_openai, "toolbox", no_tools)
    runner = agent_openai.openai_runner(None, store, chat=refused)
    config = {"model": "models/gemini-3.5-flash-lite", "provider": "google"}
    outcome = await runner(
        {"id": 1, "situation_id": sid, "trigger": "assignment"},
        {**agent, "adapter_config": json.dumps(config), "run_timeout_s": 60},
    )
    assert outcome.status == "failed" and outcome.resume_after == 60.0
    assert "Connection refused" in outcome.error

    # The agent's own limit is not a provider that does not answer: found in the lab, a run past
    # its time said *unreachable* and began again.
    async def cut(*_args: Any, timeout: float, **_kwargs: Any) -> dict[str, Any]:
        await asyncio.sleep(timeout)
        raise ProviderCallError("unreachable: timed out", unreachable=True)

    outcome = await agent_openai.openai_runner(None, store, chat=cut)(
        {"id": 1, "situation_id": sid, "trigger": "assignment"},
        {**agent, "adapter_config": json.dumps(config), "run_timeout_s": 1},
    )
    assert (outcome.status, outcome.resume_after) == ("timed_out", None)
    assert outcome.error == "past the agent's time limit"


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


async def test_a_run_the_previous_leader_was_running_is_resumed_at_takeover(store: Store) -> None:
    """ADR #543: seen in the lab — a mention's run cut by the leader's pod going away was ended
    `interrupted` and never answered. The new leader queues it again on its case."""
    sid, agent = await _case_and_agent(store)
    aid = int(agent["id"])
    async with store.lock:  # an in-process adapter: its run died with the process
        await store.conn.execute("UPDATE noc_agent SET adapter = 'openai' WHERE id = ?", (aid,))
        run_id = await store.noc_wake(aid, "mention", sid, "test", time.time())
        await store.noc_agent_run_start(run_id, time.time())
        await store.commit()
    await takeover.take_over(store)
    await takeover.take_over(store)  # a second takeover finds nothing left running
    async with store.reading():
        runs = await store.noc_agent_runs(aid)
        steps = await store.noc_agent_run_steps(run_id)
        ready = await store.noc_agent_runs_ready(now=time.time() + agent_loop.TAKEOVER_RESUME_S)
    cut = next(r for r in runs if int(r["id"]) == run_id)
    assert cut["status"] == "failed" and "interrupted" in str(cut["error"])
    resumed = [r for r in runs if r["trigger"] == "resume"]
    assert [(r["situation_id"], r["status"]) for r in resumed] == [(sid, "queued")], "once"
    assert int(resumed[0]["id"]) in {int(r["id"]) for r in ready}
    assert any(s["name"] == "resume" and s["ok"] for s in steps), "its trail says so"


async def test_a_run_the_database_failover_cut_short_is_recorded_and_resumed(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR #543, seen in the lab: the CNPG primary went away under a run; the run failed, and so
    did writing that down — the run stayed `running` until its time limit. Now the outcome waits
    for the database, and the run is resumed on its case."""
    sid, agent = await _case_and_agent(store)
    monkeypatch.setattr(agent_loop, "DB_RESUME_S", 0.0)
    finish = store.noc_agent_run_finish
    failures = iter([asyncpg.InterfaceError("connection is closed")])

    async def flaky(*args: Any, **kwargs: Any) -> None:
        exc = next(failures, None)
        if exc is not None:
            raise exc
        await finish(*args, **kwargs)

    monkeypatch.setattr(store, "noc_agent_run_finish", flaky)
    async with store.lock:
        run_id = await store.noc_wake(int(agent["id"]), "assignment", sid, "test", time.time())
        await store.noc_agent_run_start(run_id, time.time())
        await store.commit()
    run = {"id": run_id, "situation_id": sid, "trigger": "assignment"}

    async def runner(_run: Any, _agent: Any) -> Outcome:
        raise asyncpg.InterfaceError("connection is closed")

    await agent_loop._run_in_process(store, run, agent, runner)
    async with store.reading():
        runs = await store.noc_agent_runs(int(agent["id"]))
    cut = next(r for r in runs if int(r["id"]) == run_id)
    assert (cut["status"], cut["error"]) == ("failed", "InterfaceError"), "recorded, not stuck"
    assert [(r["trigger"], r["status"]) for r in runs if int(r["id"]) != run_id] == [
        ("resume", "queued")
    ]


async def test_an_outcome_the_database_never_takes_is_given_up_in_time(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid, agent = await _case_and_agent(store)
    monkeypatch.setattr(agent_loop, "RECORD_PATIENCE_S", 0.5)

    async def down(*_args: Any, **_kwargs: Any) -> None:
        raise asyncpg.InterfaceError("connection is closed")

    monkeypatch.setattr(store, "noc_agent_run_finish", down)
    run = {"id": 1, "situation_id": sid, "trigger": "assignment"}
    started = time.monotonic()
    await agent_loop._run_in_process(store, run, agent, _done)
    assert time.monotonic() - started < 5, "the time-limit sweep is the backstop, not a hang"


async def _done(_run: Any, _agent: Any) -> Outcome:
    return Outcome("succeeded")


async def test_a_takeover_resumes_no_run_on_a_resolved_case(store: Store) -> None:
    sid, agent = await _case_and_agent(store)
    aid = int(agent["id"])
    async with store.lock:
        await store.conn.execute("UPDATE noc_agent SET adapter = 'openai' WHERE id = ?", (aid,))
        await store.conn.execute(
            "UPDATE noc_case SET status = 'resolved' WHERE situation_id = ?", (sid,)
        )
        run_id = await store.noc_wake(aid, "assignment", sid, "test", time.time())
        await store.noc_agent_run_start(run_id, time.time())
        await store.commit()
    await takeover.take_over(store)
    async with store.reading():
        runs = await store.noc_agent_runs(aid)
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


async def test_a_stopping_appliance_leaves_its_runs_for_the_next_leader(store: Store) -> None:
    """ADR #543: seen in the lab — the leader's pod deleted mid-run closed the store under the
    run, which recorded "AssertionError: Store.open() not called" as its failure, so the next
    leader never resumed it. A stop cancels the runs first; each stays `running`, and the next
    takeover ends and resumes it."""
    sid, agent = await _case_and_agent(store)
    aid = int(agent["id"])
    async with store.lock:
        await store.conn.execute("UPDATE noc_agent SET adapter = 'openai' WHERE id = ?", (aid,))
        run_id = await store.noc_wake(aid, "mention", sid, "test", time.time())
        await store.commit()
    started, unwound = asyncio.Event(), asyncio.Event()

    async def runner(_run: Any, _agent: Any) -> Outcome:
        started.set()
        try:
            await asyncio.sleep(3600)  # a model's answer, still on its way
        finally:
            unwound.set()
        return Outcome("succeeded")

    loop = asyncio.create_task(agent_loop.agent_loop(store, openai=runner))
    await asyncio.wait_for(started.wait(), 10)
    loop.cancel()  # SIGTERM: the runner cancels its supervised loops
    with pytest.raises(asyncio.CancelledError):
        await loop
    assert unwound.is_set(), "the run ended before the loop did, so before the store closes"
    async with store.reading():
        left = next(r for r in await store.noc_agent_runs(aid) if int(r["id"]) == run_id)
    assert left["status"] == "running", "no failure recorded for a run the stop cut"
    await takeover.take_over(store)
    async with store.reading():
        runs = await store.noc_agent_runs(aid)
    cut = next(r for r in runs if int(r["id"]) == run_id)
    assert cut["status"] == "failed" and "interrupted" in str(cut["error"])
    assert [r["status"] for r in runs if r["trigger"] == "resume"] == ["queued"]
