"""Documentation guards: what the prose cites must exist.

Three registers, one rule — a pointer in the tree must resolve:

1. **Decision numbers** (`#N`) cited in code, tests and documents resolve to a file of
   `docs/adr/` (#201), each named for its number and listed in the index (#566).
2. **Test citations** (`tests/<area>/test_x.py::test_name`) in `src/` name a real test (F101).
3. **Roles** the operator-facing documents name are roles the appliance has (F137).

Relative Markdown links are checked by `test_structure.py::test_no_broken_relative_markdown_links`.

The release-table guard (v0.7.4, #94) was removed in the December 2026 pruning: every release in
`docs/plans/releases.md` had shipped, and the table went with the other implemented plans
(`docs/record.md`).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import adr_index

import paths

REPO_ROOT = paths.REPO_ROOT
DOCS = REPO_ROOT / "docs"


# --- the decision citations resolve (#201) ---------------------------------------------------
#
# v0.15.0 dropped 50 entries from the decision log and renumbered nothing, on a measurement of which
# numbers the tree cites. The measurement was made in a scratch script and then the entries were
# deleted, which is the wrong order: principle 8 says the instrument precedes the change it
# measures. This is the instrument, added in the same release, so that the next person to condense
# the log cannot drop a cited entry quietly.

_CITATION = re.compile(r"(?<![A-Za-z0-9])#(\d{1,3})(?![0-9A-Za-z])")
_CITATION_RANGE = re.compile("#(\\d+)\\s*[-\u2013]\\s*#(\\d+)")  # ASCII hyphen or en dash


def _decision_numbers() -> set[int]:
    return {d.number for d in adr_index.decisions()}


def _citations_in(text: str) -> set[int]:
    """Every `#N` in prose, with `#147-#149` expanded to the range it names."""
    found = {int(n) for n in _CITATION.findall(text)}
    for low, high in _CITATION_RANGE.findall(text):
        if int(high) - int(low) < 60:  # a range, not two unrelated numbers on one line
            found.update(range(int(low), int(high) + 1))
    return found


def _citation_token_types() -> frozenset[int]:
    """The token types a citation can live in: comments, strings, and the pieces of f-strings
    (PEP 701) and t-strings (PEP 750, Python 3.14), which do not arrive as one `STRING` (F64)."""
    import tokenize

    return frozenset(
        {
            tokenize.COMMENT,
            tokenize.STRING,
            tokenize.FSTRING_START,
            tokenize.FSTRING_MIDDLE,
            tokenize.FSTRING_END,
            tokenize.TSTRING_START,
            tokenize.TSTRING_MIDDLE,
            tokenize.TSTRING_END,
        }
    )


CITATION_TOKENS = _citation_token_types()


def _python_citations(path: Path) -> set[int]:
    """Comments and strings only, read through `tokenize`.

    Never the source text: a hex colour in a CSS-like literal is not a citation, and a regex over
    raw bytes cannot tell it from one. `ast` would miss comments,
    which is where most citations live, so this is the one tool that sees both and nothing else.
    """
    import io
    import tokenize

    found: set[int] = set()
    with path.open("rb") as handle:
        source = handle.read()
    try:
        for token in tokenize.tokenize(io.BytesIO(source).readline):
            if token.type in CITATION_TOKENS:
                found |= _citations_in(token.string)
    except tokenize.TokenError, SyntaxError, IndentationError:  # pragma: no cover - not expected
        pytest.fail(f"{path} does not tokenize")
    return found


def _citing_files() -> list[tuple[Path, set[int]]]:
    out: list[tuple[Path, set[int]]] = []
    python = [
        *sorted((REPO_ROOT / "src").rglob("*.py")),
        *sorted((REPO_ROOT / "tests").rglob("*.py")),
    ]
    for path in python:
        out.append((path, _python_citations(path)))
    top_level = [REPO_ROOT / "README.md", REPO_ROOT / "CONTRIBUTING.md"]
    for path in [*sorted(DOCS.rglob("*.md")), *top_level]:
        out.append((path, _citations_in(path.read_text(encoding="utf-8"))))
    return out


def test_every_decision_number_cited_in_the_tree_resolves_to_an_entry() -> None:
    """The guard decision #201 rests on. A citation naming a deleted entry is a dangling pointer
    that no link checker can see, because `#154` is not a link."""
    known = _decision_numbers()
    dangling: dict[str, list[int]] = {}
    for path, cited in _citing_files():
        missing = sorted(n for n in cited if n not in known)
        if missing:
            dangling[str(path.relative_to(REPO_ROOT))] = missing
    assert not dangling, (
        "these files cite decision numbers that no longer resolve in docs/adr/; "
        f"an entry may be removed ONLY when nothing cites it (#201): {dangling}"
    )


def test_the_decision_index_is_what_the_files_say() -> None:
    """ADR #566: one file per decision, and an index nobody writes by hand."""
    found = adr_index.decisions()
    assert len(found) > 500, "a control: the log is read, not an empty folder"
    written = (DOCS / "adr" / adr_index.INDEX).read_text(encoding="utf-8")
    assert written == adr_index.render(found), "run `make adr-index`"
    strays = {p.name for p in (DOCS / "adr").iterdir()} - {d.file for d in found}
    assert strays == {adr_index.INDEX, "README.md"}, "every other file is a decision"


