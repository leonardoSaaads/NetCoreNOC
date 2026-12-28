"""Reading a broker's devices with the broker's own access, from wherever they are (ADR #612).

One way to ask — :meth:`Reader.read`, a few jobs of one broker — and two ways it is done. The
appliance reads the devices it reaches itself, in threads. Behind a remote proxy it leaves the jobs
for the proxy, which asks for them every few seconds, reads, and tells what came: whoever asked
waits for that here and does not see the difference.

**What goes to a proxy**: the jobs, and the accesses those jobs name — of its own broker alone, the
one its token says it is — in the answer to a call it made, which it makes over HTTPS or not at all.
It keeps them in memory for as long as the readings take, and has them again with the next jobs.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import ipaddress
import json
import logging
import time
import zlib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from secrets import token_hex
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.sealing import brokeraccess
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.watch.access import SNMP
from netcorenoc.ingest.wire import reading, snmpread, usm
from netcorenoc.ingest.wire.reading import Login, Reading

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.store import Store

__all__ = ["PACE_S", "Job", "Reader"]

log = logging.getLogger("netcorenoc")

#: How often a proxy with devices to read is to call: its answer brings the next jobs.
PACE_S = 10
#: A proxy that has not said a job is done by then is given it again, or whoever asked gives up.
AGAIN_S = 90.0
#: A proxy calls at least this often, whatever else it does (`forwarder.HEARTBEAT_S`, and a margin).
CALLS_S = 75.0
#: The most jobs a proxy is given at once; the next ones go when it calls again.
HANDED = 200
#: The most a proxy's packed answer may open to: its body is at most 1 MiB, and zeros pack well.
MAX_OPENED = 32 * 1024 * 1024

NOT_CALLING = "the proxy did not answer"


@dataclass
class Job:
    """One device to read: its address, and which objects."""

    ip: str
    get: Sequence[str] = ()
    walk: Sequence[str] = ()
    id: str = field(default_factory=lambda: token_hex(6))


@dataclass
class _Left:
    """A job waiting for its broker's proxy."""

    document: dict[str, Any]
    done: asyncio.Future[Reading]
    given_at: float = 0.0


