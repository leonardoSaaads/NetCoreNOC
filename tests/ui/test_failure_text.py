"""A refusal is always shown as a sentence (F149, ADR #531).

The QA lab created a person without a password from the editor's second tab: the server answered
*422* with FastAPI's ``detail`` — a **list of objects** — and the screen rendered ``error.detail``
itself. Preact drops an object child without a word, so the form showed nothing: no error, no
hint. Thirty-six screens did the same. ``api.js`` had flattened the list into ``message`` since
v0.21.1; the screens simply did not read it. Now every screen words a failure through
``failureText``, and nothing outside ``api.js`` reads an error's raw ``detail``.
"""

from __future__ import annotations

import json
import re
import subprocess  # nosec B404 - runs node, a fixed binary, on a fixed script
from pathlib import Path

import paths
from domdriver import requires_node

UI = paths.SRC / "netcorenoc" / "ui" / "app"
API = UI / "core" / "api.js"

# An error object's raw `detail`, read by a screen instead of `failureText(...)`.
RAW_DETAIL = re.compile(r"\b(?:error|err|outcome|r\.error)\.detail\b")

SCRIPT = """
import { ApiError, failureText } from %s;
const cases = [
  failureText(new ApiError(422, [
    { loc: ["body", "password"], msg: "String should have at least 1 character" },
  ])),
  failureText(new ApiError(409, "a closed case is frozen")),
  failureText(new ApiError(401, ""), "That code was not accepted."),
  failureText(new ApiError(500, "")),
  failureText(new TypeError("Failed to fetch")),
  failureText(null),
];
console.log(JSON.stringify(cases));
"""


@requires_node
def test_a_validation_failure_is_worded_not_dropped(tmp_path: Path) -> None:
    script = tmp_path / "failure.mjs"
    script.write_text(SCRIPT % json.dumps(API.as_uri()))
    out = subprocess.run(  # nosec B603 B607 - node on a script this test wrote
        ["node", str(script)], capture_output=True, text=True, check=True, timeout=30
    ).stdout
    assert json.loads(out) == [
        "password: String should have at least 1 character",
        "a closed case is frozen",
        "That code was not accepted.",
        "The appliance refused this (HTTP 500).",
        "Failed to fetch",
        "No reason was given.",
    ]


def test_no_screen_renders_an_errors_raw_detail() -> None:
    screens = sorted(UI.rglob("*.js"))
    assert len(screens) > 50, f"found {len(screens)} modules under {UI}: the scan saw nothing"
    offenders = [
        f"{path.relative_to(UI)}:{n}: {line.strip()}"
        for path in screens
        if path != API
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if RAW_DETAIL.search(line)
    ]
    assert offenders == [], "word a failure with failureText(error):\n" + "\n".join(offenders)
