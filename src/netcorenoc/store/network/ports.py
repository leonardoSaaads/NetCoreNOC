"""The ports that circuits pass, the ones in alarm, and what was read of them (ADR #614)."""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from typing import Any

from netcorenoc.ingest.vocabulary.ports import NAMED
from netcorenoc.store.core.base import StoreBase

__all__ = ["BY_INDEX", "KEEP_SAMPLES_S", "PortsMixin"]

KEEP_SAMPLES_S = 7 * 86400.0
#: What a reading writes, in this order.
_READ = (
    ("if_index", "bigint"),
    ("name", "text"),
    ("alias", "text"),
    ("objects", "text"),
    ("found_at", "timestamptz"),
    ("state", "text"),
    ("since", "timestamptz"),
    ("downs", "integer"),
    ("read_at", "timestamptz"),
    ("said", "text"),
    ("speed_bps", "float8"),
    ("in_bps", "float8"),
    ("out_bps", "float8"),
    ("errors_s", "float8"),
    ("rx_dbm", "float8"),
    ("tx_dbm", "float8"),
)
_SAMPLE = "in_bps, out_bps, errors_s, rx_dbm, tx_dbm"
#: How a port is called that no circuit names: the broker's own, read because it is in alarm. After
#: it, the interface's number, or its name where only a syslog line told of it.
BY_INDEX = "ifIndex."
#: An alarm that we raised ourselves: only what is ours is of that kind, and no packet makes it.
_OURS = "a.varbinds @> jsonb_build_array(jsonb_build_object('oid', ?::text, 'kind', 'own'))"
_NUMBER = "a.instance ~ '^[0-9]{1,10}$'"
_BROKER = "JOIN broker b ON b.id = n.broker_id AND b.enabled AND b.removed_at IS NULL "
#: Agreed on both sides (`store/network/access.py`), and the element is that customer's.
_LENT = (
    "EXISTS (SELECT 1 FROM broker_share h WHERE h.broker_id = b.id AND h.offered_at IS NOT NULL "
    "AND h.taken_at IS NOT NULL AND h.organization_id = b.organization_id "
    "AND COALESCE(n.organization_id, b.organization_id) = b.organization_id)"
)
_READABLE = (
    "EXISTS (SELECT 1 FROM broker_access x WHERE x.broker_id = b.id AND x.enabled "
    "AND x.kind <> 'gnmi' AND n.ip::inet <<= x.host::inet)"
)


