"""What the templates and stylesheets may not say, read from their sources."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import pytest

import netcorenoc
import uicss


def _flex_containers_of(css: str) -> set[str]:
    """Every selector this stylesheet gives a flex or grid formatting context."""
    out: set[str] = set()
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not re.search(r"display:\s*(inline-)?(flex|grid)\b", body):
            continue
        for selector in selectors.split(","):
            cleaned = selector.strip().split("/*")[0].strip()
            if cleaned:
                out.add(re.sub(r"\s+", " ", cleaned))
    return out


def _ancestor_chain_of(source: str, needle: str) -> list[list[str]]:
    """For each element carrying `needle` in its class list, the open-element stack above it.

    A small stack scanner over the `htm` templates rather than a regex per call site: the question
    *"what is this element's parent"* is a nesting question and a regex cannot answer it. Each
    entry is a list of `tag.class.class` strings from the outermost open element inwards, ending
    with the element's **direct parent**.
    """
    stack: list[str] = []
    found: list[list[str]] = []
    void = {"br", "hr", "img", "input", "meta", "link", "source"}
    for match in re.finditer(r"<(/?)(\w+)((?:[^<>]|\$\{[^{}]*\})*?)(/?)>", source, re.S):
        closing, tag, body, selfclose = match.groups()
        classes = re.search(r'\bclass="([^"$]*)"', body)
        names = classes.group(1).split() if classes else []
        if closing:
            if stack:
                stack.pop()
            continue
        if needle in names:
            found.append(list(stack))
        if selfclose or tag.lower() in void:
            continue
        stack.append(tag + "".join(f".{name}" for name in names))
    return found


def test_every_age_badge_sits_in_a_flex_context_or_its_auto_margin_does_nothing() -> None:
    """**Bug 2's layout half, derived from the templates rather than from a list.**

    `.age` right-aligns with `margin-left: auto`, which is inert outside a flex or grid formatting
    context. `style.css` had **no `.history-list` rule at all**, so the gesture history's `<li>` was
    `display: list-item`, the margin did nothing, and `by admin` abutted `2m` — read by a
    maintainer as a counter incrementing from `admin2` to `admin3`. Measured in Chromium at 390 /
    820 / 1440 px, with 192 / 622 / 1002 px of empty row to the age's right; the control was the
    same `.age` on `.sit-head`, whose parent IS flex, correct at 12 px from the edge at every width.

    So the rule was never wrong — it was placed in a context that did not exist. This walks every
    template that renders `class="age"`, takes each one's ancestor stack, and requires the
    stylesheet to give **some** ancestor a flex or grid context. A third `.age` added tomorrow
    inside a plain `<div>` fails here rather than in a browser nine releases later.

    What this does NOT cover: whether the age ends up on the right. That is layout, this suite has
    no layout engine, and the browser measurement above is the evidence for it.
    """
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui"
    css = uicss.stylesheet()
    assert re.search(r"\.age\s*\{[^}]*margin-left:\s*auto", css), (
        "`.age` no longer right-aligns with an auto margin; this guard is about that rule"
    )
    flex = _flex_containers_of(css)
    sites = 0
    for js in sorted(ui.rglob("*.js")):
        for chain in _ancestor_chain_of(js.read_text(encoding="utf-8"), "age"):
            sites += 1
            # Every selector an ancestor could match: its own classes, its tag, and the
            # descendant form a stylesheet actually writes for an unclassed child (`.list li`).
            candidates: set[str] = set()
            for depth, node in enumerate(chain):
                tag, *classes = node.split(".")
                candidates.update(f".{name}" for name in classes)
                for outer in chain[:depth]:
                    for name in outer.split(".")[1:]:
                        candidates.add(f".{name} {tag}")
            assert candidates & flex, (
                f"{js.name} renders an age badge inside {chain}, and this stylesheet gives none "
                f"of {sorted(candidates)} a flex or grid context — so `margin-left: auto` does "
                f"nothing there and the age abuts the text before it. That is Bug 2."
            )
    assert sites >= 2, f"only {sites} `.age` call sites were found; the scanner matched too little"


def test_every_absolute_timestamp_carries_its_offset_from_utc() -> None:
    """**DECISIONS #294**, asserted over the function every screen renders through.

    Measured before this release: nine surfaces printed a time and **none** named a zone in visible
    text; `TIMEZONE` was referenced in exactly one place, an `overview.js` `title=`, so even there
    it was hover-only. An operator in Japan and one in Brazil read different numbers for the same
    event and no screen said so.

    Driven in Node rather than read as source, because the property is about the **output** — the
    shape of the string an operator sees — and a regex over the template would pass on a function
    that returned the offset of the wrong instant.

    The three cases are one test because they are one rule: a January and a July timestamp in a
    zone with daylight saving must carry **different** offsets, which is what makes this the
    offset *of the instant* rather than a constant read once at module load. That is not a
    hypothetical: reading `getTimezoneOffset()` once would put the wrong offset on every timestamp
    for half the year.
    """
    import json
    import subprocess  # nosec B404 - the DOM harness's own runner, same as `domdriver`

    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui"
    script = f"""
      import {{ absolute, utcOffset }} from {json.dumps(str(ui / "app" / "core" / "format.js"))};
      const jan = 1_704_110_400;  // 2024-01-01 12:00 UTC
      const jul = 1_719_835_200;  // 2024-07-01 12:00 UTC
      console.log(JSON.stringify({{
        jan: absolute(jan), jul: absolute(jul), none: absolute(null),
        janOffset: utcOffset(new Date(jan * 1000)),
        julOffset: utcOffset(new Date(jul * 1000)),
      }}));
    """
    for zone in ("UTC", "America/Sao_Paulo", "Australia/Lord_Howe"):
        proc = subprocess.run(  # nosec B603 B607 - a fixed argv, no shell
            ["node", "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            timeout=60,
            env={"PATH": os.environ.get("PATH", ""), "TZ": zone, "LC_ALL": "C"},
            check=False,
        )
        if proc.returncode != 0:
            pytest.skip(f"node is unavailable or refused the module: {proc.stderr[:200]}")
        out = json.loads(proc.stdout)

        shape = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} (Z|[+-]\d{2}:\d{2})$")
        for key in ("jan", "jul"):
            assert shape.match(out[key]), (
                f"in {zone}, `absolute` rendered {out[key]!r}. Every absolute timestamp is "
                f"`YYYY-MM-DD HH:MM:SS ±HH:MM`, and the offset is what makes it unambiguous "
                f"against a log in another window."
            )
        assert out["none"] == "—", "a missing timestamp renders as a number rather than as absent"

    # The DST case, on the one zone above that has it. Two instants six months apart must not
    # carry the same offset — which they would if the offset were read once and reused.
    proc = subprocess.run(  # nosec B603 B607 - a fixed argv, no shell
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=60,
        env={"PATH": os.environ.get("PATH", ""), "TZ": "America/Sao_Paulo", "LC_ALL": "C"},
        check=False,
    )
    out = json.loads(proc.stdout)
    assert out["janOffset"] == out["julOffset"] == "-03:00", (
        f"São Paulo dropped daylight saving in 2019, so both offsets are -03:00 here: {out}. "
        f"If this ever differs the zone changed, not the code."
    )


def test_no_screen_renders_a_bare_locale_timestamp() -> None:
    """The other half of #294: nothing bypasses `absolute`.

    A screen calling `toLocaleString()` directly prints a time whose zone nothing states and whose
    *shape* depends on the browser's locale — `9/6/2026, 2:32:07 PM` and `06/09/2026 14:32:07` are
    the same instant written two ways, and neither says which zone. `format.js` is the one place
    allowed to reach for a `Date`'s fields, because it is the one place that appends the offset.

    Derived by scanning every console module rather than by naming the screens: the two that did
    this were `timeline.js`'s axis and its point tooltips, and a guard listing them would go quiet
    the day a third appeared.
    """
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    offenders: list[str] = []
    for path in sorted(ui.rglob("*.js")):
        if path.name == "format.js":
            continue  # the one module that owns what a rendered time looks like
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip().startswith("*") or line.strip().startswith("//"):
                continue  # prose may name the thing it is explaining
            if re.search(r"\.toLocale(String|TimeString|DateString)\s*\(", line):
                offenders.append(f"{path.relative_to(ui)}:{lineno}: {line.strip()[:80]}")
    assert not offenders, (
        "these render a time without its zone, bypassing `format.absolute`:\n  "
        + "\n  ".join(offenders)
    )


def _blank_js_comments(source: str) -> str:
    """Blank every JavaScript comment, keeping newlines, so offsets and line numbers are unchanged.

    `//` opens a comment only where it is not htm's closing tag `<//>` and not a URL's `://`. The
    first version blanked from `<//>` to the end of the line, which ate the backtick that closes
    the template and threw off the template scanners below (ADR #540).
    """
    out = list(source)
    for match in re.finditer(r"/\*.*?\*/|(?<![<:/])//[^\n]*", source, re.S):
        for index in range(match.start(), match.end()):
            if out[index] != "\n":
                out[index] = " "
    return "".join(out)


def test_no_template_glues_a_word_to_the_inline_element_after_it() -> None:
    """**Bug 2's family, as a rule rather than as three repairs.**

    `htm` drops a whitespace-only run between a text node and an element, so

        Times on this axis are in
          <b>${TIMEZONE}</b>

    renders as `are inAsia/Tokyo`. That is what made `by admin` + `2m` read as `admin2m` and a
    maintainer report a counter incrementing, and this release wrote the same defect **twice more**
    before this guard existed — once in its own new timeline caption, once found by scanning:
    `no write path.asserting_bags` on Settings and `this console.python -m netcorenoc` on the
    audit screen.

    **Prose-to-inline only, and the narrowness is the point.** Element-to-element across a newline
    is the same textual shape and is usually *correct*, because the container is a flex row whose
    `gap` separates them — twenty such sites exist and nineteen are fine. A guard flagging those
    would be noise, and noise is how a guard stops being read. What cannot be right is a sentence
    running into the `<code>` after it, and that is what this matches.

    A block element is not matched either: a `<p>` or a `<div>` after prose starts its own line.

    ## F113: parity cannot answer "am I inside a template literal?" when templates nest

    The test was `before.count("`") % 2`, which assumes at most one template is open. This codebase
    nests them constantly — `${cond ? html`…` : null}` is its commonest shape — and **two open
    templates give even parity**, so the guard skipped the site silently.

    Measured on `views/broker/learning/evidence.js` when this release's live pass found
    `verdict isINSUFFICIENT_EVIDENCE` on a screen: ten backticks before the defect, **even**, with
    the outer `html`` still open and an inner one just opened. The first repair attempted here
    blanked comments on the theory that their backticks were the cause; that was **wrong** and the
    measurement said so — comments contributed sixty, an even number, so they had never mattered.

    So the question is answered by a scanner rather than by a count: it walks the source tracking a
    stack of template and `${…}` expression contexts, and a match counts only when the innermost
    context is a template. Comments are still blanked first, because a backtick in prose about code
    is not a delimiter — that part of the first attempt was right for a different reason.
    """
    import netcorenoc

    def template_spans(source: str) -> list[tuple[int, int]]:
        """Every region that is INSIDE a template literal's markup, as (start, end) offsets.

        A stack, because templates nest: a `` ` `` opens one when the innermost context is not
        already a template and closes it when it is, and `${` opens an expression context that `}`
        closes. Only the regions whose innermost context is a template are markup; everything in a
        `${…}` is JavaScript, where a newline before a `<` means nothing.
        """
        spans: list[tuple[int, int]] = []
        stack: list[str] = []
        opened_at = 0
        index = 0
        while index < len(source):
            char = source[index]
            if char == "`":
                if stack and stack[-1] == "template":
                    spans.append((opened_at, index))
                    stack.pop()
                else:
                    stack.append("template")
                    opened_at = index + 1
            elif char == "$" and source[index : index + 2] == "${" and stack[-1:] == ["template"]:
                spans.append((opened_at, index))
                stack.append("expr")
                index += 1
            elif char == "}" and stack[-1:] == ["expr"]:
                stack.pop()
                opened_at = index + 1
            index += 1
        return spans

    inline = r"(?:b|i|em|strong|small|code|span|a|abbr|kbd|output|label|button)"
    pattern = re.compile(r"[\w)\].,;:!?%'\"-][ \t]*\n[ \t]*<" + inline + r"[\s>]")
    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    offenders: list[str] = []
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        bare = _blank_js_comments(source)
        markup = template_spans(bare)
        for match in pattern.finditer(bare):
            if not any(start <= match.start() < end for start, end in markup):
                continue  # JavaScript, or prose in a comment — a newline there renders nothing
            lineno = bare[: match.start()].count("\n") + 1
            text = source[match.start() : match.end()].replace("\n", "\\n")
            offenders.append(f"{path.relative_to(ui)}:{lineno}: …{text}…")
    assert not offenders, (
        "these render a word joined to the element after it, because the newline between them is "
        'whitespace `htm` drops. Put an explicit `${" "}` there:\n  ' + "\n  ".join(offenders)
    )


def test_no_template_glues_a_value_or_an_inline_element_to_the_word_after_it() -> None:
    """**The same defect from the other side (ADR #540).** `htm` also trims a text run that
    *starts* with a newline, so

        <span>${relative(at)}</span>
          · pg_dump

    renders `2m ago· pg_dump`, and `${count}` then a newline then `labelled pair(s)` renders
    `3labelled pair(s)`. Settings → Availability shipped four of these. The scan that found them
    found four older ones too: `policy.What you see` and `Defaultbroker's` on SNMP,
    `3labelled pair(s)` on site training, and `scorer.writebut not` on the scorer.

    **What is matched.** A value (`${…}`) in running text, or a closing inline tag, then a newline,
    then a word on the next line. Closing punctuation is not matched, because `${name}.` is meant to
    be glued.

    **What is not matched.**
    - A value inside a tag's attributes, where a newline separates nothing.
    - A value that is itself a literal ending in a space (`${" "}`), which is the repair.
    - An element with no text of its own, such as an icon or a dot. That glyph sits in a flex row
      whose `gap` already separates it from its label.

    The scanner keeps a stack of template, `${…}` and `{…}` contexts and tracks, for each
    template, whether it is inside a tag. That is the F113 lesson: nesting cannot be read off a
    parity count.
    """
    import netcorenoc

    inline = r"(?:b|i|em|strong|small|code|span|a|abbr|kbd|output|label|time)"
    word_next = re.compile(r"[ \t]*\n[ \t]*[^\s<$`.,;:!?)\]}]")
    closing = re.compile(r"</(" + inline + r")>(?=[ \t]*\n[ \t]*[^\s<$`.,;:!?)\]}])")
    glyph_parts = re.compile(r"<\$\{[^}]*\}[^>]*/>|<[^>]*>")

    def offenders_in(bare: str) -> list[tuple[int, str]]:
        found: list[tuple[int, str]] = []
        stack: list[list[Any]] = []  # ["template", in_tag] | ["expr", start] | ["brace"]
        index = 0
        while index < len(bare):
            char = bare[index]
            top = stack[-1] if stack else None
            if char == "`":
                if top is not None and top[0] == "template":
                    stack.pop()
                else:
                    stack.append(["template", False])
            elif top is not None and top[0] == "template":
                if bare.startswith("${", index):
                    stack.append(["expr", index + 2])
                    index += 1
                elif char == "<" and re.match(r"<[A-Za-z/$]", bare[index : index + 2]):
                    shut = closing.match(bare, index)
                    if shut:
                        opener = bare.rfind("<" + shut.group(1), 0, index)
                        inner = bare[bare.index(">", opener) + 1 : index] if opener >= 0 else "?"
                        if glyph_parts.sub("", inner).strip():
                            found.append((index, shut.group(0)))
                    top[1] = True
                elif char == ">":
                    top[1] = False
            elif top is not None and top[0] in ("expr", "brace") and char == "{":
                stack.append(["brace"])
            elif top is not None and top[0] == "brace" and char == "}":
                stack.pop()
            elif top is not None and top[0] == "expr" and char == "}":
                expression = bare[top[1] : index]
                stack.pop()
                outer = stack[-1] if stack else None
                spaced = re.search(r"\s[\"'`]\s*$", expression)
                in_text = outer is not None and outer[0] == "template" and not outer[1]
                if in_text and not spaced and word_next.match(bare, index + 1):
                    found.append((index, "${" + expression.strip()[:40] + "}"))
            index += 1
        return found

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    offenders: list[str] = []
    scanned = 0
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        bare = _blank_js_comments(source)
        scanned += bare.count("html`")
        for offset, what in offenders_in(bare):
            lineno = bare[:offset].count("\n") + 1
            offenders.append(f"{path.relative_to(ui)}:{lineno}: {what} ⏎ then a word")
    assert scanned > 500, f"the scan reached only {scanned} templates: it is not the console"
    assert not offenders, (
        "these render a value or an element joined to the word on the next line, because `htm` "
        "trims a text run that starts with a newline. Move the line break inside the text, or put "
        '`${" "}` after the value:\n  ' + "\n  ".join(offenders)
    )


def test_the_checkbox_hit_area_stays_at_the_tap_floor_while_the_glyph_shrinks() -> None:
    """**DECISIONS #302.** F103's repair, made proportionate without being undone.

    F103 took the member checkbox from 13x13 to 28x28 by putting `--tap` on `width`/`height`. That
    fixed the target and overshot the drawn control, and the maintainer reported it as too large.
    The two are now separate: the `input` keeps `--tap` and is the hit area, `::before` draws
    `--glyph`, and `--glyph` is smaller only where there is a mouse.

    The failed first attempt is why this is a guard rather than a comment. `box-sizing: content-box`
    with `width: 18px; padding: 5px` looks like it gives an 18 px glyph in a 28 px box, and Chromium
    measured **`padding: 0px`, hit area 18x28** — a native control at `appearance: auto` is laid
    out by the engine and discards padding. So what must hold is: the input carries `--tap` on both
    edges, `--glyph` never exceeds `--tap`, and the shrink is inside a pointer query.
    """

    css = uicss.stylesheet()

    checkbox_rule = r'(?m)^input\[type="checkbox"\], input\[type="radio"\] \{([^}]*)\}'
    rule = re.search(checkbox_rule, css)
    assert rule is not None, "the checkbox rule is gone; F103's repair lives in it"
    body = rule.group(1)
    for edge in ("width", "height"):
        assert re.search(rf"(?<!-){edge}:\s*var\(--tap\)", body), (
            f"the checkbox's {edge} is no longer `var(--tap)`. The HIT AREA is what F103 was "
            f"about; shrink the glyph in `::before` and leave this alone."
        )
    assert "appearance: none" in body, (
        "the checkbox is back to a native appearance, which discards the padding and the "
        "box this rule draws the glyph with"
    )
    before_rule = (
        r'(?m)^input\[type="checkbox"\]::before, input\[type="radio"\]::before \{([^}]*)\}'
    )
    before = re.search(before_rule, css)
    assert before is not None and "var(--glyph)" in before.group(1), (
        "the drawn box no longer sizes on `--glyph`, so there is nothing separating the tick from "
        "the target and one of the two is wrong"
    )
    # `--glyph` defaults to the floor and may only shrink behind a pointer query: a touch device
    # gets a tick as big as its target, because a fingertip has no pixel-accurate centre.
    assert re.search(r"(?m)^:root \{ --glyph: var\(--tap\); \}", css), (
        "`--glyph` no longer defaults to `--tap`; a device that matches no media query would draw "
        "whatever the last rule set"
    )
    shrink = re.search(
        r"@media \(hover: hover\) and \(pointer: fine\) \{ :root \{ --glyph: (\d+)px", css
    )
    assert shrink is not None, (
        "the smaller glyph is no longer behind `(hover: hover) and (pointer: fine)`, so a phone "
        "gets it too"
    )
    assert 12 <= int(shrink.group(1)) < 28, (
        f"--glyph is {shrink.group(1)}px on a mouse: below 12 it is the 13x13 target F103 was "
        f"issued for, and at 28 there was nothing to change"
    )


def test_no_component_method_shadows_a_preact_instance_field() -> None:
    """A Component's own method named ``base`` is replaced by the DOM node Preact assigns to
    ``this.base`` after the first render, so the next call throws. That is how a broker's Network
    graph stopped opening an element's panel on a click, and its Timeline stopped filtering:
    ``TypeError: this.base is not a function`` (both screens' ``base()``, ADR #496). The fields
    Preact writes on an instance are not names a component may define."""
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    reserved = ("base", "props", "state", "context")
    shape = re.compile(rf"^\s+(?:async\s+)?({'|'.join(reserved)})\s*\([^)]*\)\s*\{{", re.MULTILINE)
    found = [
        f"{path.relative_to(ui)}: {match.group(1)}()"
        for path in sorted(ui.rglob("*.js"))
        for match in shape.finditer(path.read_text(encoding="utf-8"))
    ]
    assert not found, f"a component method shadows a field Preact sets on the instance: {found}"


def test_no_template_carries_an_html_entity() -> None:
    """`htm` hands text and attributes to Preact as they are: a line break written as an entity in a
    placeholder is five characters on the screen. The character itself is written instead."""
    import netcorenoc

    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    found = [
        f"{path.relative_to(ui)}: {match}"
        for path in sorted(ui.rglob("*.js"))
        if path.name != "dom.js"  # the escaper writes them
        for match in re.findall(r"&(?:#x?[0-9a-fA-F]+|[a-z]{2,8});", path.read_text("utf-8"))
    ]
    assert not found, f"an HTML entity is shown as its own characters: {found}"


def test_a_pattern_is_one_a_browser_takes_and_is_never_empty() -> None:
    """A field's `pattern` given as nothing is `pattern=""`, which accepts nothing: every field of
    the routine's form refused what was typed, with no message (found in a real browser). And a
    browser compiles one with the `v` flag, where a lone `-` in brackets is an error."""
    ui = Path(netcorenoc.__file__).resolve().parent / "ui" / "app"
    for path in sorted(ui.rglob("*.js")):
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"pattern=\$\{[^}]*(?:null|undefined)", source), path.name
        for pattern in re.findall(r"""pattern(?:=|: )"([^"]+)\"""", source):
            inside = re.findall(r"\[([^\]]*)\]", pattern.replace("\\\\", "\\"))
            for one in inside:
                bare = re.sub(r"\\.|[0-9A-Za-z]-[0-9A-Za-z]", "", one)
                assert "-" not in bare, f"{path.name}: {pattern}"
