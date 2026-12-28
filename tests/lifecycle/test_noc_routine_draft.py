"""ADR #539: a routine's draft — the merge patch that changes it, and what a draft may be.

The merge is RFC 7396's, checked against the RFC's own examples (Appendix A); the rest is what a
draft adds: a patch nested past any routine is refused before it is merged, and a draft is one
JSON object no larger than a routine.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from netcorenoc.engine.noc import routine_draft, routine_examples
from netcorenoc.engine.noc.playbook import MAX_DOCUMENT
from netcorenoc.engine.noc.routine_draft import DraftError, draft_text, merge_patch

#: RFC 7396, Appendix A: original, patch, result.
APPENDIX_A: list[tuple[Any, Any, Any]] = [
    ({"a": "b"}, {"a": "c"}, {"a": "c"}),
    ({"a": "b"}, {"b": "c"}, {"a": "b", "b": "c"}),
    ({"a": "b"}, {"a": None}, {}),
    ({"a": "b", "b": "c"}, {"a": None}, {"b": "c"}),
    ({"a": ["b"]}, {"a": "c"}, {"a": "c"}),
    ({"a": "c"}, {"a": ["b"]}, {"a": ["b"]}),
    ({"a": {"b": "c"}}, {"a": {"b": "d", "c": None}}, {"a": {"b": "d"}}),
    ({"a": [{"b": "c"}]}, {"a": [1]}, {"a": [1]}),
    (["a", "b"], ["c", "d"], ["c", "d"]),
    ({"a": "b"}, ["c"], ["c"]),
    ({"a": "foo"}, None, None),
    ({"a": "foo"}, "bar", "bar"),
    ({"e": None}, {"a": 1}, {"e": None, "a": 1}),
    ([1, 2], {"a": "b", "c": None}, {"a": "b"}),
    ({}, {"a": {"bb": {"ccc": None}}}, {"a": {"bb": {}}}),
]


@pytest.mark.parametrize(("original", "patch", "result"), APPENDIX_A)
def test_the_merge_is_rfc_7396s(original: Any, patch: Any, result: Any) -> None:
    before = copy.deepcopy(original), copy.deepcopy(patch)
    assert merge_patch(original, patch) == result
    assert (original, patch) == before, "neither argument is changed"


def test_one_steps_command_is_changed_without_sending_the_routine() -> None:
    tree = copy.deepcopy(routine_examples.ZAYO_PORT)
    command = "xcvrs show xcvr {xcvr} detail"
    merged = merge_patch(tree, {"steps": {"read": {"do": {"ssh": {"command": command}}}}})
    assert merged["steps"]["read"]["do"]["ssh"]["command"] == command
    rest = {k: v for k, v in merged["steps"].items() if k != "read"}
    assert rest == {k: v for k, v in tree["steps"].items() if k != "read"}
    assert merged["inputs"] == tree["inputs"] and merged["start"] == tree["start"]


def test_a_patch_nested_past_any_routine_is_refused() -> None:
    deep: dict[str, Any] = {}
    node = deep
    for _ in range(routine_draft.MAX_DEPTH + 2):
        node["x"] = {}
        node = node["x"]
    with pytest.raises(DraftError, match="nested more than"):
        merge_patch({}, deep)
    shallow: dict[str, Any] = {"x": {"y": {"z": 1}}}
    assert merge_patch({}, shallow) == shallow


def test_a_draft_is_one_object_no_larger_than_a_routine() -> None:
    assert draft_text({"b": 1, "a": "é"}) == '{"a":"é","b":1}', "canonical, as a routine is stored"
    with pytest.raises(DraftError, match="JSON object"):
        draft_text(["a"])
    with pytest.raises(DraftError, match="over 64 KiB"):
        draft_text({"description": "x" * MAX_DOCUMENT})
    # An invalid routine is still a draft: it is kept so the next check can fix it.
    assert draft_text({"name": ""}) == '{"name":""}'
