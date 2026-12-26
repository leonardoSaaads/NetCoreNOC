# 471. AI providers' keys in the vault, and agents on any OpenAI-compatible API

Release: v0.31.0

- **Decision** (`engine/noc/providers.py`, `engine/noc/kinds.py`, `engine/noc/llm_http.py`,
  `api/agent_tools.py`, `api/agent_openai.py`, `api/routes/providers.py`, migration 0038,
  `ui/app/brands.js`, `ui/app/views/parts/aiproviders.js`): each AI provider — **Anthropic, OpenAI,
  Google AI Studio, xAI, Meta, Ollama** — is a credential kind of the vault's `ai` group whose one
  field is the API key, sealed twice like every credential. **A cloud provider's key goes only to
  its own API** (its host and port are fixed); a local Ollama's goes where its owner says and needs
  none. A custodian lists the models a key may use, asked of the provider with the key — an audit
  row `noc.secret.use`. Agents gain the **`openai` adapter**: the appliance runs the agent against
  an OpenAI-compatible Chat Completions endpoint with its MCP tools, exactly as the `claude` adapter
  does with the Anthropic SDK. **Agents never hold a key**: both keys of a run (the agent's token
  and the provider's) are opened in process, and opening the provider's is an audit row under the
  agent's token, naming the credential and the run — who stored it, who read it and which bot used
  it are three rows of one log. The HTTP client follows no redirect and speaks only http(s).
  Providers are drawn with their own marks (Lobe Icons, MIT; Simple Icons, CC0 — `NOTICE`).
- **Reason**: the owner asked for keys for the agents apart from the devices' credentials, each
  provider recognisable, Ollama local and easy, and for agents to reach only tokens, never secrets.
