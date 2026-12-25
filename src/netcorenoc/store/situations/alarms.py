"""The alarm table: dedup by fingerprint, clear, flap flag, and quarantine.

Inherits :class:`DeviceMixin` because :meth:`ingest` resolves the NE (the device, ADR #452), class
and level-0 entity before it can write a row. That is one of exactly two sibling-inheritance edges
in this package (DECISIONS #88); the alternative — restating four signatures on :class:`StoreBase`
— would have needed stub bodies, and a stub that resolves instead of the real method is a silent
no-op write.
"""

from __future__ import annotations

import json

from netcorenoc.ingest.wire.events import QuarantinedPacket, TrapEvent
from netcorenoc.store.core.types import IngestResult
from netcorenoc.store.network.devices import DeviceMixin


class AlarmMixin(DeviceMixin):
    async def ingest(
        self,
        event: TrapEvent,
        entity_id: int | None = None,
        instance: str | None = None,
        severity: str | None = None,
        severity_rank: int | None = None,
        severity_source: str | None = None,
        broker_id: int = 1,
    ) -> IngestResult:
        """Dedup by fingerprint: a repeat bumps count/last_seen; a re-raise re-activates.

        The dedup key is (ne_id, class_id, instance) — the device is the element since ADR #452,
        and at level 0 this is exactly the entity fingerprint (one entity per NE), which is what
        preserves cold-start parity (§5.2). entity_id is recorded on every alarm so the entity
        model is populated from day one; the profiler (S4/S5) only ever adds deeper entities.
        """
        ne_id = device_id = await self.ne_id(event.device, event.ts, broker_id)
        class_id = await self.class_id(event.trap_oid, event.ts)
        # The engine resolves the entity and dedup instance (promotion-aware, S5). Defaults —
        # the level-0 entity and the heuristic instance — reproduce v0.2.0 exactly (parity).
        if entity_id is None:
            entity_id = await self.entity_level0(ne_id, event.device, event.ts)
        inst = event.instance if instance is None else instance
        cur = await self.conn.execute(
            "SELECT id, status, entity_id, last_seen FROM alarm "
            "WHERE ne_id=? AND class_id=? AND instance=?",
            (ne_id, class_id, inst),
        )
        existing = await cur.fetchone()
        varbinds = json.dumps([v.model_dump() for v in event.varbinds])
        if existing is None:
            # ADR #542: its clear came first, by another path — stored as the fault that ended.
            cleared = await self._cleared_early(ne_id, class_id, inst, event.ts)
            cur = await self.conn.execute(
                "INSERT INTO alarm (ne_id, entity_id, class_id, instance, status, first_seen, "
                "last_seen, cleared_at, varbinds, community_tag, severity, severity_rank, "
                "severity_source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                (
                    ne_id,
                    entity_id,
                    class_id,
                    inst,
                    "active" if cleared is None else "cleared",
                    event.ts,
                    event.ts if cleared is None else cleared,
                    cleared,
                    varbinds,
                    event.community_tag or None,
                    severity,
                    severity_rank,
                    severity_source,
                ),
            )
            row = await cur.fetchone()
            assert row is not None
            return IngestResult(
                int(row[0]), device_id, class_id, cleared is None, 1, entity_id,
                stale=cleared is not None,
            )  # fmt: skip
        # **A trap older than what the alarm already knows changes nothing but its count** (ADR
        # #542). Traps can arrive out of order: a proxy's spool drained after its link came back, a
        # standby's spool handed to the leader after a failover, a batch replayed after a database
        # failover. A raise older than the clear that ended the alarm must not reopen it, and a
        # repeat older than the last one must not move `last_seen` back or replace the newer
        # varbinds and severity. A device's clear sets `last_seen` to its own time, so one
        # comparison covers both. Both are the time the trap arrived, on the clock that received
        # it: one device's raise and clear come through the same receiver. A hand-clear is never
        # compared — its time is the appliance's clock, not the receiver's, and a skewed proxy clock
        # must not swallow a real new fault: a raise newer than the last trap reopens the alarm.
        known = float(existing["last_seen"])
        if event.ts < known:
            cur = await self.conn.execute(
                "UPDATE alarm SET count=count+1 WHERE id=? RETURNING count",
                (int(existing["id"]),),
            )
            row = await cur.fetchone()
            assert row is not None
            kept = int(existing["entity_id"]) if existing["entity_id"] is not None else entity_id
            return IngestResult(
                int(existing["id"]), device_id, class_id, False, int(row[0]), kept, known, True
            )
        # A placed severity refreshes the active alarm's current severity; COALESCE keeps the last
        # known value when a later trap omits the field (never silently downgrades to NULL).
        #
        # **The provenance moves with the value, in the same statement** (v0.21.0). Two COALESCEs
        # over one source would let a trap that carries no severity leave the previous value beside
        # a provenance that had been overwritten, and a row claiming `standard` for a value no trap
        # ever stated is exactly the fabrication prime directive 2 forbids. They are written from
        # the same `severity` parameter, so the pair is always one trap's statement.
        cur = await self.conn.execute(
            "UPDATE alarm SET count=count+1, last_seen=?, varbinds=?, status='active', "
            "cleared_at=NULL, severity=COALESCE(?, severity), "
            "severity_rank=COALESCE(?, severity_rank), "
            "severity_source=CASE WHEN CAST(? AS text) IS NULL THEN severity_source ELSE ? END "
            "WHERE id=? RETURNING count",
            (
                event.ts,
                varbinds,
                severity,
                severity_rank,
                severity,
                severity_source,
                int(existing["id"]),
            ),
        )
        row = await cur.fetchone()
        assert row is not None
        activated = str(existing["status"]) != "active"
        # A re-raise keeps its original entity (forward-only): use the stored entity_id.
        kept = int(existing["entity_id"]) if existing["entity_id"] is not None else entity_id
        previous = float(existing["last_seen"])
        return IngestResult(
            int(existing["id"]), device_id, class_id, activated, int(row[0]), kept, previous
        )

    async def clear_alarm(
        self, device_id: int, raise_class_id: int, instance: str, ts: float, keep: bool = True
    ) -> int | None:
        """Mark the matching active alarm cleared; returns its id, or None if absent — or if the
        clear is older than the alarm's last raise (ADR #542): a clear that arrives late, after a
        newer raise, describes a fault that ended before the current one began.

        A clear that ended nothing is kept (ADR #542) for a raise that arrives after it and is
        older: a cleared alarm's ``last_seen`` moves up to it, so the guard in `ingest` stores that
        raise as counted and still cleared; a key with no alarm yet keeps it in
        ``alarm_early_clear``. A clear never moves a newer raise's ``last_seen``."""
        cur = await self.conn.execute(
            "UPDATE alarm SET status='cleared', cleared_at=?, last_seen=? "
            "WHERE ne_id=? AND class_id=? AND instance=? AND status='active' AND last_seen <= ? "
            "RETURNING id",
            (ts, ts, device_id, raise_class_id, instance, ts),
        )
        row = await cur.fetchone()
        if row:
            return int(row[0])
        if keep:
            key = (device_id, raise_class_id, instance)
            cur = await self.conn.execute(
                "SELECT status FROM alarm WHERE ne_id=? AND class_id=? AND instance=?", key
            )
            found = await cur.fetchone()
            if found is None:
                await self.conn.execute(
                    "INSERT INTO alarm_early_clear (ne_id, class_id, instance, cleared_at) "
                    "VALUES (?, ?, ?, ?) ON CONFLICT (ne_id, class_id, instance) DO UPDATE "
                    "SET cleared_at=GREATEST(alarm_early_clear.cleared_at, EXCLUDED.cleared_at)",
                    (*key, ts),
                )
            elif str(found["status"]) == "cleared":
                await self.conn.execute(
                    "UPDATE alarm SET last_seen=GREATEST(last_seen, ?) "
                    "WHERE ne_id=? AND class_id=? AND instance=?",
                    (ts, *key),
                )
        return None

    async def _cleared_early(
        self, ne_id: int, class_id: int, instance: str, ts: float
    ) -> float | None:
        """When a clear that came first ended the fault this raise reports, its time — the clear
        kept by `clear_alarm`, then forgotten: the alarm row carries it from now on."""
        cur = await self.conn.execute(
            "DELETE FROM alarm_early_clear WHERE ne_id=? AND class_id=? AND instance=? "
            "RETURNING cleared_at",
            (ne_id, class_id, instance),
        )
        row = await cur.fetchone()
        return float(row[0]) if row is not None and float(row[0]) >= ts else None

    async def set_flapping(self, alarm_id: int, flapping: bool) -> None:
        await self.conn.execute(
            "UPDATE alarm SET is_flapping=? WHERE id=?", (int(flapping), alarm_id)
        )

    async def quarantine_packet(self, pkt: QuarantinedPacket) -> None:
        await self.conn.execute(
            "INSERT INTO quarantine (source, raw, reason, received_at, sha256, length, first8, "
            "sanitized) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pkt.source,
                pkt.raw,
                pkt.reason,
                pkt.ts,
                pkt.sha256,
                pkt.length,
                pkt.first8,
                int(pkt.sanitized),
            ),
        )
