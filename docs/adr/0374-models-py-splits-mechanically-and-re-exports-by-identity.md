# 374. `models.py` splits mechanically and re-exports by identity

Release: v0.21.0

- **The one-file claim stands.** SCOPE-0.7.2 §3.4's reason for keeping every request model in one
  file is that the boundary between untrusted bytes and a handler is easier to audit as one list
  than as fragments. A reviewer asking *"what can a caller send this appliance?"* still gets one
  import list and one set of names.
- **The split is the 400-line guard and nothing else.** The window surface is a third of a file on
  its own and `models.py` was already eleven lines from the ceiling.
- **By identity, never by copy**, asserted in `tests/test_maintenance_api.py` for the same reason
  `crosscutting/rbac/__init__.py` carries the same guard: a second definition of a request bound is
  a second place to change it, and the one that is forgotten is invisible until it is exploited.
- **The window surface is stricter than the rest, deliberately.** Phase 2 is an agent that cannot
  read a docstring and corrects its request from the error it gets back, so every refusal names the
  field and the rule, and every enum is a `Literal` so `/openapi.json` carries the permitted values
  rather than the word `string`. An MCP tool generated from a vague schema is a vague tool.
