# 537. An agent's run spends its tokens on the case, not on its prompt

Release: v0.31.0

- **Context**: the owner asked for fewer tokens per agent run (130 000 to 165 000 at the time),
  the provider's cache used well and the spend managed, after Paperclip and the practice of the
  day. Measured on the lab's Gemini agent (Gemini 3.5 Flash-Lite through AI Studio's
  OpenAI-compatible API): before the conversation, every turn sent **10 593 tokens** — the NOC's
  rules (~2 000) and fifty tool definitions (34 107 characters, ~8 500) — and a run took 8 to 14
  turns, so it read 60 000 to 340 000 tokens, three in four of them that prefix again. Each run
  opened with `noc_me`, then the case, its alarms and its feed, one turn each. Gemini's implicit
  cache served the prefix, unreliably (one of three identical calls in a probe), and the `openai`
  adapter counted every cached token as a fresh one.
- **Decision** (`api/agents/agent_context.py`, for both in-process adapters):
  1. **Lean definitions** (`mcp_tools`): no `title` FastAPI derives from a field's name, no null
     `default`, an optional nullable field as its type alone, and each tool described by its
     docstring's first paragraph — the rest of a docstring is for the API's readers. MCP clients
     get the same listing; the tools, names and arguments are unchanged.
  2. **A toolset, not every tool** — tool search, after Anthropic's tool search tool and OpenAI's
     deferred tools, done in the loop so it works on any Chat Completions provider: four groups
     most runs never use (`DEFERRED`: routines, the organization, the NOC at large, maintenance
     windows) are loaded with `noc_load_tools`, and shown after the core so no definition sent
     before moves: a load changes the tool list once, so the cache misses once after it and then
     holds, rather than at every turn. A deferred tool called by name runs — its key may
     call it — and its group is shown from then on. An advisor starts with the organization. The
     system prompt names the groups: seen live, a model shown only the loader did not load the
     group a person asked it to use (run 35), and did with the line (runs 38, 39).
  3. **Fewer turns**: who the agent is opens its prompt (`GUIDE_START` replaces "call `noc_me`
     first" for an agent the appliance runs), and the rules ask for the case, its alarms and its
     feed in one turn. The prompt changes only with the agent, so it is cacheable across runs.
  4. **Old answers cleared** (observation masking): the newest five tool results stay whole;
     older ones are replaced by a line naming the tool once together they reach 12 000
     characters — one cut, so the cache misses once and not every turn. Masking matched LLM
     summarization at half the cost in "The Complexity Trap" (2025), and the last five tool calls
     were the best window in "Less Context, Better Agents" (2026).
  5. **A budget per run**, after Paperclip's hard stops: `max_run_tokens` (default 300 000, 20 000
     to 5 000 000), the model told to finish at 80 % and the run ended, failed and not resumed, at
     the limit. 200 000 was tried first and stopped a routine run live right after its last post.
  6. **What the cache served is recorded** (`noc_agent_run.cached_tokens`, migration `0056`): the
     OpenAI-compatible `usage.prompt_tokens_details.cached_tokens` (OpenAI, Gemini, xAI) and
     Anthropic's cache reads, shown on the run. An OpenAI-compatible agent's admin may set a cached
     price; unset, a cached token costs what any input token does — a budget never stops later.
  7. **A resumed run is told the mention it was woken for** while the agent has not answered it on
     the feed — found live: a mention's run cut short by a busy provider (HTTP 503) was resumed
     without the post, and did the case's routine work instead (run 37).
- **Measured after** (same lab, same model): the prefix is **7 033 tokens** (−34 %); a short
  request ("the alarms, in three lines, change nothing") took **55 530** tokens and 5 tools,
  against 64 018 and 7 before, the three reads in one turn and no `noc_me`; **50 % to 68 %** of
  every run's input came from Gemini's cache. A routine written, checked, stored and run took
  132 786 + 204 659 tokens across two runs split by a 503, against 170 320 in one before, and
  then, on the final image, **119 055** in one run (61 % from the cache, the routines group
  loaded in its first turn, older answers cleared once). The spread is the model's own: it
  checked the routine six times in the first try and twice in the last, each check with the
  whole document, and nothing here shortens that. A case assigned to the agent took 56 075
  tokens (54 % cached).
- **Not done**: Gemini's explicit cache (`cachedContents`), a stored, billed-by-the-hour resource
  per agent, while the implicit one serves half to two thirds; summarizing the history, which
  masking makes unnecessary at these lengths; and running the opening reads for the model as
  synthetic tool calls, since Gemini 3 refuses a function call in the current turn without its
  thought signature, and putting them in the first message would raise a device's and a
  customer's text to the user's role (G6).
- **Consequences**: `tests/api/agents/test_agent_context.py` (definitions, toolset, masking,
  pricing, the budget, and two scripted runs), the resumed mention in
  `tests/api/cases/test_noc_mentions.py`, and the Claude adapter's cache reads in
  `tests/api/agents/test_noc_agent_loop.py`. One migration; the agent's Run settings gain "Most
  tokens per run" and a cached price; the src and console pins move.