class Reader:
    """The readings under way, of every broker."""

    def __init__(self, store: Store, read: reading.Read | None = None) -> None:
        self.store = store
        self._read = read or _direct
        self.known: dict[int, dict[str, str]] = {}  # broker → address → the access it answers to
        self.left: dict[int, dict[str, _Left]] = {}  # broker → the jobs its proxy is to do

    async def _logins(self, broker_id: int) -> list[tuple[dict[str, Any], dict[str, str]]]:
        async with self.store.reading():
            rows = await self.store.broker_access_sealed(broker_id, SNMP)
        out = []
        for row in rows:
            try:
                out.append((row, brokeraccess.opened(row)))
            except VaultError:
                log.warning("broker %d: its access %d cannot be opened", broker_id, row["id"])
        return out

    async def read(
        self,
        broker: Mapping[str, Any],
        jobs: Collection[Job],
        *,
        within: float = 120.0,
        only: int | None = None,
    ) -> dict[str, Reading]:
        """What each job brought, by its id. Every job has an answer, if only why it has none.
        ``only``: with that access and no other."""
        broker_id = int(broker["id"])
        opened = await self._logins(broker_id)
        if only is not None:
            opened = [(row, fields) for row, fields in opened if row["id"] == only]
        documents = []
        for job in jobs:
            use = [str(row["ref"]) for row, _fields in opened if _covers(str(row["host"]), job.ip)]
            documents.append(
                {
                    "id": job.id,
                    "ip": job.ip,
                    "get": list(job.get),
                    "walk": list(job.walk),
                    "use": use,
                }
            )
        if broker["intake"] == "proxy":
            out = await self._by_proxy(broker_id, documents, within)
        else:
            out = await self._from_here(broker_id, documents, opened)
        ids = {str(row["ref"]): int(row["id"]) for row, _fields in opened}
        used = {ids[r.by] for r in out.values() if r.by in ids}
        if used:
            async with self.store.lock:
                await self.store.broker_access_used(used, time.time())
                await self.store.commit()
        return out

    async def _from_here(
        self,
        broker_id: int,
        documents: list[dict[str, Any]],
        opened: Sequence[tuple[Mapping[str, Any], Mapping[str, str]]],
    ) -> dict[str, Reading]:
        logins = {
            str(row["ref"]): Login(
                int(row["port"]), snmpread.Access.of(str(row["protocol_version"]), fields)
            )
            for row, fields in opened
        }
        out: dict[str, Reading] = {}
        known = self.known.setdefault(broker_id, {})
        await asyncio.to_thread(
            reading.carry_out_all, documents, logins, self._read, known, out.__setitem__
        )
        return out

    # -- through the broker's proxy ---------------------------------------------------------------

    async def _by_proxy(
        self, broker_id: int, documents: list[dict[str, Any]], within: float
    ) -> dict[str, Reading]:
        out = {d["id"]: Reading({}, error="no access for it") for d in documents if not d["use"]}
        loop = asyncio.get_running_loop()
        waiting = {d["id"]: _Left(d, loop.create_future()) for d in documents if d["id"] not in out}
        left = self.left.setdefault(broker_id, {})
        left.update(waiting)
        started = time.monotonic()
        try:
            pending = {job.done for job in waiting.values()}
            while pending and (spent := time.monotonic() - started) < within:
                if spent >= CALLS_S and not any(job.given_at for job in waiting.values()):
                    break  # it does not call: nobody waits a whole round to learn that
                _done, pending = await asyncio.wait(pending, timeout=min(5.0, within - spent))
        finally:
            for job_id in waiting:
                left.pop(job_id, None)
        for job_id, job in waiting.items():
            out[job_id] = job.done.result() if job.done.done() else Reading({}, error=NOT_CALLING)
        return out

    async def orders(self, broker_id: int) -> dict[str, Any]:
        """What a proxy that calls is to do: when to call again, and what to read now with the
        accesses it needs for that."""
        out: dict[str, Any] = {"pace": 2 if self.left.get(broker_id) else PACE_S}
        now = time.monotonic()
        due = [
            job
            for job in self.left.get(broker_id, {}).values()
            if not job.given_at or now - job.given_at >= AGAIN_S
        ][:HANDED]
        if not due:
            return out
        named = {ref for job in due for ref in job.document["use"]}
        access = {
            str(row["ref"]): {
                "port": int(row["port"]),
                "version": str(row["protocol_version"]),
                "fields": fields,
            }
            for row, fields in await self._logins(broker_id)
            if row["ref"] in named
        }
        for job in due:
            job.given_at = now
        return {**out, "access": access, "jobs": [job.document for job in due]}

    async def told(self, broker_id: int, text: str) -> int:
        """What a proxy read, as it packed it. Raises ``ValueError`` when it is not that; a job it
        was not given, or that nobody waits for any more, is let go."""
        left, kept = self.left.get(broker_id, {}), 0
        for job_id, reading_ in (await asyncio.to_thread(_opened, text, set(left))).items():
            job = left.get(job_id)
            if job is not None and not job.done.done():
                job.done.set_result(reading_)
                kept += 1
        return kept


def _direct(
    ip: str, port: int, access: snmpread.Access, *, get: Sequence[str], walk: Sequence[str]
) -> snmpread.Values:
    return snmpread.read(ip, port, access, usm.cipher, get=get, walk=walk)


def _opened(text: str, wanted: Collection[str]) -> dict[str, Reading]:
    try:
        opener = zlib.decompressobj()
        opened = opener.decompress(base64.b64decode(text, validate=True), MAX_OPENED)
        if opener.unconsumed_tail:
            raise ValueError("too large")
        told = json.loads(opened)
    except (binascii.Error, zlib.error, UnicodeDecodeError) as exc:
        raise ValueError("not a packed reading") from exc
    if not isinstance(told, dict):
        raise ValueError("not a packed reading")
    return {job_id: reading.unpacked(told[job_id]) for job_id in told if job_id in wanted}


def _covers(host: str, ip: str) -> bool:
    address, net = ipaddress.ip_address(ip), ipaddress.ip_network(host)
    return address.version == net.version and address in net
