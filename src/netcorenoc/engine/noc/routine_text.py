"""Finding a word or a number in what equipment answered (ADRs #533, #594).

Equipment answers for a person to read: a label, a run of spaces or dots, the value. These find the
value after its label and nothing else, and know when the equipment says that it has none.

Split from `routine_eval.py` at the 400-line guard. Pure.
"""

from __future__ import annotations

import math
import re

__all__ = ["after", "number", "number_after"]

#: A number as equipment prints it, an error rate's exponent included (``8.78E-04``).
_NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
#: What stands between a label and its value: spaces, a colon, a table's bars.
_GAP = r"[\s:=|]*"
#: Where the value would be, the words equipment writes when it has none.
_ABSENT = re.compile(
    _GAP + r"(?:n/?a|not available|unavailable|unknown|none|nan|[-+]?inf|-{1,3})(?=[\s|,;)]|\Z)",
    re.IGNORECASE,
)


def _past(text: str, label: str) -> str | None:
    """What follows ``label``, or None when the text does not have it. Spaces match any run of
    them: equipment lines its columns up with more than one (``PREFEC  BER``)."""
    words = r"\s+".join(re.escape(word) for word in label.split())
    found = re.search(words, text, re.IGNORECASE) if words else None
    return text[found.end() :] if found else None


def after(text: str, label: str) -> str | None:
    """The word after ``label``, past any ``:``, ``=`` or ``|`` (``LinkStatus : DOWN`` →
    ``DOWN``)."""
    rest = _past(text, label)
    found = re.match(_GAP + r"(\S+)", rest) if rest is not None else None
    return found.group(1)[:200] if found else None


def number_after(text: str, label: str) -> str | None:
    """The number after ``label``; None when the equipment says there is none (``OSNR : N/A``),
    where the next number belongs to something else."""
    rest = _past(text, label)
    if rest is None or _ABSENT.match(rest):
        return None
    found = _NUMBER.search(rest)
    return found.group(0) if found else None


def number(value: str | None) -> float | None:
    """The number, when it is one a chart can hold: a device may well print ``nan``."""
    try:
        found = float(value) if value is not None else math.nan
    except ValueError:
        return None
    return found if math.isfinite(found) else None
