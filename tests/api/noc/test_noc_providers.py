"""AI providers' keys in the vault, and agents the appliance runs on them (ADR #471).

* each provider is a credential kind of the `ai` group whose one field is the API key; a cloud
  provider's key is refused anywhere but its own API, a local Ollama's goes where its owner says
  and needs no key;
* the models a key may use are asked of the provider by a custodian, with the key, and the asking
  is a `noc.secret.use` audit row;
* an `openai` agent is run here like a `claude` one: its key sealed, its tools the MCP tools its key
  may call, each a step of its run — and opening its provider's key is an audit row under the
  agent's token. The provider is a scripted stand-in: no network, no key spent;
* the HTTP client follows no redirect, speaks only http(s), and sends each provider its own header.
"""

from __future__ import annotations

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar

import pytest

from netcorenoc.api.agents import agent_openai
from netcorenoc.engine.noc import agent_loop, agents, kinds, llm_http, providers, routine_examples
from netcorenoc.engine.noc.llm_http import ProviderCallError
from netcorenoc.store import Store

import authutil

STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}


def _key(kind: str, host: str, *, port: int | None = None, **fields: str) -> dict[str, Any]:
    return {
        "name": kind,
        "kind": kind,
        "access_level": "view_only",
        "host": host,
        "port": port,
        "monitor": False,
        "fields": fields,
    }


async def _audit(store: Store, action: str) -> list[dict[str, Any]]:
    async with store.reading():
        cur = await store.conn.execute(
            "SELECT actor, object_id, details FROM audit_log WHERE action = ? ORDER BY id",
            (action,),
        )
        return [dict(r) for r in await cur.fetchall()]


