"""The AI providers an agent can run on, and the vault credential each one's key is (ADR #471).

An agent the appliance runs itself is woken through one provider's API with that provider's key,
and the key is a vault credential like any device's: sealed twice, bound to where it works, read by
a custodian only after a step-up — and never shown to an agent, which receives the model's answers,
not the key. Each provider here is one credential **kind** (`kinds.KINDS`, group ``ai``) whose one
field is the API key, so a person adds a key by picking a logo and pasting it, nothing else.

* **Anthropic** (Claude) is the `claude` adapter, the Anthropic SDK (ADR #467).
* **OpenAI, Google AI Studio (Gemini), xAI (Grok), Meta (Llama API) and Ollama** are the `openai`
  adapter: each serves the OpenAI Chat Completions API at its own base path, so one loop
  (`api/agents/agent_openai.py`) drives them all.
* **A cloud provider's endpoint is fixed**: its key works at one host, so the vault refuses to bind
  it anywhere else (:func:`check_endpoint`) — a key pasted for OpenAI cannot be pointed at another
  machine. **Ollama runs where its owner runs it** (this host, a GPU box on the LAN), so its host
  and port are the custodian's, and it needs no key at all: a local Ollama asks for none (ADR
  #477). **Ollama Cloud** is the other way round: ollama.com, with the account's API key as a
  bearer token, like any cloud provider.
* **Ollama is asked what it has in its own words** (`ollama`): its native API lists the models
  pulled on that machine (`GET /api/tags`), what each can do (`POST /api/show`: `tools`, `vision`,
  `thinking`…) and which are loaded now (`GET /api/ps`), so the console can say which suit an
  agent — one that calls the NOC's tools needs `tools`.

Model names are not listed here, apart from Anthropic's (`agents.MODELS`, which carries their
prices): a provider's catalogue moves faster than a release, so the console asks the provider
(`POST /api/noc/secrets/{id}/models`) and suggests one example meanwhile.

Pure.
"""

from __future__ import annotations

from dataclasses import dataclass

from netcorenoc.crosscutting.process import hostnet
from netcorenoc.engine.noc.agents import MODELS, OPENAI_PROVIDERS

__all__ = [
    "OLLAMA_PORT",
    "PROVIDERS",
    "Provider",
    "ProviderError",
    "api_root",
    "base_url",
    "by_kind",
    "check_endpoint",
    "check_key",
    "container_gateway",
    "describe",
    "in_container",
    "loopback_hint",
    "ollama_candidates",
    "ollama_cause",
]


class ProviderError(ValueError):
    """An endpoint a provider's key may not be bound to; the message names the field."""


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    #: What its models are called, as people say it ("Claude", "Gemini").
    product: str
    adapter: str  # "claude" | "openai"
    host: str
    port: int
    scheme: str  # "HTTPS" | "HTTP"
    #: Where its OpenAI-compatible API lives below the host (Anthropic: its own API's root).
    base_path: str
    key_required: bool
    #: How its keys begin, to recognise a paste; alternatives "A or B". Shown, and never required
    #: of its own keys — one that begins as *another* provider's is refused (:func:`check_key`).
    key_hint: str
    #: Where its owner creates a key.
    key_url: str
    example_model: str
    #: False for a cloud API (one host serves it); True for one its owner runs (Ollama).
    own_host: bool = False
    #: Speaks Ollama's native API too, which lists its models with what each can do.
    ollama: bool = False
    #: What its one secret field is called on the forms.
    key_label: str = "API key"

    @property
    def kind(self) -> str:
        return f"ai_{self.id}"


