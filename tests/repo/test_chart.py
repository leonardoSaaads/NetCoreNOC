"""The Helm chart (`deploy/helm/netcorenoc`, ADR #542) stays in step with the appliance it installs.

What a template cannot check by rendering: that the alert rules it ships are the repository's, that
its schema still describes every value (Helm validates a user's values against it), that every
environment variable it sets is one the appliance documents, and that it installs this version.
`helm lint` and `helm template` run in CI's chart job; this needs neither Helm nor PyYAML.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from netcorenoc import __version__

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "deploy" / "helm" / "netcorenoc"
KEY = re.compile(r"^(?P<indent> *)(?P<key>[A-Za-z][A-Za-z0-9]*):(?: |$)")


def _value_paths() -> set[str]:
    """Every key of values.yaml, dotted: the file is two-space indented and its lists are inline."""
    paths: set[str] = set()
    stack: list[tuple[int, str]] = []
    for line in (CHART / "values.yaml").read_text().splitlines():
        match = KEY.match(line)
        if match is None:
            continue
        indent = len(match["indent"])
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, match["key"]))
        paths.add(".".join(key for _, key in stack))
    return paths


def _schema_paths(node: dict[str, object], prefix: str = "") -> set[str]:
    paths: set[str] = set()
    properties = node.get("properties")
    if isinstance(properties, dict):
        for key, child in properties.items():
            path = f"{prefix}{key}"
            paths.add(path)
            paths |= _schema_paths(child, f"{path}.")
    return paths


def test_the_chart_ships_the_repository_s_alert_rules() -> None:
    shipped = (CHART / "files" / "alerts.yml").read_text()
    assert shipped == (ROOT / "deploy" / "monitoring" / "alerts.yml").read_text(), (
        "deploy/helm/netcorenoc/files/alerts.yml must be a copy of deploy/monitoring/alerts.yml"
    )


def test_the_schema_describes_every_value_and_nothing_else() -> None:
    schema = json.loads((CHART / "values.schema.json").read_text())
    assert schema.get("additionalProperties") is False, "a misspelt top-level value must fail"
    values = _value_paths()
    described = _schema_paths(schema) - {"global"}
    assert values - described == set(), f"values the schema does not describe: {values - described}"
    assert described - values == set(), f"schema entries no value has: {described - values}"


def test_every_variable_the_chart_sets_is_documented() -> None:
    templates = "".join(p.read_text() for p in (CHART / "templates").iterdir())
    names = set(re.findall(r"\bNETCORENOC_[A-Z0-9_]+\b", templates))
    assert names, "the chart sets the appliance's environment"
    configure = (ROOT / "docs" / "configure.md").read_text()
    missing = sorted(n for n in names if n not in configure)
    assert not missing, f"docs/configure.md does not document {missing}"


def test_the_chart_installs_this_version() -> None:
    chart = (CHART / "Chart.yaml").read_text()
    assert f'appVersion: "{__version__}"' in chart, "Chart.yaml's appVersion is the package's"