@pytest.mark.parametrize(
    ("files", "says"),
    [
        ({"0007-a-title.md": "# 8. A title\n\nRelease: v1.0.0\n"}, "its heading 8"),
        ({"0007-a-title.md": "# 7. A title\n\n- **Decision**: x\n"}, "Release: vX.Y.Z"),
        ({"7-a-title.md": "# 7. A title\n\nRelease: v1.0.0\n"}, "NNNN-title.md"),
        (
            {f"0007-{t}.md": "# 7. A title\n\nRelease: v1.0.0\n" for t in ("one", "two")},
            "used twice: \\[7\\]",
        ),
    ],
)
def test_a_misnamed_decision_or_a_number_used_twice_is_refused(
    tmp_path: Path, files: dict[str, str], says: str
) -> None:
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=says):
        adr_index.decisions(tmp_path)


def test_the_citation_reader_sees_comments_and_strings_and_nothing_else(tmp_path: Path) -> None:
    """The control. Without it the test above passes on a reader that finds no citations at all,
    and on one that finds `#0d3b50` in a stylesheet."""
    sample = tmp_path / "sample.py"
    sample.write_text(
        "# a comment citing #197\n"
        'DOC = """a docstring citing #205"""\n'
        'COLOUR = "#0d3b50"\n'
        'RANGE = "#147-#149"\n'
        'NOT_A_CITATION = "issue #1a"\n'
        "N = 2\n"
        'FSTRING = f"an f-string citing #176 with {N} fields"\n'
        'TSTRING = t"a t-string citing #199 with {N} fields"\n',
        encoding="utf-8",
    )
    found = _python_citations(sample)
    assert 197 in found and 205 in found, "a citation in a comment or a docstring must be seen"
    assert found >= {147, 148, 149}, "a #low-#high range must expand"
    assert 0x0D not in found and 13 not in found, "a hex colour must not be read as a citation"
    assert 1 not in found, "'#1a' is not a citation"
    # F64: PEP 701 stopped tokenizing an f-string as a `STRING`; PEP 750's t-strings do the same.
    assert 176 in found, "a citation inside an f-string must be seen (F64)"
    assert 199 in found, "a citation inside a t-string must be seen"
    assert 2 not in found, "a replacement field's value is code, not a citation"


def test_the_decision_heading_reader_finds_the_whole_log() -> None:
    """The other control: an empty `known` set would make the guard above fail loudly rather than
    silently, but a reader that found only the FIRST entry would make it fail for the wrong reason,
    and one that matched too loosely would make it unfailable."""
    known = _decision_numbers()
    assert len(known) > 100, f"only {len(known)} decision headings parsed; the reader is wrong"
    assert {197, 201, 205} <= known, "the entries v0.15.0 added must parse"
    assert 3 in known and max(known) >= 206


# --- v0.16.2: a cited TEST must exist, for #201's reason one register over (F101) -----------

#: `tests/<area>/test_x.py::test_name`, on one line. The captured module is the path below
#: `tests/` (`store/test_store`), so the guard checks the file the citation actually names — a test
#: that moved to another folder leaves its old citations dangling, and they are reported. A
#: citation split across a line break is not matched and is refused by
#: `test_no_test_citation_is_split_across_a_line_break` below.
_TEST_CITATION = re.compile(r"tests/((?:[a-z_]+/)*test_[a-z0-9_]+)\.py::(test_[A-Za-z0-9_]+)")


def _cited_tests() -> dict[tuple[str, str], list[str]]:
    """`{(module, test): [files citing it]}`, over the tree that makes claims about tests."""
    out: dict[tuple[str, str], list[str]] = {}
    for path in sorted((REPO_ROOT / "src").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for match in _TEST_CITATION.finditer(text):
            key = (match[1], match[2])
            out.setdefault(key, []).append(str(path.relative_to(REPO_ROOT)))
    return out


def _test_names(module: str) -> set[str] | None:
    """Every `def test_*` in one test module, or None if the module does not exist."""
    path = REPO_ROOT / "tests" / f"{module}.py"
    if not path.is_file():
        return None
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }


