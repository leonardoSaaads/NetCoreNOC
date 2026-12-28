"""A broker reads a device for the NOC, when both agreed that it may (ADR #613).

**The NOC is never given the access.** It names the device and the objects; the broker that watches
the device reads them with an access of its own and hands over what the device said. So what a
custodian answers for (the vault) and what a broker's admin answers for stay two things, and either
of the two can end this at once.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from netcorenoc.engine.noc.stepact import Loan
from netcorenoc.engine.watch.reader import Job, Reader

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.store import Store

__all__ = ["Lending"]


class Lending:
    def __init__(self, store: Store, reader: Reader) -> None:
        self.store, self.reader = store, reader

    async def read(
        self, host: str, customers: Sequence[int], oids: Sequence[str], within: float
    ) -> Loan | None:
        """`stepact.Lend`: these objects of a device of one of these customers, or None when no
        broker of theirs lends itself for it."""
        async with self.store.reading():
            broker = await self.store.lending_broker(host, customers)
        if broker is None:
            return None
        job = Job(host, get=list(oids))
        reading = (await self.reader.read(broker, [job], within=within))[job.id]
        return Loan(int(broker["id"]), str(broker["name"]), reading.values, reading.error)
