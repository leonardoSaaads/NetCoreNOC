"""The situation's derived name — **one implementation, two callers** (v0.16.0, DECISIONS #257).

A situation has always been `#{id}` everywhere in the console and in the API, and the id remains
the identity: it is what gets pasted into a chat during an incident, and a name is a *label on it*,
never a key. What this module adds is the label the server derives.

## What a derived name is, and what it is not

A **derived** name is a *projection* of facts already in the database: recomputable, it changes
when membership changes, and it is evidence of nothing. An **operator's** name is a *label* and
carries provenance. They live in two columns for that reason. Since v0.26.0 a model may name a
situation too — autonomy's `naming` grade, off until an admin switches it on (ADR #412) — and it
writes a third column, `model_name`, never an operator's; the console says which name it shows.
A model's name above a grouping an operator is judging can lean on the judgement, which is why the
grade is opt-in, attributed, and judged by the operators' renames.

## Why membership, and only membership

The name is a function of the member count and the **distinct device addresses** of the members.
Not the root alarm: `set_root` runs on every activation and the root moves, so a name that named
the root would either go stale or cost a rewrite per trap. Membership is the coarser input and it
is the one that changes rarely, which is what lets the stored column be refreshed exactly where
`situation_alarm` changes and therefore never be stale.

Not an operator's device **label**, either: that is free text somebody typed, and folding it into a
name the *server* computed would make an operator's own words indistinguishable from a projection —
beside `operator_name`, in the same card. The address is validated at ingest.

## Why this is in `crosscutting/shaping/`

Because two layers call it and they may not call each other. `store/situations/situations.py` writes
the stored value from the **full** membership; `crosscutting/shaping/project.py` recomputes it from
the membership a **restricted or below-editor** reader can actually see. A second implementation
would be a scope leak waiting to happen — `Storm -> 10.0.0.1` served to a reader who may not see
`10.0.0.1` discloses an address the redaction elsewhere is careful never to carry — so there is one
function and the projection is a different *input*, not a different rule.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

__all__ = ["NO_MEMBERS", "coarsen_situation_name", "derive_situation_name"]

#: What an empty bag is called. A real state: a situation whose members have all been moved away by
#: an operator still exists, still has a history, and still needs a heading.
NO_MEMBERS = "(no members)"

#: The longest name this function will produce. Not a validation — the inputs are validated
#: addresses and a count — but a bound, so a 500-device storm cannot put a 9 000-character string
#: in a column, an SSE frame and a card heading.
MAX_NAME_CHARS = 120

#: Members at which a grouping is called a storm by name.
#:
#: **Declared here rather than imported, because `crosscutting` may not import `engine`** — that
#: is the layering the whole package rests on and a name is not worth inverting it for. The value
#: is `engine.correlate.learn.STORM_ALARMS`, and
#: `tests/security/test_shaping.py::test_the_storm_threshold_in_a_name_is_the_engines_own` asserts
#: the two are equal rather than trusting this comment, so the day one moves the other goes red.
STORM_ALARMS = 50


def derive_situation_name(
    addresses: Iterable[str], member_count: int, device_count: int | None = None
) -> str:
    """The situation's name, from the addresses of its members' devices and how many there are.

    Four forms, and each says something an operator acts on differently:

    ======================  =========================================
    one device, one member  ``10.0.0.1``
    one device, many        ``Storm -> 10.0.0.1``
    two devices, two        ``10.0.0.1 <-> 10.0.0.2``
    anything else           ``Storm -> 10.0.0.1 and 3 more``
    ======================  =========================================

    The two-device pair is the fibre-cut shape — two network elements, one fault between them — and
    it is the one grouping whose *shape* is the whole diagnosis. Everything wider is a storm, and
    the useful fact about a storm is where it starts, so the lowest address leads and the rest are
    counted rather than listed.

    ``addresses`` need not be sorted or unique; both are done here, so a caller cannot change the
    answer by changing the order it reads rows in. Ordering is by string, which is stable and is
    what the API and the console already sort addresses by — numeric ordering of dotted quads would
    be a second convention for no gain.

    ``member_count`` is passed separately rather than taken as ``len(addresses)`` because the two
    genuinely differ: a 500-alarm storm on one OLT has one address and five hundred members, and
    the name has to say the second thing.

    ``device_count`` is the same argument once more, and it exists so a caller may pass **fewer
    addresses than it has**. Only three are ever read — the forms turn on "one device", "exactly
    two", and "wider", and the widest names the lowest address and counts the rest — so the store
    reads `LIMIT 3` and passes the true `COUNT(DISTINCT)` beside it rather than fetching five
    hundred rows to throw all but one away. It defaults to the number of distinct addresses given,
    which is what the projection wants: there, the addresses *are* everything the reader may see.

    A ``device_count`` below the number of addresses supplied is raised to it rather than trusted.
    The two are then consistent by construction, and the alternative — a name claiming "and -2
    more" — is the kind of arithmetic that holds for every input except the one that matters.
    """
    unique = sorted({address for address in addresses if address})
    devices = max(len(unique), device_count if device_count is not None else 0)
    if member_count <= 0 or not unique:
        return NO_MEMBERS
    # **"Storm" is reserved for a storm** (v0.19.0, F139). Every form above except the single
    # alarm used to open with it, so a live queue of seventeen situations read `Storm -> …`
    # seventeen times — including on a grouping of two alarms — and the one word on the row that
    # was supposed to tell an operator what they were looking at told them nothing at all. The
    # threshold is `STORM_ALARMS`, which is the count the *engine* already treats as a storm when
    # it damps learning; a second, different number for the same word would be how the name and
    # the behaviour drift apart.
    storm = member_count >= STORM_ALARMS
    lead = f"Storm -> {unique[0]}" if storm else unique[0]
    if devices == 1:
        name = lead
    elif devices == 2 and member_count == 2:
        name = f"{unique[0]} <-> {unique[1]}"
    else:
        name = f"{lead} and {devices - 1} more"
    return name[:MAX_NAME_CHARS]


def coarsen_situation_name(name: Any, coarsen: Callable[[Any], Any]) -> Any:
    """A derived name with every address in it coarsened, for a reader below `editor`.

    **The field axis's half of the same leak the scope axis handles by recomputation.** Every other
    address a viewer receives is coarsened to its network — `ip`, `device_ip`, `device` — and a name
    the server built *out of* those addresses had been carrying them past that rule intact:
    `Storm -> 127.0.0.2` served to a principal who is shown `127.0.0.0/24` everywhere else. Caught
    by `tests/security/test_shaping.py::test_sse_stream_graph_is_shaped_for_viewer`, which asserts
    on the stream's raw text rather than on a field, and is therefore the only guard that could see
    it.

    Written against the **token**, not against the grammar: every whitespace-separated word that
    parses as an address is coarsened and everything else passes through unchanged. A later release
    that adds a fifth name form cannot reintroduce the leak by changing the separators, which a
    grammar-aware version would allow — the guard would still be green and the name would still
    carry an address.

    `coarsen` is passed in rather than imported: `fields.py` owns what coarsening *means* and this
    module owns what a name *is*, and the import would run the wrong way (`fields` already imports
    nothing from here, and this package's layering keeps it that way).
    """
    if not isinstance(name, str) or not name:
        return name
    return " ".join(str(coarsen(token)) for token in name.split(" "))
