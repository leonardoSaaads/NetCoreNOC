"""The report of a trace, as mtr gives it, and where the path degrades (ADR #533).

Pure: :mod:`probes` sends the packets and fills one :class:`Hop` per TTL; :func:`report` turns
them into mtr's table and the values a routine reads (``reached``, ``loss_pct``, ``worst_hop``…).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

__all__ = ["JUMP_MS", "JUMP_SHARE", "Hop", "number", "report"]


@dataclass
class Hop:
    """One TTL of a trace: who answered it (most often), and each probe's round trip or None."""

    ttl: int
    rtts: list[float | None] = field(default_factory=list)
    addresses: Counter[str] = field(default_factory=Counter)
    unreachable: bool = False

    @property
    def address(self) -> str:
        return self.addresses.most_common(1)[0][0] if self.addresses else "???"

    @property
    def loss(self) -> float:
        lost = sum(1 for r in self.rtts if r is None)
        return round(100.0 * lost / len(self.rtts), 1) if self.rtts else 100.0

    def times(self) -> tuple[float, float, float] | None:
        got = [r for r in self.rtts if r is not None]
        return (min(got), sum(got) / len(got), max(got)) if got else None


def number(value: float) -> str:
    return f"{value:.1f}"


def report(hops: list[Hop], reached: bool) -> tuple[str, dict[str, str]]:
    """mtr's report, and the values a routine reads from it: whether the target answered, how many
    hops, the last one that answered, the loss and time at the end, and **where it degrades**
    (``degraded``, ``worst_hop``) — the first hop from which packets are lost all the way to the
    end, else the hop where the round trip jumps most, when that jump is worth naming
    (:data:`JUMP_MS`)."""
    head = f"{'HOP':>4}  {'ADDRESS':<40} {'LOSS%':>6} {'SNT':>4}"
    lines = [head + "".join(f" {name:>7}" for name in ("BEST", "AVG", "WRST"))]
    for hop in hops:
        times = hop.times()
        cells = [number(t) for t in times] if times else ["", "", ""]
        lines.append(
            f"{hop.ttl:>4}  {hop.address:<40} {hop.loss:>6.1f} {len(hop.rtts):>4} "
            + " ".join(f"{c:>7}" for c in cells)
            + ("  (unreachable)" if hop.unreachable else "")
        )
    last = hops[-1] if hops else None
    # Where the trace stops: the last hop that answered — not the silence after it.
    answered = [h for h in hops if h.addresses]
    values = {
        "reached": "yes" if reached else "no",
        "hops": str(len(hops)),
        "last_hop": answered[-1].address if answered else "",
        "loss_pct": number(last.loss if last else 100.0),
    }
    end = last.times() if last else None
    if end:
        values["rtt_avg_ms"] = number(end[1])
    worst, why = _worst(hops)
    values["degraded"] = "yes" if worst is not None else "no"
    if worst is not None:
        values["worst_hop"] = worst.address
        values["worst_hop_ttl"] = str(worst.ttl)
        values["worst_hop_loss_pct"] = number(worst.loss)
        values["worst_why"] = why
    return "\n".join(lines), values


#: A jump in round trip worth naming: at least this many milliseconds, and this share of the whole.
JUMP_MS, JUMP_SHARE = 10.0, 0.3


def _worst(hops: list[Hop]) -> tuple[Hop | None, str]:
    answering = [h for h in hops if h.addresses]
    for i, hop in enumerate(answering):
        if hop.loss > 0 and all(h.loss > 0 for h in answering[i:]):
            return hop, "loss from here to the end"
    timed = [(h, t[1]) for h in answering if (t := h.times()) is not None]
    if not timed:
        return None, ""
    whole = max(avg for _h, avg in timed)
    previous, jump, at = 0.0, 0.0, None
    for hop, avg in timed:
        if avg - previous > jump:
            jump, at = avg - previous, hop
        previous = avg
    if at is None or jump < max(JUMP_MS, JUMP_SHARE * whole):
        return None, ""
    return at, f"round trip +{number(jump)} ms at this hop"
