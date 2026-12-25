"""One set of versions, tested and shipped: `uv.lock` and what installs from it (ADR #560).

Without a lock the image resolved the newest release of everything on the day it was built, so the
packages CI had tested were not necessarily the ones a customer ran, and nothing named them.
"""

from __future__ import annotations

import re
import tomllib
from typing import Any

import paths

_LOCK = paths.REPO_ROOT / "uv.lock"


def _toml(name: str) -> dict[str, Any]:
    return tomllib.loads((paths.REPO_ROOT / name).read_text(encoding="utf-8"))


def _packages() -> dict[str, dict[str, Any]]:
    return {package["name"]: package for package in _toml("uv.lock")["package"]}


def _requirement(name: str, specifier: str, extra: str | None) -> tuple[str, str, str | None]:
    return name.lower().replace("_", "-"), specifier.replace(" ", ""), extra


def test_the_lock_was_written_for_this_pyproject() -> None:
    """`uv lock --check` without the network: every declared requirement, with its floor and its
    extra, is what the lock recorded. `make install` and the image refuse a stale one too."""
    project = _toml("pyproject.toml")["project"]
    declared = {(None, r) for r in project["dependencies"]}
    for extra, requirements in project["optional-dependencies"].items():
        declared |= {(extra, r) for r in requirements}
    parsed = set()
    for extra, requirement in declared:
        match = re.fullmatch(r"([A-Za-z0-9._-]+)(?:\[[a-z,]+\])?(.*)", requirement)
        assert match, requirement
        parsed.add(_requirement(match[1], match[2], extra))
    locked = set()
    for entry in _packages()["netcorenoc"]["metadata"]["requires-dist"]:
        marker = re.search(r"extra == '([a-z]+)'", entry.get("marker", ""))
        locked.add(_requirement(entry["name"], entry["specifier"], marker[1] if marker else None))
    assert parsed == locked, f"run `make lock`: {sorted(map(str, parsed ^ locked))}"


def test_every_locked_file_comes_from_pypi_with_its_hash() -> None:
    for name, package in _packages().items():
        if name == "netcorenoc":
            continue
        assert package["source"] == {"registry": "https://pypi.org/simple"}, name
        files = [*package.get("wheels", []), *filter(None, [package.get("sdist")])]
        assert files, f"{name} has no file in the lock"
        assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", f["hash"]) for f in files), name


def test_the_trap_decoder_is_declared_and_past_its_published_denials_of_service() -> None:
    """`pyasn1` decodes what any host can send to UDP 162. Its 2026 advisories are crafted BER that
    exhausts memory or recursion; 0.6.5 is the first release without one."""
    dependencies = _toml("pyproject.toml")["project"]["dependencies"]
    assert "pyasn1>=0.6.5" in dependencies
    assert tuple(map(int, _packages()["pyasn1"]["version"].split("."))) >= (0, 6, 5)


def test_the_image_and_ci_install_from_the_lock_with_one_uv() -> None:
    dockerfile = (paths.REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    makefile = (paths.REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    ci = (paths.REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "uv export --quiet --locked" in dockerfile
    assert "--require-hashes" in dockerfile
    assert "uv sync --quiet --locked" in makefile
    assert "pip install -e" not in ci, "a CI job that resolves its own versions tests other ones"
    pinned = re.search(r"^ARG UV_VERSION=(\S+)$", dockerfile, re.MULTILINE)
    recipe = re.search(r"^UV := (\S+)$", makefile, re.MULTILINE)
    assert pinned and recipe and pinned[1] == recipe[1] == _packages()["uv"]["version"]
