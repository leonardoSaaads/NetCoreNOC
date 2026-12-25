"""The NOC's customers: their instructions, their memory and their workbook (ADR #473).

Storage only; what may be written is `api/customers/customers.py`'s, what a circuit or a document is
`engine/noc/circuits.py` and `engine/noc/doctext.py`'s. A customer is an organization — the
default one too, the **Default** customer (ADR #507) — and **who may see it is decided by the
caller's scope**: the organizations it
names (`org:<id>`, ADR #499) and the owners of the elements it reaches (`Scope.orgs`). A customer
outside them is answered as if it did not exist. That narrows, and never widens.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from netcorenoc.store.core.base import StoreBase

#: Its open cases: one of its elements is a member of a case not yet resolved.
_OPEN_CASES = (
    "(SELECT COUNT(DISTINCT c.situation_id) FROM noc_case c "
    "JOIN situation_alarm sa ON sa.situation_id = c.situation_id "
    "JOIN alarm a ON a.id = sa.alarm_id JOIN ne n ON n.id = a.ne_id "
    "WHERE n.organization_id = o.id AND c.status NOT IN ('resolved', 'closed'))"
)
_CONTACT = (
    "id, organization_id, party, party_kind, escalation_level, name, role, email, phone, hours, "
    "notes, version, created_at, created_by, updated_at, updated_by, agent_visible"
)
#: ADR #515: what a person releases to agents one item at a time, and the table it lives in.
RELEASABLE = {"contact": "noc_contact", "doc": "noc_customer_doc", "circuit": "noc_circuit"}
CONTACT_FIELDS = ("party", "party_kind", "escalation_level", "name", "role", "email", "phone",
                  "hours", "notes")  # fmt: skip


class NocCustomerMixin(StoreBase):
    # -- customers -----------------------------------------------------------------------------

    async def noc_customers(self, org_ids: frozenset[int] | None = None) -> list[dict[str, Any]]:
        """Every customer the caller may see (``org_ids``: its scope's; None: every one), with
        what its book holds."""
        where, args = ("", ()) if org_ids is None else (" AND o.id = ANY(?)", (sorted(org_ids),))
        cur = await self.conn.execute(
            "SELECT o.id, o.name, o.slug, o.is_default, "  # nosec B608 - fixed fragments, bound
            "(SELECT COUNT(*) FROM ne WHERE ne.organization_id = o.id) AS elements, "
            "(SELECT COUNT(*) FROM noc_contact x WHERE x.organization_id = o.id) AS contacts, "
            "(SELECT COUNT(*) FROM noc_customer_doc d WHERE d.organization_id = o.id) AS docs, "
            "(SELECT COUNT(*) FROM noc_circuit k WHERE k.organization_id = o.id) AS circuits, "
            f"{_OPEN_CASES} AS open_cases, "
            "COALESCE(length(m.instructions), 0) AS instructions_chars, "
            "COALESCE(length(m.memory), 0) AS memory_chars, m.updated_at, m.memory_at "
            "FROM organization o LEFT JOIN noc_customer m ON m.organization_id = o.id "
            # ADR #507: the Default organization is the Default customer — first, as on the brokers.
            f"WHERE o.ended_at IS NULL{where} ORDER BY o.is_default DESC, o.name, o.id",
            args,
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_customer(self, organization_id: int) -> dict[str, Any] | None:
        """One customer and its book's own fields, or None when it is not a customer."""
        cur = await self.conn.execute(
            "SELECT o.id, o.name, o.slug, o.is_default, "  # nosec B608 - fixed fragments, bound
            "(SELECT COUNT(*) FROM ne WHERE ne.organization_id = o.id) AS elements, "
            "(SELECT COUNT(*) FROM noc_circuit k WHERE k.organization_id = o.id) AS circuits, "
            f"{_OPEN_CASES} AS open_cases, "
            "COALESCE(m.instructions, '') AS instructions, COALESCE(m.memory, '') AS memory, "
            "COALESCE(m.version, 0) AS version, COALESCE(m.memory_version, 0) AS memory_version, "
            "m.updated_at, m.updated_by, m.memory_at, "
            "m.memory_by FROM organization o "
            "LEFT JOIN noc_customer m ON m.organization_id = o.id "
            "WHERE o.id = ? AND o.ended_at IS NULL",
            (organization_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_customer_keys(self, organization_id: int) -> dict[str, Any]:
        """What the three operated parts hold (ADR #507): host credentials, routines, the mail."""
        cur = await self.conn.execute(
            "SELECT (SELECT COUNT(*) FROM noc_secret s WHERE s.organization_id = ? "
            "AND s.kind NOT IN ('smtp', 'imap')) AS access_count, "
            "(SELECT COUNT(*) FROM noc_playbook p WHERE p.organization_id = ? AND p.enabled) "
            "AS routine_count, m.sender AS mail_sender, (m.smtp_secret_id IS NOT NULL "
            "AND m.sender <> '') AS mail_ready FROM (SELECT 1) AS one "
            "LEFT JOIN noc_customer_mail m ON m.organization_id = ?",
            (organization_id, organization_id, organization_id),
        )
        row = await cur.fetchone()
        assert row is not None
        return dict(row)

    async def noc_customer_elements(
        self, organization_id: int, limit: int = 200
    ) -> list[dict[str, Any]]:
        """The customer's elements, by address: what its circuits and cases run over."""
        cur = await self.conn.execute(
            "SELECT n.id, host(n.ip) AS ip, n.vendor, n.last_seen, l.label FROM ne n "
            "LEFT JOIN label l ON l.kind = 'ne' AND l.target_id = n.id AND l.qualifier = '' "
            "WHERE n.organization_id = ? ORDER BY n.ip LIMIT ?",
            (organization_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_set_instructions(
        self, organization_id: int, instructions: str, now: float, actor: str
    ) -> None:
        await self.conn.execute(
            "INSERT INTO noc_customer (organization_id, instructions, updated_at, updated_by) "
            "VALUES (?, ?, ?, ?) ON CONFLICT (organization_id) DO UPDATE SET "
            "instructions = EXCLUDED.instructions, version = noc_customer.version + 1, "
            "updated_at = EXCLUDED.updated_at, updated_by = EXCLUDED.updated_by",
            (organization_id, instructions, now, actor),
        )

    async def noc_set_memory(
        self, organization_id: int, memory: str, now: float, actor: str
    ) -> None:
        await self.conn.execute(
            "INSERT INTO noc_customer (organization_id, memory, updated_at, updated_by, memory_at, "
            "memory_by, memory_version) VALUES (?, ?, ?, ?, ?, ?, 1) "
            "ON CONFLICT (organization_id) DO UPDATE SET "
            "memory = EXCLUDED.memory, memory_version = noc_customer.memory_version + 1, "
            "memory_at = EXCLUDED.memory_at, memory_by = EXCLUDED.memory_by",
            (organization_id, memory, now, actor, now, actor),
        )

    # -- the workbook --------------------------------------------------------------------------

    async def noc_contacts(self, organization_id: int) -> list[dict[str, Any]]:
        """Its contacts, company by company, each company's in the order they are called."""
        cur = await self.conn.execute(
            f"SELECT {_CONTACT} FROM noc_contact WHERE organization_id = ? "  # nosec B608
            "ORDER BY CASE party_kind WHEN 'customer' THEN 0 WHEN 'provider' THEN 1 "
            "WHEN 'vendor' THEN 2 ELSE 3 END, party, escalation_level, name, id",
            (organization_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_contact(self, contact_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            f"SELECT {_CONTACT} FROM noc_contact WHERE id = ?",  # nosec B608 - a literal
            (contact_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_create_contact(
        self, organization_id: int, fields: Mapping[str, Any], now: float, actor: str
    ) -> int:
        values = tuple(fields[name] for name in CONTACT_FIELDS)
        cur = await self.conn.execute(
            f"INSERT INTO noc_contact (organization_id, {', '.join(CONTACT_FIELDS)}, "  # nosec B608
            "created_at, created_by, updated_at, updated_by) "
            f"VALUES (?, {', '.join('?' * len(CONTACT_FIELDS))}, ?, ?, ?, ?) RETURNING id",
            (organization_id, *values, now, actor, now, actor),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def noc_update_contact(
        self, contact_id: int, fields: Mapping[str, Any], now: float, actor: str
    ) -> None:
        sets = ", ".join(f"{name} = ?" for name in CONTACT_FIELDS)
        await self.conn.execute(
            f"UPDATE noc_contact SET {sets}, version = version + 1, "  # nosec B608 - names fixed
            "updated_at = ?, updated_by = ? WHERE id = ?",
            (*(fields[name] for name in CONTACT_FIELDS), now, actor, contact_id),
        )

    async def noc_delete_contact(self, contact_id: int) -> None:
        await self.conn.execute("DELETE FROM noc_contact WHERE id = ?", (contact_id,))

    async def noc_count_contacts(self, organization_id: int) -> int:
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM noc_contact WHERE organization_id = ?", (organization_id,)
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def noc_release_to_agents(
        self, kind: str, item_id: int, customer_id: int, visible: bool
    ) -> bool:
        """ADR #515: one contact, document or circuit of a customer, on or off for its agents;
        False when the customer has no such item."""
        table = RELEASABLE[kind]
        cur = await self.conn.execute(
            f"UPDATE {table} SET agent_visible = ? "  # nosec B608 - a table from RELEASABLE
            "WHERE id = ? AND organization_id = ? RETURNING id",
            (visible, item_id, customer_id),
        )
        return await cur.fetchone() is not None
