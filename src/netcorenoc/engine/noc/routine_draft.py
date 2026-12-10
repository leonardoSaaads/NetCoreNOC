"""A routine's draft: the tree its author is checking, kept on the server (ADR #539).

An agent that wrote a routine sent the whole tree to every check and once more to store it; each
send is output it writes and input every later turn reads again. The check keeps what it checked
as a draft and answers its id: the next check sends only what changes, as a JSON merge patch
(:rfc:`7396`), and the write names the draft instead of carrying the tree.

A merge patch fits a routine's shape: its steps are an object keyed by name, so one step's command
is ``{"steps": {"read": {"do": {"ssh": {"command": "…"}}}}}``, a step removed is ``{"steps":
{"old": null}}`` and an array (a step's ``next``, a match's vendors) is replaced whole. What a
patch cannot say — a member set to null — a routine never holds: a null in it is no value at all.

Storage only, and nothing about what a routine may say: the draft is checked by
`engine/noc/playbook.py` as a routine sent whole is. This module is the merge, the draft's size
and how long and how many a draft is kept.
"""

from __future__ import annotations

import json
from typing import Any

from netcorenoc.engine.noc.playbook import MAX_DOCUMENT, canonical

__all__ = [
    "MAX_DEPTH",
    "MAX_DRAFTS",
    "TTL_S",
    "DraftError",
    "draft_text",
    "loads",
    "merge_patch",
]

#: The drafts one author keeps; the oldest beyond goes when another is written.
MAX_DRAFTS = 20
#: A draft untouched this long is gone: it is scratch, not a record.
TTL_S = 24 * 3600
#: Deeper than any routine is: a patch nested further is refused before it is merged.
MAX_DEPTH = 32


class DraftError(ValueError):
    """A draft or a patch that cannot be kept: the request is wrong, not the routine in it."""


def merge_patch(target: Any, patch: Any, depth: int = 0) -> Any:
    """`target` with `patch` applied — :rfc:`7396` §2, neither argument changed.

    An object patch merges member by member: null removes the member, an object merges into it,
    anything else (a string, a number, an array) replaces it. A patch that is not an object
    replaces the target whole."""
    if depth > MAX_DEPTH:
        raise DraftError(f"patch: nested more than {MAX_DEPTH} deep")
    if not isinstance(patch, dict):
        return patch
    merged = dict(target) if isinstance(target, dict) else {}
    for name, value in patch.items():
        if value is None:
            merged.pop(name, None)
        else:
            merged[name] = merge_patch(merged.get(name), value, depth + 1)
    return merged


def draft_text(document: Any) -> str:
    """The draft as it is stored: canonical JSON, an object, at most the routine's 64 KiB. A draft
    need not be a valid routine — it is kept so the next check can fix it — but it must be one
    object of that size, or there is nothing to fix."""
    if not isinstance(document, dict):
        raise DraftError("a routine is a JSON object; the patch made it something else")
    text = canonical(document)
    if len(text.encode()) > MAX_DOCUMENT:
        raise DraftError("the draft is over 64 KiB, the most a routine may be")
    return text


def loads(text: str) -> dict[str, Any]:
    """A stored draft, read back."""
    value = json.loads(text)
    assert isinstance(value, dict)
    return value
