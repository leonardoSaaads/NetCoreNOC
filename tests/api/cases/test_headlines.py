"""The bell's words (ADR #589): each rule names a warning the source can write, and a warning no
rule names is still short."""

from __future__ import annotations

import re
from pathlib import Path

import netcorenoc
from netcorenoc.api.cases import headlines
from netcorenoc.api.cases.attention import NO_RECOVERY
from netcorenoc.crosscutting.process import posture
from netcorenoc.store.upkeep.attention import notice_digest

SOURCE = Path(netcorenoc.__file__).parent
#: What each rule reads, as its producer writes it: the figures are made up, the words are not.
WRITTEN = {
    posture.ALLOWLIST_EMPTY: "Traps are accepted from any address",
    NO_RECOVERY: "Add a recovery email to your account",
    "The data filesystem is 91% full (warning at 85%): the spool, the vault and the logs live "
    "there.": "Data disk 91% full",
    "The trap spool holds 82% of its limit": "Trap queue 82% full",
    "The proxy of broker Norte dropped 12 trap(s): its disk buffer was full while its link was "
    "down.": "Norte: its proxy dropped 12 traps",
    "Broker Norte's network sent no trap for 2 h (alert after 1 h): a link may have changed.": (
        "Norte: no traps arriving"
    ),
    "3 situations nobody has touched for over an hour still hold an active alarm.": (
        "Situations waiting for over an hour: 3"
    ),
}


def _literals() -> str:
    """Every module's text with its string pieces joined, so a sentence split over lines is one."""
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in SOURCE.rglob("*.py")
        if path.name != "headlines.py"
    )
    return re.sub(r'"\s*\n\s*f?"', "", text)


def test_every_rule_names_a_warning_the_source_writes() -> None:
    """A rule whose words no module writes any more would hide nothing and mislead whoever reads the
    table: the constant words of each pattern are looked for in the source."""
    source = _literals()
    for pattern, _title, _href in headlines.RULES:
        words = max(re.split(r"\(\?P<\w+>[^)]*\)|\\d\+|\^|\?", pattern), key=len)
        words = words.replace("\\", "").strip()
        assert words in source, f"no warning says {words!r} ({pattern})"


def test_the_headline_of_each_warning() -> None:
    for text, title in WRITTEN.items():
        assert headlines.headline(text).title == title


def test_a_warning_no_rule_names_is_shown_by_its_first_clause() -> None:
    assert headlines.headline("The trap queue is 80% full.") == ("The trap queue is 80% full", None)
    long = headlines.headline("A sentence that goes on " * 12).title
    assert len(long) == headlines.LONGEST and long.endswith("…")


def test_a_figure_that_only_ticks_on_is_the_same_warning() -> None:
    """Dismissing "the last backup finished 27 h ago" lasts past the next hour; a disk that goes on
    filling is said again."""
    ago = "The last successful backup finished {} ago (every {} is expected)."
    assert notice_digest(ago.format("27 h", "1 d")) == notice_digest(ago.format("28 h", "1 d"))
    disk = "The data filesystem is {}% full (warning at 85%)."
    assert notice_digest(disk.format(86)) == notice_digest(disk.format(88))
    assert notice_digest(disk.format(86)) != notice_digest(disk.format(91))