PROVIDERS: dict[str, Provider] = {
    p.id: p
    for p in (
        Provider(
            "anthropic",
            "Anthropic",
            "Claude",
            "claude",
            "api.anthropic.com",
            443,
            "HTTPS",
            "/v1",
            True,
            "sk-ant-",
            "https://console.anthropic.com/settings/keys",
            next(iter(MODELS)),
        ),
        Provider(
            "openai",
            "OpenAI",
            "GPT",
            "openai",
            "api.openai.com",
            443,
            "HTTPS",
            "/v1",
            True,
            "sk-",
            "https://platform.openai.com/api-keys",
            "gpt-4.1",
        ),
        Provider(
            "google",
            "Google AI Studio",
            "Gemini",
            "openai",
            "generativelanguage.googleapis.com",
            443,
            "HTTPS",
            "/v1beta/openai",
            True,
            # The lab found it: AI Studio's newer keys begin with `AQ.`, and the form called a
            # working key wrong. Alternatives are written "A or B" (`aiproviders.js` splits them).
            "AIza or AQ.",
            "https://aistudio.google.com/apikey",
            "gemini-2.5-flash",
        ),
        Provider(
            "xai",
            "xAI",
            "Grok",
            "openai",
            "api.x.ai",
            443,
            "HTTPS",
            "/v1",
            True,
            "xai-",
            "https://console.x.ai",
            "grok-4",
        ),
        Provider(
            "meta",
            "Meta",
            "Llama",
            "openai",
            "api.llama.com",
            443,
            "HTTPS",
            "/compat/v1",
            True,
            "LLM|",
            "https://llama.developer.meta.com",
            "Llama-4-Maverick-17B-128E-Instruct-FP8",
        ),
        Provider(
            "ollama",
            "Ollama",
            "local models",
            "openai",
            "127.0.0.1",
            11434,
            "HTTP",
            "/v1",
            False,
            "",
            "https://ollama.com/download",
            "qwen3:8b",
            own_host=True,
            ollama=True,
            key_label="Proxy token (only if a proxy in front of Ollama asks for one)",
        ),
        Provider(
            "ollama_cloud",
            "Ollama Cloud",
            "cloud models",
            "openai",
            "ollama.com",
            443,
            "HTTPS",
            "/v1",
            True,
            "",
            "https://ollama.com/settings/keys",
            "gpt-oss:120b",
            ollama=True,
        ),
    )
}


# The agents' configuration names the `openai` adapter's providers without importing this module.
assert tuple(p.id for p in PROVIDERS.values() if p.adapter == "openai") == OPENAI_PROVIDERS


#: What a container runtime leaves at the root: Docker's mark, then Podman's.
CONTAINER_MARKS = hostnet.CONTAINER_MARKS
#: The host a container reaches the machine it runs on by — `docker-compose.yml` maps it.
HOST_FROM_CONTAINER = "host.docker.internal"
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


def in_container() -> bool:
    """Does this process run in a container? There, 127.0.0.1 is the container itself, not the
    machine a local Ollama runs on (ADR #478)."""
    return hostnet.in_container()


def loopback_hint(host: str) -> str:
    """The sentence a failed call to a local model server needs when it pointed at the container
    itself; empty otherwise."""
    if host.strip("[]").lower() not in _LOOPBACK or not in_container():
        return ""
    return (
        f" NetCoreNOC runs in a container, where {host} is the container itself: point it at "
        f"{HOST_FROM_CONTAINER} (docker-compose.yml maps it to the host) or the host's address."
    )


#: Where a local Ollama usually answers, in the order they are tried (ADR #487) — the list
#: AnythingLLM's auto-detection uses, plus a compose service called `ollama` and the container's
#: own gateway. Port 11434 is Ollama's default.
OLLAMA_PORT = 11434
_OLLAMA_HOSTS = ("127.0.0.1", HOST_FROM_CONTAINER, "ollama", "172.17.0.1")


def _default_gateway() -> str | None:
    """The default route's gateway on Linux (in a container: the host side of its bridge)."""
    return hostnet.default_gateway()


def container_gateway() -> str | None:
    """The address Docker's port proxy gives every datagram sent to a published port from the host
    (the bridge's gateway, ADR #531) — or None outside a container."""
    return _default_gateway() if in_container() else None


def ollama_candidates() -> list[tuple[str, int]]:
    """Every address a local Ollama is tried at by "Detect" — fixed, never typed by a caller."""
    hosts = list(_OLLAMA_HOSTS)
    gateway = _default_gateway()
    if gateway and gateway not in hosts:
        hosts.append(gateway)
    return [(h, OLLAMA_PORT) for h in hosts]


