"""Each broker's SNMP acceptance, applied once a trap's broker is known (ADR #525).

The decoder runs before the broker is known — a broker of ranges is resolved from the source
address in the engine — so it accepts the **union** of every broker's policy
(`snmpconf.union`). This gate then applies the broker's own part: the version it arrived in,
its community (by the keyed tag the decoder already computed; the community itself is never
here) or its SNMPv3 user. A trap its broker does not accept becomes a quarantine entry with the
receiver's own reasons, exactly as a refusal at the decoder does.

A broker with no policy of its own follows the Default broker's (the appliance's,
`config.snmp`), so an install that narrowed SNMP before brokers had their own keeps every broker
as narrow as it was. The check is pure and in memory: two dictionary reads per trap, no I/O on
the batch path. The policies are read at the engine's reload point and whenever an admin saves.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from netcorenoc.ingest.wire import snmpconf
from netcorenoc.ingest.wire.events import QuarantinedPacket, TrapEvent
from netcorenoc.ingest.wire.receiver import COMMUNITY_TAG_HEX, community_tag

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.store import Store

__all__ = ["SnmpGate", "stored_broker_policies"]


@dataclass(frozen=True)
class _Accepts:
    versions: frozenset[str]
    communities: frozenset[str] | None  # tags; None accepts any community
    users: frozenset[str]  # tags of the SNMPv3 user names


def _accepts(policy: snmpconf.SnmpPolicy, key: bytes | None) -> _Accepts:
    versions = frozenset(v for v in ("v1", "v2c", "v3") if getattr(policy, v))
    tags = frozenset(c.digest[:COMMUNITY_TAG_HEX] for c in policy.communities)
    users = frozenset(
        community_tag(b"usm:" + u.name.encode("utf-8"), key) for u in policy.users.values()
    )
    return _Accepts(versions, tags or None, users)


async def stored_broker_policies(store: Store) -> dict[int, snmpconf.SnmpPolicy]:
    """Every broker's own policy, by broker id: the brokers with none stored are absent (they
    follow the Default broker's). A stored document with problems is skipped, so the broker
    follows the Default's — never wider than the appliance's own — and is reported by its page."""
    out: dict[int, snmpconf.SnmpPolicy] = {}
    for row in await store.brokers():
        if row["is_default"]:
            continue
        text = await store.get_meta(snmpconf.broker_meta_key(int(row["id"])))
        if not text:
            continue
        policy, problems = snmpconf.from_document(text)
        if not problems:
            out[int(row["id"])] = policy
    return out


class SnmpGate:
    """The brokers' own SNMP policies, as the engine applies them after resolving a trap."""

    def __init__(self) -> None:
        self._base: _Accepts | None = None
        self._own: dict[int, _Accepts] = {}
        #: What each broker refused, by reason, since the process started (its page shows it).
        self.refused: dict[int, dict[str, int]] = {}

    def set(
        self,
        base: snmpconf.SnmpPolicy,
        own: Mapping[int, snmpconf.SnmpPolicy],
        key: bytes | None,
    ) -> None:
        """Swap the policies in whole: the batch path reads them without a lock."""
        accepts = {broker_id: _accepts(p, key) for broker_id, p in own.items()}
        # With no broker of its own the decoder already applied the one policy there is.
        self._own, self._base = accepts, (_accepts(base, key) if accepts else None)

    async def load(self, store: Store) -> None:
        """Read the Default broker's policy and every broker's own. Called under the store lock."""
        base = await store.get_meta(snmpconf.META_KEY)
        policy = snmpconf.from_document(base)[0] if base else snmpconf.DEFAULT_POLICY
        self.set(policy, await stored_broker_policies(store), await store.community_hmac_key())

    def refusal(self, broker_id: int, event: TrapEvent) -> str | None:
        """Why ``broker_id`` does not accept ``event`` — a receiver reason — or None."""
        if self._base is None or not event.snmp:  # one policy, or an event no decoder built
            return None
        accepts = self._own.get(broker_id, self._base)
        if event.snmp not in accepts.versions:
            return f"snmp-{event.snmp}-not-accepted"
        if event.snmp == "v3":
            return None if event.community_tag in accepts.users else "v3-unknown-user"
        if accepts.communities is not None and event.community_tag not in accepts.communities:
            return "community-not-accepted"
        return None

    def admit(self, broker_id: int, event: TrapEvent) -> TrapEvent | QuarantinedPacket:
        """The event, or the quarantine entry it becomes when its broker refuses it. No payload is
        kept: the datagram stayed in the decoder, and the tag names no community."""
        reason = self.refusal(broker_id, event)
        if reason is None:
            return event
        counts = self.refused.setdefault(broker_id, {})
        counts[reason] = counts.get(reason, 0) + 1
        return QuarantinedPacket(source=event.device, raw=b"", reason=reason, ts=event.ts)
