# 466. The MCP server: every tool is a route, called with the caller's own key

Release: v0.31.0

- **Decision** (`api/routes/mcp.py`, `api/mcp.py`, `api/mcp_tools.py`, `api/asgi_call.py`): `POST
  /api/mcp` speaks the Model Context Protocol over Streamable HTTP, **stateless** — one JSON-RPC
  message per POST answered in JSON, no session — at the handshake revisions 2024-11-05 to
  2025-11-25: `initialize`, `ping`, `tools/list`, `tools/call`, `prompts/list`, `prompts/get`
  (`noc_agent`: the agent's instructions, then the NOC's rules). Anything else is "method not
  found", which makes a newer client fall back to the handshake. **A tool is a route with a
  different envelope**: thirty-three routes an agent works through, each called in process through
  the ASGI application with the caller's own credentials — the perimeter, RBAC, scope, the write
  transaction and the audit row are the route's, and nothing is reimplemented. Each tool's input
  schema is the route's own (path, query and body, from the OpenAPI document, `$ref`s inlined), its
  description the handler's docstring, and `tools/list` shows a caller only the tools its
  capabilities reach. A refusal is a tool result with `isError` and the route's sentence; a device's
  output is said, beside it, to be data. A cross-site `Origin` is refused. Each call an agent makes
  is a step of its run — the one it was woken for, or one of its own that ends after five quiet
  minutes — with its arguments shown without leases, tokens, keys or passwords. Tested against the
  official MCP SDK over real HTTP.
- **Reason**: `docs/plans/noc-phase2.md` §3 proposed exactly this, and the owner made the MCP server
  this round's priority. In process rather than a separate server means one authorization, one
  audit, one place a tool can be wrong.