class PortsMixin(StoreBase):
    async def lent_elements(self) -> dict[int, int]:
        """The elements whose ports the NOC may have read, both sides of their broker having
        agreed, and whose each is."""
        cur = await self.conn.execute(
            f"SELECT n.id, b.organization_id FROM ne n {_BROKER}WHERE {_LENT} "  # nosec B608
            "ORDER BY n.id"
        )
        return {int(r[0]): int(r[1]) for r in await cur.fetchall()}

    async def watch_ports(self, wanted: Mapping[int, Collection[str]]) -> int:
        """These ports and no others: what was known of the ones that stay is kept."""
        pairs = sorted({(ne_id, port[:120]) for ne_id, ports in wanted.items() for port in ports})
        ids, ports = [p[0] for p in pairs], [p[1] for p in pairs]
        await self.conn.execute(
            "DELETE FROM watched_port w WHERE NOT EXISTS (SELECT 1 FROM "
            "unnest(?::integer[], ?::text[]) AS k (ne_id, port) "
            "WHERE k.ne_id = w.ne_id AND k.port = w.port)",
            (ids, ports),
        )
        await self.conn.execute(
            "INSERT INTO watched_port (ne_id, port) SELECT k.ne_id, k.port "
            "FROM unnest(?::integer[], ?::text[]) AS k (ne_id, port) JOIN ne n ON n.id = k.ne_id "
            "ON CONFLICT (ne_id, port) DO NOTHING",
            (ids, ports),
        )
        return len(pairs)

    async def ports_in_alarm(self, oid: str, mark: str, most: int) -> list[tuple[int, str]]:
        """The ports that a device said are down, class ``oid``, and has not said are up: whose
        broker can ask it. The last ``most``, and none that carries our own ``mark``."""
        cur = await self.conn.execute(
            "SELECT a.ne_id, a.instance FROM alarm a "  # nosec B608 - fixed text
            f"JOIN alarm_class c ON c.id = a.class_id JOIN ne n ON n.id = a.ne_id {_BROKER}"
            "WHERE c.oid = ? AND a.status = 'active' AND length(a.instance) BETWEEN 1 AND 110 "
            f"AND NOT {_OURS} AND {_READABLE} "
            "ORDER BY a.last_seen DESC LIMIT ?",
            (oid, mark, most),
        )
        return [(int(r[0]), f"{BY_INDEX}{r[1]}") for r in await cur.fetchall()]

    async def ports_watched(self) -> list[dict[str, Any]]:
        """Each port to read, with its device and its broker. ``readable``: the broker has an access
        for that device. ``silent``: it does not answer, so there is nothing to ask it."""
        cur = await self.conn.execute(
            f"SELECT w.*, n.ip, n.broker_id, b.name AS broker, b.intake, {_READABLE} "  # nosec B608
            "AS readable, r.silent_since IS NOT NULL AS silent "
            f"FROM watched_port w JOIN ne n ON n.id = w.ne_id {_BROKER}"
            "LEFT JOIN ne_reach r ON r.ne_id = n.id "
            f"WHERE starts_with(w.port, '{BY_INDEX}') OR {_LENT} ORDER BY w.ne_id, w.id"
        )
        return [{**dict(r), "objects": json.loads(r["objects"])} for r in await cur.fetchall()]

    async def ports_read(self, rows: Collection[Mapping[str, Any]]) -> None:
        """What a turn found out, of every port at once."""
        if not rows:
            return
        columns: list[list[Any]] = [[int(row["id"]) for row in rows]]
        for name, _kind in _READ:
            columns.append([row[name] for row in rows])
        columns[1 + [n for n, _ in _READ].index("objects")] = [
            json.dumps(row["objects"], sort_keys=True) for row in rows
        ]
        sets = ", ".join(f"{n} = v.{n}{'::jsonb' if n == 'objects' else ''}" for n, _ in _READ)
        given = ", ".join(f"?::{kind}[]" for kind in ("bigint", *(k for _, k in _READ)))
        named = ", ".join(("id", *(n for n, _ in _READ)))
        await self.conn.execute(
            f"UPDATE watched_port w SET {sets} "  # nosec B608 - the columns above
            f"FROM unnest({given}) AS v ({named}) WHERE w.id = v.id",
            tuple(columns),
        )

    async def ports_sampled(self, ids: Collection[int], now: float) -> None:
        """Keep these ports' readings of now, and forget those of more than a week ago."""
        await self.conn.execute(
            f"INSERT INTO port_sample (port_id, at, {_SAMPLE}) "  # nosec B608 - fixed text
            f"SELECT id, ?, {_SAMPLE} FROM watched_port WHERE id = ANY(?) "
            "ON CONFLICT DO NOTHING",
            (now, sorted(ids)),
        )
        await self.conn.execute("DELETE FROM port_sample WHERE at < ?", (now - KEEP_SAMPLES_S,))

    async def port_alarms(self, oid: str, mark: str) -> list[dict[str, Any]]:
        """The ports with an active alarm of class ``oid``: where, since when, and ``ours`` when
        the alarm carries our own ``mark``, so that nobody but us says when it is over. A syslog
        line's text is in the same object, and is the device's word (ADR #615)."""
        cur = await self.conn.execute(
            f"SELECT a.ne_id, a.instance, a.last_seen, {_OURS} AS ours, "  # nosec B608
            "n.ip, n.broker_id FROM alarm a JOIN alarm_class c ON c.id = a.class_id "
            "JOIN ne n ON n.id = a.ne_id WHERE c.oid = ? AND a.status = 'active' ORDER BY a.id",
            (mark, oid),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def port_names(self, ne_id: int, class_id: int) -> list[tuple[int, str]]:
        """``(ifIndex, name)`` of the element's interfaces, as far as anything here says them: the
        ports that are read, the wiring, and the traps of class ``class_id`` that named theirs."""
        cur = await self.conn.execute(
            "SELECT if_index, name FROM watched_port "  # nosec B608 - fixed text
            "WHERE ne_id = ? AND if_index IS NOT NULL AND name <> '' "
            "UNION SELECT a_index, a_port FROM element_link "
            "WHERE a_ne_id = ? AND a_index IS NOT NULL AND a_port <> '' "
            "UNION SELECT z_index, z_port FROM element_link "
            "WHERE z_ne_id = ? AND z_index IS NOT NULL AND z_port <> '' "
            "UNION (SELECT CASE WHEN n.at ~ '^[0-9]{1,10}$' THEN n.at::bigint END, n.name "
            "FROM (SELECT substr(v.value->>'oid', length(c.oid) + 1) AS at, "
            "v.value->>'value' AS name FROM alarm a, jsonb_array_elements(a.varbinds) v, "
            "unnest(?::text[]) AS c (oid) WHERE a.ne_id = ? AND a.class_id = ? "
            "AND starts_with(v.value->>'oid', c.oid)) n LIMIT 5000)",
            (ne_id, ne_id, ne_id, list(NAMED), ne_id, class_id),
        )
        return [(int(r[0]), str(r[1])) for r in await cur.fetchall() if r[0] and r[1]]

    async def active_port(self, ne_id: int, class_id: int, instance: str) -> list[Any] | None:
        """What the active alarm of that port carries; None: it has none."""
        cur = await self.conn.execute(
            "SELECT varbinds FROM alarm "
            "WHERE ne_id = ? AND class_id = ? AND instance = ? AND status = 'active'",
            (ne_id, class_id, instance),
        )
        row = await cur.fetchone()
        return None if row is None else list(json.loads(row[0]))

    async def active_named_ports(self, ne_id: int, class_id: int) -> dict[str, list[Any]]:
        """The element's active port alarms that a name tells, and what each carries."""
        cur = await self.conn.execute(
            "SELECT a.instance, a.varbinds FROM alarm a "  # nosec B608 - fixed text
            f"WHERE a.ne_id = ? AND a.class_id = ? AND a.status = 'active' AND NOT {_NUMBER}",
            (ne_id, class_id),
        )
        return {str(r[0]): list(json.loads(r[1])) for r in await cur.fetchall()}

    async def ports_of(self, elements: Collection[int]) -> list[dict[str, Any]]:
        """What is known of the ports that circuits pass on these elements: the ones that a broker
        reads for itself are not the NOC's."""
        cur = await self.conn.execute(
            "SELECT id, ne_id, port, if_index, name, alias, state, since, read_at, said, "
            "speed_bps, in_bps, out_bps, errors_s, rx_dbm, tx_dbm FROM watched_port "  # nosec B608
            f"WHERE ne_id = ANY(?) AND NOT starts_with(port, '{BY_INDEX}') ORDER BY id",
            (sorted(elements),),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def port_samples(self, port_id: int, since: float) -> list[tuple[Any, ...]]:
        """``(at, in, out, errors, rx, tx)`` of one port, oldest first."""
        cur = await self.conn.execute(
            f"SELECT at, {_SAMPLE} "  # nosec B608 - fixed text
            "FROM port_sample WHERE port_id = ? AND at >= ? ORDER BY at",
            (port_id, since),
        )
        return [tuple(r) for r in await cur.fetchall()]