def test_every_test_cited_in_src_resolves_to_a_test_that_exists() -> None:
    """**A module that says "this guard asserts X" must be pointing at a guard.**

    The exact sibling of `test_every_decision_number_cited_in_the_tree_resolves_to_an_entry`, and
    it exists because the same dangling-pointer failure had already happened in the other register
    and nothing could see it. Measured when this was written (F101): **five of twenty citations in
    `src/` named a test that did not exist**, including `LIVE`'s in
    `store/situations/situations.py`, which claimed since v0.16.0 that a guard read the module to
    assert the fragment was written once. No such guard existed anywhere in the tree.

    That is worse than an ordinary stale comment. A citation of this shape is a claim that a
    property is *checked*, and a reader who follows it finds nothing while the property goes on
    being assumed — which is exactly how a promise comes to be mistaken for a guarantee.
    """
    cited = _cited_tests()
    dangling: dict[str, list[str]] = {}
    for (module, name), citers in sorted(cited.items()):
        names = _test_names(module)
        if names is None:
            for citer in citers:
                dangling.setdefault(citer, []).append(f"tests/{module}.py does not exist")
        elif name not in names:
            for citer in citers:
                dangling.setdefault(citer, []).append(f"tests/{module}.py has no {name}")
    assert not dangling, (
        "these modules cite a test that does not exist. A citation of this shape claims the "
        "property beside it is CHECKED; a reader who follows it and finds nothing has been told "
        f"a guarantee where there is a promise (F101):\n  {dangling}"
    )


def test_no_test_citation_is_split_across_a_line_break() -> None:
    """The control on the reader, and a real defect in its own right.

    `crosscutting/rbac/tables.py` wrapped a citation mid-identifier, so the guard above could not
    resolve it and a reader could not follow it. Without this test the reader would simply not
    match such a citation — silently, which is the failure mode the guard exists to end.
    """
    split = []
    for path in sorted((REPO_ROOT / "src").rglob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.rstrip()
            if stripped.endswith(".py::") or (
                _TEST_CITATION.search(stripped)
                and stripped.endswith("_")
                and stripped.rstrip("_").endswith(_TEST_CITATION.findall(stripped)[-1][1][:-1])
            ):
                split.append(f"{path.relative_to(REPO_ROOT)}:{lineno}")
    assert not split, f"a test citation is broken across a line break: {split}"


def test_the_test_citation_reader_finds_the_citations_that_are_there() -> None:
    """Guard the guard: a regex that matched nothing would make both tests above vacuous."""
    cited = _cited_tests()
    assert len(cited) >= 15, f"only {len(cited)} test citations found in src/; the reader is wrong"
    assert ("store/test_store", "test_every_live_situation_query_uses_the_one_fragment") in cited
    assert all(module.rsplit("/", 1)[-1].startswith("test_") for module, _ in cited)


# --- F137: the README advertised a role the appliance has never had -----------------------------


def test_every_role_the_docs_name_is_a_role_the_appliance_has() -> None:
    """**Derived from `ROLE_RANK`, never listed here** (v0.18.0, F137).

    `README.md` said *"Four roles (`viewer`, `operator`, `editor`, `admin`)"* for the whole of
    this project's life. `ROLE_RANK` has three and there is no `operator` anywhere in `src/` —
    `UserIn.role` is `Literal["viewer", "editor", "admin"]`, so the API refuses to create one.
    A reader following the README went looking for a role that cannot exist.

    Found by trying to create the accounts for a live three-role browser pass. No guard could
    have caught it, because nothing compared the prose against the table.

    The check takes the roles from `rbac.ROLE_RANK` and scans the operator-facing documents for a
    quoted role-like word that is not one of them, so a role added or removed in code needs no
    edit here — Appendix B's standing complaint about guards that enumerate what they check.
    """
    from netcorenoc.crosscutting import rbac

    real = set(rbac.ROLE_RANK)
    assert real, "ROLE_RANK is empty, so this guard is asserting nothing"
    # Words that look like a role in a sentence about roles. Deliberately a small, closed set of
    # *candidates* — the assertion is about which of them the docs claim, not about finding every
    # noun in English.
    candidates = {"viewer", "operator", "editor", "admin", "superuser", "owner", "auditor"}
    suspects = sorted(candidates - real)
    assert suspects, "every candidate word is a real role; the guard cannot fail"

    offenders: list[str] = []
    for name in ("README.md", "docs/security.md", "docs/console.md", "docs/operate.md"):
        path = REPO_ROOT / name
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if "role" not in line.lower():
                continue
            for word in suspects:
                if f"`{word}`" in line:
                    offenders.append(
                        f"{name}:{number} names the role `{word}`, which does not exist"
                    )
    assert not offenders, (
        "a document names a role the appliance does not have:\n  "
        + "\n  ".join(offenders)
        + f"\n\nThe roles are {sorted(real)} (rbac.ROLE_RANK)."
    )
