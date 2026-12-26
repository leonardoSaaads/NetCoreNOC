"""Pre-tag release check: the version must agree across the places that declare it.

Verifies that ``[project].version`` in ``pyproject.toml``, ``__version__`` in
``src/netcorenoc/__init__.py``, the top version heading in ``CHANGELOG.md``, the Helm chart's
``version`` and ``appVersion`` (``deploy/helm/netcorenoc/Chart.yaml``, ADR #542) and the project's
own entry in ``uv.lock`` (`make lock`, ADR #560) are identical, so a release can never be tagged
with a mismatched version. Exits non-zero (naming the mismatch) if they disagree.
``tests/repo/test_structure.py::test_every_declared_version_is_one_the_release_check_reads``
searches the tree for version declarations and fails on one this file does not read (F73,
DECISIONS #230).

    python tools/release_check.py                 # before tagging
    python tools/release_check.py --tag v0.31.0   # release.yml: the tag says the same (#569)
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHART = "deploy/helm/netcorenoc/Chart.yaml"


def pyproject_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def lock_version() -> str:
    packages = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
    return next(str(p["version"]) for p in packages if p["name"] == "netcorenoc")


def package_version() -> str:
    text = (ROOT / "src" / "netcorenoc" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if match is None:
        raise SystemExit("could not find __version__ in src/netcorenoc/__init__.py")
    return match.group(1)


def changelog_version() -> str:
    """The first ``## [X.Y.Z]`` heading in CHANGELOG.md (an ``## [Unreleased]`` is skipped)."""
    for line in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^##\s*\[(\d+\.\d+\.\d+)\]", line.strip())
        if match:
            return match.group(1)
    raise SystemExit("could not find a '## [X.Y.Z]' heading in CHANGELOG.md")


def chart_versions() -> tuple[str, str]:
    """The chart's ``version`` and ``appVersion``: top-level keys of ``Chart.yaml``, read without
    a YAML parser (this check runs on a bare Python, before the project is installed)."""
    text = (ROOT / CHART).read_text(encoding="utf-8")
    found = {}
    for key in ("version", "appVersion"):
        match = re.search(rf'^{key}:\s*["\']?([^"\'\s#]+)["\']?\s*(?:#.*)?$', text, re.MULTILINE)
        if match is None:
            raise SystemExit(f"could not find a top-level {key} in {CHART}")
        found[key] = match.group(1)
    return found["version"], found["appVersion"]


def _tag(argv: list[str]) -> str:
    """The value of `--tag`; a tag is `v` and the version."""
    if "--tag" not in argv:
        return ""
    tag = "".join(argv[argv.index("--tag") + 1 :][:1])
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise SystemExit(f"not a release's tag (vX.Y.Z): {tag!r}")
    return tag


def main() -> int:
    if {"-h", "--help"} & set(sys.argv[1:]):
        print(__doc__)
        return 0
    chart, app = chart_versions()
    versions = {f"the tag {tag}": tag.removeprefix("v")} if (tag := _tag(sys.argv[1:])) else {}
    versions |= {
        "pyproject.toml": pyproject_version(),
        "src/netcorenoc/__init__.py": package_version(),
        "CHANGELOG.md": changelog_version(),
        "uv.lock": lock_version(),
        f"{CHART} version": chart,
        f"{CHART} appVersion": app,
    }
    unique = set(versions.values())
    if len(unique) == 1:
        print(f"release-check OK: all sources agree on version {unique.pop()}")
        return 0
    print("release-check FAILED: version mismatch", file=sys.stderr)
    for source, version in versions.items():
        print(f"  {source}: {version}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
