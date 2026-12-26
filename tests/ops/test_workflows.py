"""GitHub Actions hygiene lint (v0.5.0), stdlib-only and dev-only.

The committed workflows are safe by construction: every referenced action is pinned by a full commit
SHA (never a floating tag), every workflow declares a least-privilege ``permissions:`` block, and
what publishes is this repository's own scripts, not an action that would hold the credentials. What
the release workflow may do, job by job: ``tests/repo/test_release.py`` (ADR #569).

Parsing is deliberately text-based (comment lines ignored) so the lint needs no YAML dependency.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import paths

REPO_ROOT = paths.REPO_ROOT
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

_USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(?P<action>[^@\s]+)@(?P<ref>\S+)")
_SHA = re.compile(r"^[0-9a-f]{40}$")
# Actions that publish with credentials handed to them: none is used (ADR #569).
_PUBLISHING = ("pypi-publish", "docker/login-action", "docker/build-push-action", "cosign")


def _workflows() -> list[Path]:
    return sorted(WORKFLOW_DIR.glob("*.yml")) + sorted(WORKFLOW_DIR.glob("*.yaml"))


def _active_uses(path: Path) -> list[tuple[int, str, str]]:
    """(lineno, action, ref) for every non-comment ``uses:`` line."""
    out: list[tuple[int, str, str]] = []
    for i, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if raw.lstrip().startswith("#"):
            continue  # commented-out example (e.g. the opt-in publish steps)
        m = _USES.match(raw)
        if m:
            out.append((i, m.group("action"), m.group("ref")))
    return out


def test_workflows_exist() -> None:
    assert _workflows(), "no workflows found — this lint would be vacuous"


@pytest.mark.parametrize("wf", _workflows(), ids=lambda p: p.name)
def test_every_action_is_pinned_by_commit_sha(wf: Path) -> None:
    unpinned = [
        f"{wf.name}:{ln} {action}@{ref}"
        for ln, action, ref in _active_uses(wf)
        if not _SHA.match(ref)
    ]
    assert not unpinned, "GitHub Actions must be pinned by 40-char commit SHA:\n  " + "\n  ".join(
        unpinned
    )


@pytest.mark.parametrize("wf", _workflows(), ids=lambda p: p.name)
def test_every_workflow_declares_permissions(wf: Path) -> None:
    active = [
        line
        for line in wf.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    ]
    assert any(re.match(r"^\s*permissions:", line) for line in active), (
        f"{wf.name} must declare a least-privilege permissions: block"
    )


@pytest.mark.parametrize("wf", _workflows(), ids=lambda p: p.name)
def test_no_active_publishing_step(wf: Path) -> None:
    """Publishing is `release.yml`'s own steps: the tools they run are pinned, and in the tree."""
    offenders = [
        f"{wf.name}:{ln} {action}"
        for ln, action, _ in _active_uses(wf)
        if any(marker in action for marker in _PUBLISHING)
    ]
    assert not offenders, "no action that publishes for us is used:\n  " + "\n  ".join(offenders)


@pytest.mark.parametrize("wf", _workflows(), ids=lambda p: p.name)
def test_what_is_handed_the_docker_socket_is_named_by_digest(wf: Path) -> None:
    """The socket is the whole runner, and in `release.yml` the run's token with it: a tag that
    moved would hand both to whoever moved it."""
    given = re.findall(r"-v /var/run/docker\.sock:\S+ (\S+)", wf.read_text(encoding="utf-8"))
    assert all(re.search(r"@sha256:[0-9a-f]{64}$", image) for image in given), given
