"""A document's text as plain data, with the line each part stands on (ADR #579).

YAML because people write it by hand — comments, and texts of several lines — and JSON because it is
the same thing to this reader. It accepts the part of YAML the two share and nothing more:

* **no alias** (``*name``): a few lines of them unfold into gigabytes;
* **no tag** (``!!python/…``): a document names data, never a type to build;
* **a key once**: the second would silently win;
* ``on``, ``yes`` and ``no`` are words. YAML 1.1 reads them as true and false, and ``on:`` is where
  a plugin says what it reacts to.

Nothing is constructed by the library: it only gives the nodes, and :func:`read` turns them into
texts, numbers, lists and mappings. Pure.
"""

from __future__ import annotations

import re
from typing import Any, ClassVar

import yaml

__all__ = ["MAX_TEXT", "DocumentError", "Lines", "read"]

MAX_TEXT = 64 * 1024
MAX_DEPTH = 16
_TAG = "tag:yaml.org,2002:"
#: The line each part of a document stands on, by its path (``actions.send.request``).
Lines = dict[str, int]


class DocumentError(ValueError):
    """A document that cannot be read or kept: what is wrong, and where."""

    def __init__(self, text: str, *, line: int | None = None, path: str = "") -> None:
        super().__init__(f"{path}: {text}" if path else text)
        self.line = line


class _Loader(yaml.SafeLoader):  # type: ignore[misc]  # PyYAML ships no types
    yaml_implicit_resolvers: ClassVar[dict[str, Any]] = {}
    depth = 0

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):
            mark = self.peek_event().start_mark
            raise DocumentError("an alias (*name) is not read: write it out", line=mark.line + 1)
        self.depth += 1
        if self.depth > MAX_DEPTH:
            line = self.peek_event().start_mark.line + 1
            raise DocumentError(f"nested deeper than {MAX_DEPTH} levels", line=line)
        node = super().compose_node(parent, index)
        self.depth -= 1
        return node


for _kind, _pattern, _first in (
    ("bool", r"true|false", "tf"),
    ("null", r"null|~|", ["n", "~", ""]),
    ("int", r"-?(?:0|[1-9][0-9]{0,17})", "-0123456789"),
    ("float", r"-?[0-9]{1,17}\.[0-9]{1,17}", "-0123456789"),
):
    _Loader.add_implicit_resolver(_TAG + _kind, re.compile(f"^(?:{_pattern})$"), list(_first))


def _scalar(node: yaml.ScalarNode) -> Any:
    text = str(node.value)
    match node.tag.removeprefix(_TAG):
        case "str":
            return text
        case "bool":
            return text == "true"
        case "null":
            return None
        case "int":
            return int(text)
        case "float":
            return float(text)
    raise DocumentError(f"the tag {node.tag} is not read", line=node.start_mark.line + 1)


def _build(node: yaml.Node, path: str, lines: Lines) -> Any:
    line = lines[path] = node.start_mark.line + 1
    under = f"{path}." if path else ""
    if isinstance(node, yaml.ScalarNode):
        return _scalar(node)
    if node.tag not in (f"{_TAG}map", f"{_TAG}seq"):
        raise DocumentError(f"the tag {node.tag} is not read", line=line)
    if isinstance(node, yaml.SequenceNode):
        return [_build(item, f"{under}{i}", lines) for i, item in enumerate(node.value)]
    out: dict[str, Any] = {}
    for name, value in node.value:
        at = name.start_mark.line + 1
        if not isinstance(name, yaml.ScalarNode):
            raise DocumentError("a key is a word", line=at)
        key = str(name.value)
        if key in out:
            raise DocumentError(f"{key!r} is there twice", line=at, path=path)
        out[key] = _build(value, f"{under}{key}", lines)
        lines[f"{under}{key}"] = at
    return out


def read(text: str) -> tuple[Any, Lines]:
    """The document's data and its lines; :class:`DocumentError` with the line at fault."""
    if len(text.encode()) > MAX_TEXT:
        raise DocumentError(f"longer than {MAX_TEXT // 1024} KiB")
    loader = None
    try:
        loader = _Loader(text)
        node = loader.get_single_node()
        if node is None:
            raise DocumentError("it is empty")
        lines: Lines = {}
        return _build(node, "", lines), lines
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark
        said = str(exc.problem or "it cannot be read")
        if "got '?'" in said:
            said = 'between braces, a key ending in ? is written in quotes: {"key?": …}'
        raise DocumentError(said, line=None if mark is None else mark.line + 1) from None
    except yaml.YAMLError:
        raise DocumentError("it holds a character that cannot be read") from None
    finally:
        if loader is not None:
            loader.dispose()
