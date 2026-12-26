# 472. What an agent costs: published prices, an owner's prices, budgets that stop it

Release: v0.31.0

- **Decision** (`engine/noc/agents.py`, `api/agent_tools.py`, `ui/app/views/parts/agentdash.js`,
  `ui/app/views/agents.js`): a run's cost is its tokens at its model's price per million —
  **Claude's published prices** for a `claude` agent (cache writes at 1.25 times the input price,
  cache reads at 0.1, as billed), **the prices its owner sets** for an `openai` one (input and
  output per million tokens, at most $1000), nothing for a local Ollama — and a model with no price
  is shown **unpriced**, never as free. As in Paperclip, each agent has a **monthly budget**: a run
  that reaches it stops, and the agent is paused with the reason until a person resumes it. The agents page sums
  the month (spend, runs, tokens) and shows each agent's spend against its budget; one agent's page
  draws its spend and its runs per day, in US cents so a small spend is not drawn as nothing.
- **Reason**: the owner asked whether the pricing was coherent and followed Paperclip's concepts:
  per-agent budgets that stop the agent, cost by agent and model, and a page that says what is
  spent and on what.
