"""How each circuit is now, and why (ADR #614).

What a customer asks of a circuit is one word, and the fact behind it:

* **up** — every port of its path that is read is up, and no alarm reaches it;
* **quiet** — no alarm reaches it. Its ports are not read, so nobody measured that it is up, and
  this says no more than what is known;
* **at_risk** — it stands on what protects it: a longer way (`impact.py`);
* **affected** — a port of its path is down or switched off, a device of it does not answer, or no
  way is left between its ends;
* **unknown** — its path names no device here.

The ports read come first: a device that says a port is down is believed before any trap. Pure.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from netcorenoc.engine.noc import impact
from netcorenoc.engine.noc.impact import AFFECTED, AT_RISK, Fault, Names

__all__ = ["QUIET", "STATES", "UNKNOWN", "UP", "Now", "View", "counted", "marks", "view"]

UP, QUIET, UNKNOWN = "up", "quiet", "unknown"
#: The worst first, as a list shows them.
STATES = (AFFECTED, AT_RISK, UNKNOWN, QUIET, UP)
#: A port not read for this long is not known to be as it was: three turns of `watch/ports.py`.
FRESH_S = 200.0
_WORDS = {"down": "is down", "off": "is switched off"}


@dataclass(frozen=True)
class Now:
    state: str
    why: str = ""
    since: float = 0.0


@dataclass(frozen=True)
class View:
    """One circuit as it is: its state, and hop by hop which device and ports it means."""

    now: Now
    hops: list[tuple[int | None, list[Mapping[str, Any]]]]


def marks(
    circuits: Iterable[Mapping[str, Any]], names: Names, whose: Mapping[int, int]
) -> dict[int, set[str]]:
    """The ports to read: those the circuits' paths name on elements in ``whose`` (element →
    customer) — each circuit's on its own customer's devices alone. A hop that names a device and
    no port is looked for by the circuit's name, which networks write on the port."""
    out: dict[int, set[str]] = defaultdict(set)
    for circuit in circuits:
        customer = int(circuit["customer_id"])
        if impact.over(circuit):
            continue
        for hop in circuit["path"]:
            ne_id = names.of(customer, hop)
            if ne_id is None or whose.get(ne_id) != customer:
                continue
            out[ne_id].update(_ports(circuit, hop, names.called[ne_id]))
    return dict(out)


def _ports(
    circuit: Mapping[str, Any], hop: Mapping[str, Any], device: Collection[str]
) -> list[str]:
    """What a hop's port is looked for by; as `watched_port` keeps it."""
    ports = impact.ports_of(hop, device) or [str(circuit["designation"])]
    return [port[:120] for port in ports]


def view(
    circuits: Sequence[Mapping[str, Any]],
    elements: Collection[Mapping[str, Any]],
    cables: Iterable[Mapping[str, Any]],
    failed: Mapping[int, Fault],
    ports: Iterable[Mapping[str, Any]],
    sees: Callable[[int], bool],
    now: float,
) -> dict[int, View]:
    """Each circuit as it is now, by its id. An element ``sees`` refuses is never named, and its
    ports are not shown."""
    names = Names(elements)
    known = {int(e["id"]): str(e["label"] or e["sys_name"] or e["ip"]) for e in elements}
    read = {(int(p["ne_id"]), str(p["port"])): p for p in ports}
    hit = {
        int(r.circuit["id"]): Now(r.state, r.why, r.since)
        for r in impact.reached(failed, elements, cables, circuits, sees).circuits
    }
    out = {}
    for circuit in circuits:
        hops: list[tuple[int | None, list[Mapping[str, Any]]]] = []
        for hop in circuit["path"]:
            ne_id = names.of(int(circuit["customer_id"]), hop)
            if ne_id is None or not sees(ne_id):
                hops.append((None, []))
                continue
            device = names.called[ne_id]
            there = [read[ne_id, p] for p in _ports(circuit, hop, device) if (ne_id, p) in read]
            if not impact.ports_of(hop, device):  # looked for by our guess: not there is no news
                there = [port for port in there if port["if_index"] is not None]
            hops.append((ne_id, there))
        out[int(circuit["id"])] = View(
            _now(hops, hit.get(int(circuit["id"])), known, now, _placed(circuit, names)), hops
        )
    return out


def _placed(circuit: Mapping[str, Any], names: Names) -> bool:
    return any(names.of(int(circuit["customer_id"]), hop) is not None for hop in circuit["path"])


def _now(
    hops: Collection[tuple[int | None, Sequence[Mapping[str, Any]]]],
    hit: Now | None,
    known: Mapping[int, str],
    now: float,
    placed: bool,
) -> Now:
    fresh = [
        (ne_id, port)
        for ne_id, ports in hops
        for port in ports
        if port["state"] and port["read_at"] and now - port["read_at"] <= FRESH_S
    ]
    for ne_id, port in fresh:
        if ne_id is not None and port["state"] in _WORDS:
            called = port["name"] or port["port"]
            why = f"{called} on {known[ne_id]} {_WORDS[port['state']]}"
            return Now(AFFECTED, why, _began(port["since"] or 0.0, hit))
    if hit is not None:
        return hit
    if fresh:
        every = sum(len(ports) for _ne, ports in hops)
        why = f"{len(fresh)} of its {every} ports read" if len(fresh) < every else ""
        return Now(UP, why, max(port["since"] or 0.0 for _ne, port in fresh))
    return Now(QUIET) if placed else Now(UNKNOWN)


def _began(read: float, hit: Now | None) -> float:
    """A port is read once a minute, and the alarm of the same fault says when it was."""
    told = hit.since if hit is not None and hit.state == AFFECTED else 0.0
    return told if 0.0 < told < read <= told + FRESH_S else read


def counted(views: Iterable[View]) -> dict[str, int]:
    found = Counter(v.now.state for v in views)
    return {state: found[state] for state in STATES}
