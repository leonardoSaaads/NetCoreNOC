"""Who is wired to whom (ADR #608): the cables, whoever said they are there.

**A cable never joins two customers.** An address, a name or a chassis may repeat between customers'
networks, and a cable drawn from one to the other would show each what the other has. So both ends
must be of one customer when it is written, and again whenever it is read: an element that moved to
another customer leaves its cables behind.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable
from typing import Any

from netcorenoc.ingest.vocabulary import cabling
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.whose import COVERS

__all__ = ["KEEP_S", "WiringMixin"]

#: A cable that is not said again is kept this long: LLDP forgets a neighbour two minutes after the
#: fibre is cut, which is when somebody asks what it carried.
KEEP_S = 7 * 86400.0
_OWNER = "COALESCE(n{0}.organization_id, b{0}.organization_id)"
_ENDS = (
    "JOIN ne na ON na.id = {0}.a_ne_id JOIN broker ba ON ba.id = na.broker_id "
    "JOIN ne nz ON nz.id = {0}.z_ne_id JOIN broker bz ON bz.id = nz.broker_id "
    f"AND {_OWNER.format('a')} = {_OWNER.format('z')} "
)
#: Whose words for a port are shown when a cable is told more than once.
_FIRST = {"lldp": 0, "hand": 1}
_READS = COVERS.format(ip="n.ip", name="host(n.ip)")
#: Every read's source: the cables whose ends are still one customer's, and whose.
_CABLES = (
    "(SELECT l.id, l.a_ne_id, l.a_port, l.a_index, "  # nosec B608 - fixed text
    "l.z_ne_id, l.z_port, l.z_index, l.source, "
    f"l.seen_at, {_OWNER.format('a')} AS organization_id "
    f"FROM element_link l {_ENDS.format('l')}) c "
)


class WiringMixin(StoreBase):
    async def link_pairs(self) -> list[tuple[int, int]]:
        """Every two elements with a cable between them, once."""
        cur = await self.conn.execute(
            f"SELECT DISTINCT c.a_ne_id, c.z_ne_id FROM {_CABLES}"  # nosec B608 - literals
            "ORDER BY c.a_ne_id, c.z_ne_id"
        )
        return [(int(r[0]), int(r[1])) for r in await cur.fetchall()]

    async def cables(self, organizations: Collection[int] | None) -> list[dict[str, Any]]:
        """These customers' cables (None: every customer's)."""
        ids = None if organizations is None else sorted(organizations)
        cur = await self.conn.execute(
            f"SELECT c.* FROM {_CABLES}"  # nosec B608 - literals
            "WHERE ?::integer[] IS NULL OR c.organization_id = ANY(?) ORDER BY c.id",
            (ids, ids),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def cables_of(self, ne_id: int) -> list[dict[str, Any]]:
        """One element's cables as it sees them: its port, who is there, and that one's port."""
        cur = await self.conn.execute(
            "SELECT c.*, f.id AS ne_id, f.ip, l.label "  # nosec B608 - fixed text
            f"FROM {_CABLES}JOIN ne f ON f.id = CASE WHEN c.a_ne_id = ? THEN c.z_ne_id "
            "ELSE c.a_ne_id END "
            + self._label_join("l", "ne", "f.id")
            + "WHERE ? IN (c.a_ne_id, c.z_ne_id) ORDER BY c.id",
            (ne_id, ne_id),
        )
        out = []
        for cable in cabling.one_each([dict(r) for r in await cur.fetchall()]):
            # The device's own words for its ports, else a person's, else an inventory's.
            told = sorted(cable, key=lambda c: (_FIRST.get(str(c["source"]), 9), c["id"]))
            near, far = ("a", "z") if told[0]["a_ne_id"] == ne_id else ("z", "a")
            out.append(
                {
                    **{key: told[0][key] for key in ("ne_id", "ip", "label")},
                    "port": next((c[f"{near}_port"] for c in told if c[f"{near}_port"]), ""),
                    "far_port": next((c[f"{far}_port"] for c in told if c[f"{far}_port"]), ""),
                    "said": [{key: c[key] for key in ("id", "source", "seen_at")} for c in told],
                }
            )
        return sorted(out, key=lambda c: (c["port"], c["said"][0]["id"]))

    async def graph_cables(self, broker_id: int | None = None) -> list[dict[str, Any]]:
        """The map's cables: how many join each two elements, within a broker when it is named."""
        cur = await self.conn.execute(
            f"SELECT c.* FROM {_CABLES}"  # nosec B608 - literals
            "JOIN ne a ON a.id = c.a_ne_id JOIN ne z ON z.id = c.z_ne_id "
            "WHERE (?::integer IS NULL OR (a.broker_id = ? AND z.broker_id = ?)) "
            "ORDER BY c.a_ne_id, c.z_ne_id, c.id",
            (broker_id, broker_id, broker_id),
        )
        joined = Counter(
            (int(cable[0]["a_ne_id"]), int(cable[0]["z_ne_id"]))
            for cable in cabling.one_each([dict(r) for r in await cur.fetchall()])
        )
        return [{"a_id": a, "b_id": z, "n": n} for (a, z), n in joined.items()]

    async def cables_said(self, source: str, rows: Iterable[tuple[Any, ...]], now: float) -> int:
        """Keep the cables a source says are there — ``(a, a_port, a_index, z, z_port, z_index)``,
        the lower element first — and drop what it said of the same port before."""
        columns = [list(column) for column in zip(*rows, strict=True)]
        if not columns:
            return 0
        said = (
            "unnest(?::integer[], ?::text[], ?::bigint[], ?::integer[], ?::text[], ?::bigint[]) "
            "AS w (a_ne_id, a_port, a_index, z_ne_id, z_port, z_index)"
        )
        cur = await self.conn.execute(
            "INSERT INTO element_link (a_ne_id, a_port, a_index, z_ne_id, z_port, z_index, "
            "source, seen_at) SELECT w.a_ne_id, w.a_port, w.a_index, w.z_ne_id, w.z_port, "
            f"w.z_index, ?, ? FROM {said} {_ENDS.format('w')}"  # nosec B608 - literals
            "ON CONFLICT (a_ne_id, a_port, z_ne_id, z_port, source) DO UPDATE SET "
            "seen_at = excluded.seen_at, "
            "a_index = COALESCE(excluded.a_index, element_link.a_index), "
            "z_index = COALESCE(excluded.z_index, element_link.z_index)",
            (source, now, *columns),
        )
        kept = int(cur.rowcount)
        # A port has one cable: one it said before, to somewhere else, was moved.
        await self.conn.execute(
            "DELETE FROM element_link o USING element_link n WHERE o.source = ? AND n.source = ? "
            "AND n.seen_at = ? AND o.seen_at < n.seen_at AND ("
            "(o.a_port <> '' AND ((o.a_ne_id = n.a_ne_id AND o.a_port = n.a_port) "
            "OR (o.a_ne_id = n.z_ne_id AND o.a_port = n.z_port))) OR "
            "(o.z_port <> '' AND ((o.z_ne_id = n.z_ne_id AND o.z_port = n.z_port) "
            "OR (o.z_ne_id = n.a_ne_id AND o.z_port = n.a_port))))",
            (source, source, now),
        )
        return kept

    async def cables_unsaid(self, source: str, before: float, of: Collection[int] = ()) -> int:
        """Drop what a source has not said since ``before`` — of the elements named, or of any."""
        cur = await self.conn.execute(
            "DELETE FROM element_link WHERE source = ? AND seen_at < ? "
            "AND (?::boolean OR a_ne_id = ANY(?) OR z_ne_id = ANY(?))",
            (source, before, not of, sorted(of), sorted(of)),
        )
        return int(cur.rowcount)

    async def cable_by_hand(
        self, ne_id: int, port: str, far_id: int, far_port: str, now: float
    ) -> int | None:
        """A cable a person says is there; ``None`` when the two are not one customer's."""
        ends = sorted([(ne_id, port), (far_id, far_port)])
        await self.cables_said("hand", [(*ends[0], None, *ends[1], None)], now)
        cur = await self.conn.execute(
            f"SELECT c.id FROM {_CABLES}WHERE c.source = 'hand' AND c.a_ne_id = ? "  # nosec B608
            "AND c.a_port = ? AND c.z_ne_id = ? AND c.z_port = ?",
            (*ends[0], *ends[1]),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else None

    async def cable_removed(self, link_id: int, ne_id: int) -> bool:
        """Take out a cable a person wrote; the ones that are read come back by themselves."""
        cur = await self.conn.execute(
            "DELETE FROM element_link WHERE id = ? AND source = 'hand' AND ? IN (a_ne_id, z_ne_id)",
            (link_id, ne_id),
        )
        return bool(cur.rowcount)

    # -- reading them ----------------------------------------------------------------------------

    async def wiring_elements(self, broker_id: int, kinds: Collection[str]) -> list[dict[str, Any]]:
        """A broker's elements, whose each is, and whether the vault has a credential to read it
        with (one of ``kinds``, its use by the appliance allowed, of the same customer)."""
        owner = _OWNER.format("")
        cur = await self.conn.execute(
            f"SELECT n.id, n.ip, l.label, {owner} AS organization_id, "  # nosec B608 - literals
            f"EXISTS (SELECT 1 FROM noc_secret s WHERE {_READS} AND s.agent_access "
            f"AND s.kind = ANY(?) AND (s.organization_id IS NULL OR s.organization_id = {owner})) "
            "AS readable FROM ne n JOIN broker b ON b.id = n.broker_id "
            + self._label_join("l", "ne", "n.id")
            + "WHERE n.broker_id = ? ORDER BY n.id",
            (sorted(kinds), broker_id),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def elements_owned(self, organizations: Collection[int] | None) -> list[dict[str, Any]]:
        """Every element of these customers (None: of all): its address, the names it goes by, its
        network."""
        ids = None if organizations is None else sorted(organizations)
        owner = _OWNER.format("")
        cur = await self.conn.execute(
            f"SELECT n.id, n.ip, n.broker_id, n.sys_name, l.label, {owner} "  # nosec B608
            "AS organization_id FROM ne n JOIN broker b ON b.id = n.broker_id "
            + self._label_join("l", "ne", "n.id")
            + f"WHERE ?::integer[] IS NULL OR {owner} = ANY(?) ORDER BY n.id",
            (ids, ids),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def names_said(self, names: Iterable[tuple[int, str]], now: float) -> None:
        """What devices call themselves (`sysName`). An element nobody named goes by it, and follows
        it when it changes; a name a person or an inventory gave stays."""
        columns = [list(column) for column in zip(*names, strict=True)]
        if columns:
            await self.conn.execute(
                "INSERT INTO label (kind, target_id, qualifier, label, updated_at) "
                "SELECT 'ne', n.id, '', left(w.name, 120), ? "
                "FROM unnest(?::integer[], ?::text[]) AS w (id, name) JOIN ne n ON n.id = w.id "
                "LEFT JOIN label l ON l.kind = 'ne' AND l.target_id = n.id AND l.qualifier = '' "
                "WHERE l.label IS NULL "
                "OR (l.label = left(n.sys_name, 120) AND n.sys_name <> w.name) "
                "ON CONFLICT (kind, target_id, qualifier) "
                "DO UPDATE SET label = excluded.label, updated_at = excluded.updated_at",
                (now, *columns),
            )
            await self.conn.execute(
                "UPDATE ne SET sys_name = w.name FROM unnest(?::integer[], ?::text[]) "
                "AS w (id, name) WHERE ne.id = w.id AND ne.sys_name <> w.name",
                tuple(columns),
            )

    async def cable_count(self, broker_id: int, source: str) -> int:
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM element_link l JOIN ne n ON n.id = l.a_ne_id "
            "WHERE n.broker_id = ? AND l.source = ?",
            (broker_id, source),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0