def test_each_provider_is_one_ai_kind_whose_field_is_the_key() -> None:
    ai = {k.id: k for k in kinds.KINDS.values() if k.group == "ai"}
    assert set(ai) == {p.kind for p in providers.PROVIDERS.values()}
    assert [f.name for f in ai["ai_openai"].fields] == ["api_key"]
    assert ai["ai_openai"].fields[0].secret and ai["ai_openai"].fields[0].required
    assert not ai["ai_ollama"].fields[0].required, "a local Ollama needs no key"
    described = providers.describe()
    assert {p["id"] for p in described} == set(providers.PROVIDERS)
    assert kinds.describe()["providers"] == described
    google = providers.PROVIDERS["google"]
    assert providers.base_url(google, google.host, 443, "HTTPS") == (
        "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    ollama = providers.PROVIDERS["ollama"]
    assert providers.base_url(ollama, "gpu-1", 11434, "HTTP") == "http://gpu-1:11434/v1"
    assert providers.base_url(ollama, "::1", 11434, "HTTP") == "http://[::1]:11434/v1"


def test_the_openai_adapter_names_its_provider_and_model() -> None:
    ok = agents.validate_config("openai", {"provider": "xai", "model": "grok-4", "secret_id": 3})
    assert ok["provider"] == "xai" and ok["max_turns"] == 20
    for bad in (
        {"provider": "anthropic", "model": "x", "secret_id": 1},
        {"provider": "openai", "model": "gpt 4; rm", "secret_id": 1},
        {"provider": "openai", "model": "gpt-4.1"},
    ):
        with pytest.raises(agents.AgentError):
            agents.validate_config("openai", bad)


async def test_a_cloud_key_works_only_at_its_providers_api(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        moved = await admin.post(
            "/api/noc/secrets", json=_key("ai_openai", "evil.example.net", api_key="sk-x")
        )
        assert moved.status_code == 400 and "api.openai.com" in moved.json()["detail"]
        home = await admin.post(
            "/api/noc/secrets", json=_key("ai_openai", "api.openai.com", api_key="sk-x")
        )
        assert home.status_code == 200, home.text
        keyless = await admin.post(
            "/api/noc/secrets", json=_key("ai_anthropic", "api.anthropic.com")
        )
        assert keyless.status_code == 400 and "api_key" in keyless.json()["detail"]
        local = await admin.post("/api/noc/secrets", json=_key("ai_ollama", "10.1.2.3", port=11434))
        assert local.status_code == 200 and local.json()["host"] == "10.1.2.3"
        assert "sk-x" not in json.dumps((await admin.get("/api/noc/secrets")).json())
    finally:
        await admin.aclose()


async def test_another_providers_key_is_never_bound_to_this_one(store: Store) -> None:
    """ADR #530: the lab stored a Google AI Studio key under xAI with one misplaced click, and the
    appliance at once called api.x.ai with it — a credential handed to a third party. A key that
    begins as another provider's is refused, naming the provider and never the key; a provider's
    own prefix is not required (AI Studio's keys began ``AIza`` and now also ``AQ.``)."""
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    google = "AQ.Ab8-lab-only-not-a-real-key"
    try:
        wrong = await admin.post(
            "/api/noc/secrets", json=_key("ai_xai", "api.x.ai", api_key=google)
        )
        assert wrong.status_code == 400, wrong.text
        detail = wrong.json()["detail"]
        assert "Google AI Studio" in detail and google not in detail
        home = await admin.post(
            "/api/noc/secrets",
            json=_key("ai_google", "generativelanguage.googleapis.com", api_key=google),
        )
        assert home.status_code == 200, home.text
    finally:
        await admin.aclose()
    for kind, key in [
        ("ai_openai", "sk-ant-x"),
        ("ai_anthropic", "sk-proj-x"),
        ("ai_google", "xai-1"),
    ]:
        with pytest.raises(providers.ProviderError, match="api_key"):
            providers.check_key(kind, key)
    for kind, key in [
        ("ai_openai", "sk-proj-x"),
        ("ai_anthropic", "sk-ant-x"),
        ("ai_google", "new"),
    ]:
        providers.check_key(kind, key)  # its own, or a format nobody else claims
    providers.check_key("ai_ollama", google)  # Ollama runs where its owner says: no claim made


async def test_a_custodian_asks_the_provider_for_its_models(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, str, str]] = []

    async def fake(provider: providers.Provider, base: str, key: str, **_: Any) -> list[str]:
        asked.append((provider.id, base, key))
        return ["gpt-4.1", "gpt-4.1-mini"]

    monkeypatch.setattr(llm_http, "list_models", fake)
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    try:
        made = await admin.post(
            "/api/noc/secrets", json=_key("ai_openai", "api.openai.com", api_key="sk-live")
        )
        sid = int(made.json()["id"])
        answer = await admin.post(f"/api/noc/secrets/{sid}/models")
        assert answer.status_code == 200 and answer.json()["models"] == ["gpt-4.1", "gpt-4.1-mini"]
        assert asked == [("openai", "https://api.openai.com/v1", "sk-live")]
        assert "sk-live" not in answer.text
        assert (await editor.post(f"/api/noc/secrets/{sid}/models")).status_code == 403
        device = await admin.post(
            "/api/noc/secrets",
            json={**_key("ssh_password", "10.0.0.1"), "fields": {"username": "u", "password": "p"}},
        )
        refused = await admin.post(f"/api/noc/secrets/{device.json()['id']}/models")
        assert refused.status_code == 400
    finally:
        await admin.aclose()
        await editor.aclose()
    rows = await _audit(store, "noc.secret.use")
    assert len(rows) == 1 and rows[0]["object_id"] == str(sid)


class _Provider:
    """A scripted OpenAI-compatible provider: asks for one tool, then answers in words."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(
        self, provider: providers.Provider, base: str, key: str, payload: dict[str, Any], **_: Any
    ) -> dict[str, Any]:
        self.calls.append({"provider": provider.id, "base": base, "key": key, **payload})
        usage = {"prompt_tokens": 500, "completion_tokens": 50}
        if len(self.calls) == 1:
            call = {
                "id": "c1",
                "type": "function",
                "function": {"name": "noc_me", "arguments": "{}"},
            }
            message: dict[str, Any] = {"role": "assistant", "content": None, "tool_calls": [call]}
        else:
            message = {"role": "assistant", "content": "Nothing routed to me; the queue is quiet."}
        return {"choices": [{"message": message, "finish_reason": "stop"}], "usage": usage}


async def test_the_appliance_runs_an_agent_on_a_local_ollama(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post("/api/noc/secrets", json=_key("ai_ollama", "127.0.0.1"))
        sid = int(made.json()["id"])
        on = await admin.post(
            f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP}
        )
        assert on.status_code == 200, on.text
        wrong = await admin.post(
            "/api/noc/agents",
            json={
                "name": "Gem",
                "role": "engineer",
                "adapter": "openai",
                "adapter_config": {"provider": "google", "model": "gemini-x", "secret_id": sid},
            },
        )
        assert wrong.status_code == 400, "a Google agent cannot run on an Ollama key"
        hired = await admin.post(
            "/api/noc/agents",
            json={
                "name": "Ollie",
                "role": "engineer",
                "adapter": "openai",
                "adapter_config": {"provider": "ollama", "model": "llama3.1", "secret_id": sid},
            },
        )
        assert hired.status_code == 200, hired.text
        assert hired.json()["token"] is None, "the appliance keeps its key sealed"
        aid = int(hired.json()["agent"]["id"])
        assert hired.json()["agent"]["provider"] == "ollama"
        woken = await admin.post(f"/api/noc/agents/{aid}/invoke", json={})
        assert woken.status_code == 200, woken.text
    finally:
        await admin.aclose()
    model = _Provider()
    runner = agent_openai.openai_runner(app, store, chat=model)
    running: dict[int, asyncio.Task[None]] = {}
    assert await agent_loop.start_ready(store, running, None, runner) == 1
    await asyncio.gather(*running.values())
    first = model.calls[0]
    assert first["base"] == "http://127.0.0.1:11434/v1" and first["key"] == ""
    assert first["model"] == "llama3.1" and first["messages"][0]["role"] == "system"
    assert "max_tokens" in first and "max_completion_tokens" not in first
    assert first["num_ctx"] == 16384, "ADR #487: a local model's window travels with the turn"
    names = {t["function"]["name"] for t in first["tools"]}
    assert "noc_me" in names and "noc_hire_agent" not in names and "noc_finish_run" not in names
    assert model.calls[1]["messages"][-1]["role"] == "tool"
    async with store.reading():
        runs = await store.noc_agent_runs(aid)
        steps = await store.noc_agent_run_steps(int(runs[0]["id"]))
        agent = await store.noc_agent(aid)
    assert runs[0]["status"] == "succeeded" and "quiet" in runs[0]["summary"]
    assert runs[0]["input_tokens"] == 1000 and float(runs[0]["cost_cents"]) == 0
    assert [s["name"] for s in steps] == ["on_demand", "noc_me", "summary"]
    used = await _audit(store, "noc.secret.use")
    assert agent is not None and used[-1]["actor"] == f"token:{agent['token_id']}"
    assert used[-1]["object_id"] == str(sid)


async def test_without_its_runner_an_openai_run_fails_with_the_reason(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post("/api/noc/secrets", json=_key("ai_ollama", "127.0.0.1"))
        sid = int(made.json()["id"])
        await admin.post(f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP})
        hired = await admin.post(
            "/api/noc/agents",
            json={
                "name": "Ollie",
                "role": "engineer",
                "adapter": "openai",
                "adapter_config": {"provider": "ollama", "model": "llama3.1", "secret_id": sid},
            },
        )
        aid = int(hired.json()["agent"]["id"])
        await admin.post(f"/api/noc/agents/{aid}/invoke", json={})
    finally:
        await admin.aclose()
    assert await agent_loop.start_ready(store, {}, None, None) == 0
    async with store.reading():
        runs = await store.noc_agent_runs(aid)
    assert runs[0]["status"] == "failed" and "OpenAI-compatible" in runs[0]["error"]


class _Redirect(BaseHTTPRequestHandler):
    seen: ClassVar[list[str]] = []

    def do_GET(self) -> None:
        type(self).seen.append(f"{self.path} {self.headers.get('Authorization')}")
        if self.path.startswith("/v1"):
            self.send_response(302)
            port = self.headers.get("Host", "").rpartition(":")[2]
            self.send_header("Location", f"http://127.0.0.1:{port}/stolen")
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_: Any) -> None:
        pass


async def test_a_key_is_never_followed_to_another_place() -> None:
    server = HTTPServer(("127.0.0.1", 0), _Redirect)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_port}/v1"
        with pytest.raises(ProviderCallError, match="redirect"):
            await llm_http.list_models(providers.PROVIDERS["openai"], base, "sk-secret")
        assert _Redirect.seen == ["/v1/models Bearer sk-secret"], "the redirect was not followed"
        with pytest.raises(ProviderCallError, match="http"):
            await llm_http.list_models(providers.PROVIDERS["openai"], "file:///etc", "k")
    finally:
        server.shutdown()
    anthropic = llm_http.headers_for(providers.PROVIDERS["anthropic"], "sk-ant-1")
    assert anthropic == {"x-api-key": "sk-ant-1", "anthropic-version": "2023-06-01"}
    assert llm_http.headers_for(providers.PROVIDERS["ollama"], "") == {}


async def test_a_busy_provider_is_asked_again_and_a_wrong_request_is_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR #505: the lab's Gemini answered 503 "high demand" mid-case and the run ended there. A
    turn the provider refuses because it is busy (429, 5xx) is tried again after a pause — its own
    `Retry-After` when it sends one, capped — and a refusal of the request itself is not."""
    waits: list[float] = []

    async def no_wait(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(llm_http, "_sleep", no_wait)
    answers: list[Any] = [
        ProviderCallError("HTTP 503: high demand", status=503),
        ProviderCallError("HTTP 429: slow down", status=429, retry_after=120.0),
        {"choices": [{"message": {"content": "ok"}}]},
    ]

    def call(*_args: Any) -> dict[str, Any]:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        assert isinstance(answer, dict)
        return answer

    monkeypatch.setattr(llm_http, "_call", call)
    google = providers.PROVIDERS["google"]
    got = await llm_http.chat(
        google, "https://generativelanguage.googleapis.com/v1beta/openai", "k", {}
    )
    assert got["choices"][0]["message"]["content"] == "ok"
    assert waits == [llm_http.RETRY_DELAYS_S[0], llm_http.RETRY_AFTER_CAP_S], waits

    waits.clear()
    answers[:] = [ProviderCallError("HTTP 400: bad tool schema", status=400)]
    with pytest.raises(ProviderCallError, match="HTTP 400"):
        await llm_http.chat(
            google, "https://generativelanguage.googleapis.com/v1beta/openai", "k", {}
        )
    assert waits == [], "a wrong request is not asked again"

    answers[:] = [ProviderCallError("HTTP 503: still busy", status=503)] * 4
    with pytest.raises(ProviderCallError, match="still busy"):
        await llm_http.chat(
            google, "https://generativelanguage.googleapis.com/v1beta/openai", "k", {}
        )
    assert waits == list(llm_http.RETRY_DELAYS_S), "three pauses, then the refusal as it came"


def test_a_refusal_shaped_as_a_list_reads_as_its_message() -> None:
    """The lab's Gemini refused with `[{"error": {...}}]`, and the agent's page showed Python's
    repr of it. The provider's own sentence is what an operator needs."""
    raw = json.dumps(
        [{"error": {"code": 503, "message": "This model is busy.", "status": "UNAVAILABLE"}}]
    )
    assert llm_http._message(raw.encode()) == "This model is busy."


def test_a_webhook_is_never_a_link_local_address() -> None:
    """ADR #531: the cloud metadata service answers on a link-local address; a webhook pointed there
    would have the appliance POST to it from inside the network. A loopback or private address stays
    allowed — an agent on the appliance's own host or LAN is the common case."""
    for url in ("http://169.254.169.254/latest/meta-data", "http://[fe80::1]:8080/wake"):
        with pytest.raises(agents.AgentError, match="link-local"):
            agents.validate_config("webhook", {"url": url})
    for url in ("http://127.0.0.1:9/wake", "https://10.0.0.5/wake", "https://agents.example/wake"):
        assert agents.validate_config("webhook", {"url": url})["url"] == url


class _Silent:
    """A provider that answers nothing — no text, no tool call — ``silences`` times, then words."""

    def __init__(self, silences: int) -> None:
        self.silences = silences
        self.calls: list[dict[str, Any]] = []

    async def __call__(
        self, provider: providers.Provider, base: str, key: str, payload: dict[str, Any], **_: Any
    ) -> dict[str, Any]:
        self.calls.append(payload)
        content = "" if len(self.calls) <= self.silences else "Checked: nothing to do."
        message = {"role": "assistant", "content": content}
        usage = {"prompt_tokens": 100, "completion_tokens": 0}
        return {"choices": [{"message": message, "finish_reason": "stop"}], "usage": usage}


@pytest.mark.parametrize("silences", [1, 2])
async def test_an_empty_answer_is_asked_to_go_on_and_never_a_silent_success(
    store: Store, silences: int
) -> None:
    """ADR #533, seen live on Gemini: a model read the routine guide and answered nothing, and the
    run was recorded as a success with no summary. It is asked once to go on; twice is a failure."""
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post("/api/noc/secrets", json=_key("ai_ollama", "127.0.0.1"))
        sid = int(made.json()["id"])
        await admin.post(f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP})
        hired = await admin.post(
            "/api/noc/agents",
            json={
                "name": "Quiet",
                "role": "engineer",
                "adapter": "openai",
                "adapter_config": {"provider": "ollama", "model": "llama3.1", "secret_id": sid},
            },
        )
        aid = int(hired.json()["agent"]["id"])
        assert (await admin.post(f"/api/noc/agents/{aid}/invoke", json={})).status_code == 200
    finally:
        await admin.aclose()
    model = _Silent(silences)
    runner = agent_openai.openai_runner(app, store, chat=model)
    running: dict[int, asyncio.Task[None]] = {}
    assert await agent_loop.start_ready(store, running, None, runner) == 1
    await asyncio.gather(*running.values())
    async with store.reading():
        runs = await store.noc_agent_runs(aid)
        steps = await store.noc_agent_run_steps(int(runs[0]["id"]))
    nudge = model.calls[1]["messages"][-1]
    assert nudge["role"] == "user" and nudge["content"].startswith("Your last answer was empty")
    assert "empty" in [s["name"] for s in steps]
    if silences == 1:
        assert runs[0]["status"] == "succeeded" and runs[0]["summary"] == "Checked: nothing to do."
    else:
        assert len(model.calls) == 2, "asked once, not again"
        assert runs[0]["status"] == "failed" and "nothing, twice" in runs[0]["error"]


class _Writer:
    """A provider that writes a routine as Gemini does once asked for JSON text, then words."""

    def __init__(self, document: str) -> None:
        self.document = document
        self.calls: list[dict[str, Any]] = []

    async def __call__(
        self, provider: providers.Provider, base: str, key: str, payload: dict[str, Any], **_: Any
    ) -> dict[str, Any]:
        self.calls.append(payload)
        usage = {"prompt_tokens": 100, "completion_tokens": 10}
        if len(self.calls) > 1:
            message: dict[str, Any] = {"role": "assistant", "content": "Checked the routine."}
        else:
            arguments = json.dumps({"document": self.document})
            function = {"name": "noc_check_playbook", "arguments": arguments}
            call = {"id": "c1", "type": "function", "function": function}
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
        return {"choices": [{"message": message, "finish_reason": "stop"}], "usage": usage}


async def test_a_free_form_object_is_asked_for_as_json_text_and_read_back(store: Store) -> None:
    """ADR #534, seen live on Gemini: a routine's `document` (an object of any shape) came back
    garbled or as `MALFORMED_FUNCTION`. The model is asked for its JSON text; the route reads the
    object, and text that is not JSON reaches the route as it is, to be refused there."""
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        made = await admin.post("/api/noc/secrets", json=_key("ai_ollama", "127.0.0.1"))
        sid = int(made.json()["id"])
        await admin.post(f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP})
        hired = await admin.post(
            "/api/noc/agents",
            json={
                "name": "Writer",
                "role": "engineer",
                "adapter": "openai",
                "adapter_config": {"provider": "ollama", "model": "llama3.1", "secret_id": sid},
            },
        )
        assert hired.status_code == 200, hired.text
        aid = int(hired.json()["agent"]["id"])
        assert (await admin.post(f"/api/noc/agents/{aid}/invoke", json={})).status_code == 200
    finally:
        await admin.aclose()
    model = _Writer(json.dumps(routine_examples.ZAYO_PORT))
    runner = agent_openai.openai_runner(app, store, chat=model)
    running: dict[int, asyncio.Task[None]] = {}
    assert await agent_loop.start_ready(store, running, None, runner) == 1
    await asyncio.gather(*running.values())
    first = {t["function"]["name"] for t in model.calls[0]["tools"]}
    assert "noc_check_playbook" not in first and "noc_load_tools" in first, "ADR #537: deferred"
    # Called by name all the same, it ran — its key may call it — and its group is shown after.
    tools = {t["function"]["name"]: t["function"]["parameters"] for t in model.calls[1]["tools"]}
    check = tools["noc_check_playbook"]
    assert check["properties"]["document"]["type"] == "string"
    # ADR #539: the patch to a kept draft is a free-form object too, asked for as JSON text; the
    # tree comes from `document`, `draft_id` or `playbook_id`, so none of them is required.
    assert check["properties"]["patch"]["type"] == "string"
    assert check["required"] == []
    answer = model.calls[1]["messages"][-1]
    assert answer["role"] == "tool" and json.loads(answer["content"])["valid"], answer["content"]

    garbled = agent_openai._objects(None, {"document": "{not json"})
    assert garbled == {"document": "{not json"}, "no tool, nothing read back"
