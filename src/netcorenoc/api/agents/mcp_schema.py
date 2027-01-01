"""A route's OpenAPI entry as a model reads it (ADRs #466, #537): one flat schema with every
`$ref` in its place, nothing FastAPI derives from a name, and one sentence of what the route does;
and its answer, without what a model has no use for.

Split from `mcp_tools.py`, which is the table of the tools. Pure functions of a document.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

__all__ = ["brief", "facts", "lean", "resolve"]

#: What an answer carries for a screen alone, by tool. A situation's is how each pair of its alarms
#: was scored: three fifths of it, and enough to push its case past what a model is sent.
FOR_SCREENS = {
    "get_situation": frozenset({"links", "link_terms", "threshold", "score_scale", "decider"})
}


def facts(tool: str, answer: Any) -> Any:
    """A tool's answer as a model reads it: a row of a list says only what it has, and what is for
    a screen is left out. A field of the answer itself stays when it is empty: *no owner* is news.
    """
    if isinstance(answer, dict):
        skip = FOR_SCREENS.get(tool, frozenset())
        return {key: _rows(value) for key, value in answer.items() if key not in skip}
    return _rows(answer)


def _rows(node: Any) -> Any:
    if isinstance(node, dict):
        return {key: _rows(value) for key, value in node.items()}
    if not isinstance(node, list):
        return node
    return [
        {key: _rows(value) for key, value in row.items() if value is not None}
        if isinstance(row, dict)
        else _rows(row)
        for row in node
    ]


def lean(node: Any) -> Any:
    """A schema as a model needs it (ADR #537): no derived `title`, no null `default`, and an
    optional nullable field (`anyOf [T, null]` with a null default) as its type alone."""
    if isinstance(node, list):
        return [lean(v) for v in node]
    if not isinstance(node, dict):
        return node
    if "default" in node and node["default"] is None and "anyOf" in node:
        kinds = [a for a in node["anyOf"] if a != {"type": "null"}]
        if len(kinds) == 1 and isinstance(kinds[0], dict):
            rest = {k: v for k, v in node.items() if k not in ("anyOf", "default")}
            return lean({**kinds[0], **rest})
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key == "properties" and isinstance(value, dict):
            # Field names, not schema keywords: a field may well be called `title`.
            out[key] = {name: lean(schema) for name, schema in value.items()}
        elif key != "title" and not (key == "default" and value is None):
            out[key] = lean(value)
    return out


def brief(operation: Mapping[str, Any]) -> str:
    """The docstring's first paragraph, on one line."""
    doc = str(operation.get("description") or operation.get("summary", "")).strip()
    return " ".join(doc.split("\n\n", 1)[0].split())


def resolve(node: Any, components: Mapping[str, Any], depth: int = 0) -> Any:
    """Inline every `$ref` (a model reads one schema); deep enough for this API's models."""
    if depth > 12:
        return {}
    if isinstance(node, dict):
        if "$ref" in node:
            name = str(node["$ref"]).rsplit("/", 1)[-1]
            return resolve(copy.deepcopy(components.get(name, {})), components, depth + 1)
        return {k: resolve(v, components, depth + 1) for k, v in node.items()}
    if isinstance(node, list):
        return [resolve(v, components, depth + 1) for v in node]
    return node
