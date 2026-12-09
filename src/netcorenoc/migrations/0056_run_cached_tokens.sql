-- 0056: what a provider's prompt cache served an agent's run (ADR #537). Forward-only; existing
-- runs read 0, which is what was recorded for them: their cached tokens were not told apart.
--
-- A run's `input_tokens` stays every token its model read; `cached_tokens` is how many of them the
-- provider served from its prompt cache — Anthropic's cache reads, or what an OpenAI-compatible
-- provider reports as `usage.prompt_tokens_details.cached_tokens` (OpenAI, Gemini, xAI). Their
-- share is how well an agent's prompt is kept the same from turn to turn and from run to run.

ALTER TABLE noc_agent_run
    ADD COLUMN cached_tokens bigint NOT NULL DEFAULT 0
        CONSTRAINT noc_agent_run_cached_tokens_check
        CHECK (cached_tokens >= 0 AND cached_tokens <= input_tokens);

COMMENT ON COLUMN noc_agent_run.cached_tokens IS 'Of input_tokens, how many the provider served from its prompt cache (ADR #537).';