#: The bridge `docker-compose.yml` names (ADR #550), so a host firewall rule can name it: a
#: user-defined network is otherwise ``br-`` and twelve characters that change when it is made.
COMPOSE_BRIDGE = "netcorenoc0"


def ollama_cause(missed: list[dict[str, str]]) -> str:
    """Why no Ollama answered, from why each address did not (`llm_http.ollama_probe`): ``firewall``
    when the host — through ``host.docker.internal``, the Docker bridge or the container's gateway —
    dropped the connection, ``loopback`` when it refused it (Ollama listens on 127.0.0.1 only, or
    is not running), else ``absent``. The console says what to change for each (ADR #550)."""
    host_side = {HOST_FROM_CONTAINER, "172.17.0.1", _default_gateway() or ""} - {""}
    whys = {m["why"] for m in missed if m.get("host") in host_side}
    if "timeout" in whys:
        return "firewall"
    if "refused" in whys:
        return "loopback"
    return "absent"


def by_kind(kind: str) -> Provider | None:
    """The provider whose key a credential of ``kind`` is, or None for a device credential."""
    return next((p for p in PROVIDERS.values() if p.kind == kind), None)


def _prefixes(provider: Provider) -> tuple[str, ...]:
    return tuple(h.strip() for h in provider.key_hint.split(" or ") if h.strip())


def check_key(kind: str, key: str) -> None:
    """Refuse a key that is plainly **another** cloud provider's (ADR #530).

    A key is bound to its provider's host (:func:`check_endpoint`), so a Google key stored under
    xAI would travel to api.x.ai with every call: a credential handed to a third party. The lab did
    it with one misplaced click. A provider's *own* prefix is never required — formats change (AI
    Studio's keys began ``AIza``; newer ones ``AQ.``) — but a key that begins as another provider's
    is refused, the longest prefix deciding (``sk-ant-`` is Anthropic's, not OpenAI's ``sk-``). The
    message names the provider, never the key."""
    provider = by_kind(kind)
    if provider is None or provider.own_host or not key:
        return
    matches = [
        (len(prefix), other)
        for other in PROVIDERS.values()
        if not other.own_host
        for prefix in _prefixes(other)
        if key.startswith(prefix)
    ]
    if not matches:
        return
    owner = max(matches, key=lambda m: m[0])[1]
    if owner.id != provider.id:
        raise ProviderError(
            f"api_key: this key is {owner.label}'s, and {provider.label} would be sent it — "
            f"connect it under {owner.label}"
        )


def check_endpoint(kind: str, host: str, port: int) -> None:
    """Refuse to bind a cloud provider's key anywhere but its own API."""
    provider = by_kind(kind)
    if provider is None or provider.own_host:
        return
    if host != provider.host or int(port) != provider.port:
        raise ProviderError(
            f"host: a key for {provider.label} works only at {provider.host}:{provider.port}"
        )


def api_root(host: str, port: int, scheme: str) -> str:
    """The server's root URL for ``host``:``port`` (Ollama's native API lives there)."""
    proto = "https" if scheme.upper() == "HTTPS" else "http"
    default = (proto == "https" and port == 443) or (proto == "http" and port == 80)
    where = host if default else f"{host}:{port}"
    if ":" in host and not host.startswith("["):
        where = f"[{host}]" if default else f"[{host}]:{port}"
    return f"{proto}://{where}"


def base_url(provider: Provider, host: str, port: int, scheme: str) -> str:
    """Where the provider's API answers, for a credential bound to ``host``:``port``."""
    return api_root(host, port, scheme) + provider.base_path


def describe() -> list[dict[str, object]]:
    """The providers as the console's cards and the hiring form read them."""
    return [
        {
            "id": p.id,
            "label": p.label,
            "product": p.product,
            "kind": p.kind,
            "adapter": p.adapter,
            "host": p.host,
            "port": p.port,
            "scheme": p.scheme,
            "key_required": p.key_required,
            "key_hint": p.key_hint,
            "key_url": p.key_url,
            "example_model": p.example_model,
            "own_host": p.own_host,
            "ollama": p.ollama,
            "key_label": p.key_label,
            "models": list(MODELS) if p.adapter == "claude" else [],
        }
        for p in PROVIDERS.values()
    ]
