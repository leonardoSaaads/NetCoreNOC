"""ADR #538: `index.html` names the console's whole module graph for `modulepreload`.

Every module the console runs is imported statically from `app.js` — no `import()` anywhere — and
the graph is seven levels deep, so a browser that learns it by fetching one level at a time pays
seven round trips before the last screen module arrives. The preload list flattens that: all of
them are asked for while the page is still being read.

A hand-written list of 175 links goes stale the day a module is added, so this file reads the
graph from the sources and holds the list to it **exactly and in order** (breadth first from
`app.js`, the shell before the screens). A failure prints the list to paste.
"""

from __future__ import annotations

import re

import paths

UI_DIR = paths.REPO_ROOT / "src" / "netcorenoc" / "ui"

#: A static `import … from "x"`, `export … from "x"` or bare `import "x"` at the start of a line.
#: Anchored to the line start so an import written inside a comment is not read as one.
_IMPORT = re.compile(
    r"""^\s*(?:import|export)\s[^'"]*?from\s*["']([^"']+)["']|^\s*import\s*["']([^"']+)["']""",
    re.M,
)
_PRELOAD = re.compile(r'<link rel="modulepreload" href="/([^"]+)">')


def _imports(module: str) -> list[str]:
    source = (UI_DIR / module).read_text(encoding="utf-8")
    base = (UI_DIR / module).parent
    return [
        str(base.joinpath(a or b).resolve().relative_to(UI_DIR.resolve()))
        for a, b in _IMPORT.findall(source)
    ]


def _graph_breadth_first() -> list[str]:
    """Every module reachable from `app.js`, breadth first in import order, `app.js` itself out."""
    seen, order, frontier = {"app.js"}, [], ["app.js"]
    while frontier:
        following = []
        for module in frontier:
            for dep in _imports(module):
                if dep not in seen:
                    seen.add(dep)
                    order.append(dep)
                    following.append(dep)
        frontier = following
    return order


def _preloaded() -> list[str]:
    return _PRELOAD.findall((UI_DIR / "index.html").read_text(encoding="utf-8"))


def test_the_console_imports_nothing_dynamically() -> None:
    """The list is complete only while every import is static: an `import()` would load a module
    the graph walk below cannot see, and preloading it would be a guess."""
    for module in sorted(UI_DIR.rglob("*.js")):
        source = module.read_text(encoding="utf-8")
        code = "\n".join(
            line for line in source.splitlines() if not line.lstrip().startswith(("//", "*"))
        )
        assert not re.search(r"\bimport\s*\(", code), f"{module.relative_to(UI_DIR)}: import()"


def test_the_preload_list_is_the_module_graph_in_order() -> None:
    expected = _graph_breadth_first()
    found = _preloaded()
    assert found == expected, (
        "index.html's modulepreload list is not app.js's module graph, breadth first.\n"
        f"  missing: {sorted(set(expected) - set(found))}\n"
        f"  extra:   {sorted(set(found) - set(expected))}\n"
        "Paste:\n" + "\n".join(f'<link rel="modulepreload" href="/{m}">' for m in expected)
    )


def test_every_preload_is_a_served_module_and_named_once() -> None:
    from netcorenoc.api.web.static import STATIC_ASSETS

    found = _preloaded()
    assert len(found) == len(set(found)), "a module is preloaded twice"
    assert "app.js" not in found, "app.js is the script tag's; preloading it again asks twice"
    for module in found:
        assert STATIC_ASSETS.get(module) == "application/javascript", module
        assert (UI_DIR / module).is_file(), module


def test_the_graph_is_the_whole_served_module_set() -> None:
    """The preload list plus `app.js` is every module the appliance serves: the walk misses none
    (`test_supply_chain` already holds the served set to the set on disk).

    `sso-done.js` is not one of them: it is the one line of another page (ADR #573)."""
    from netcorenoc.api.web.static import STATIC_ASSETS

    served = {name for name, kind in STATIC_ASSETS.items() if kind == "application/javascript"}
    assert {"app.js", *_graph_breadth_first()} == served - {"sso-done.js"}


def test_the_preload_links_sit_in_the_head_after_the_stylesheets() -> None:
    """In the head, so they are found while it is parsed; after the stylesheets, which block the
    first paint and should not wait behind 175 module requests."""
    index = (UI_DIR / "index.html").read_text(encoding="utf-8")
    head, _, _ = index.partition("</head>")
    assert head.count('rel="modulepreload"') == len(_preloaded())
    assert head.rfind('rel="stylesheet"') < head.find('rel="modulepreload"')
