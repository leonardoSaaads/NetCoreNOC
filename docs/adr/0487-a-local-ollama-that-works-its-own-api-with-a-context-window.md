# 487. A local Ollama that works: its own API with a context window, found and tried

Release: v0.31.0

- **Context**: the owner's agents on a local Ollama answered but did not act, while AnythingLLM
  on the same model worked. The agent loop reached Ollama through its OpenAI-compatible endpoint,
  which **cannot set the context window**: Ollama used its default (2–4k tokens) and silently cut
  the start of a prompt several times longer — the instructions and the NOC's tool definitions.
- **Decision** (`engine/noc/ollama_chat.py`, `engine/noc/llm_http.py`): an Ollama turn goes to its
  native `POST /api/chat` with `options.num_ctx` (16 384 unless the agent's admin chose 8k, 32k or
  64k), `keep_alive` (the model stays loaded between a case's turns) and the tools in Ollama's
  format; the answer is turned back into the Chat Completions shape, so the loop is the same for
  every provider.
- **Decision** (`GET /api/noc/providers/ollama/detect`): **Detect**, as AnythingLLM does — the
  appliance tries the addresses a local Ollama usually answers at (this host,
  `host.docker.internal`, a compose service `ollama`, the Docker bridge, the container's gateway) and
  lists what answered, version and models. The list is the appliance's own: nothing a caller types
  is dialled. When nothing answers, the panel says the three things to check.
- **Decision** (`POST /api/noc/secrets/{id}/try`): **Try**, per model — one short timed turn with
  one tool: did it answer, did it call the tool, in how many seconds. Audited as `noc.secret.use`.
- **Reason**: a local model should be as easy here as elsewhere, and "answers but never acts" was
  a context window, not the model.
