"""Runtime configuration shared between the API, the receiver, and the maintenance loop.

Config precedence (DESIGN v0.2): environment variables are the defaults; an admin saving
a value from the UI writes a ``meta`` row that then takes precedence. This small holder is
the in-memory view both sides read, refreshed from ``meta`` at startup and on every audited
change so the running receiver (allowlist, SNMP policy) and maintenance loop (retention) pick
it up without a restart.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from netcorenoc.ingest.wire import snmpconf
from netcorenoc.ingest.wire.receiver import Network, parse_allowlist

if TYPE_CHECKING:
    from netcorenoc.ingest.wire.snmpconf import SnmpPolicy


def _ignore(_value: Any) -> None:
    """The default for a callback a test does not wire: nothing to push the value into."""


@dataclass
class RuntimeConfig:
    allowlist: str
    retention_days: float
    # Set by main to push a new allowlist into the live receiver; no-op in tests.
    on_allowlist_change: Callable[[list[Network] | None], None] = field(default=_ignore)
    # v0.30.0: the receiver's SNMP policy and the hook that swaps it in the live receiver. Since
    # ADR #525 it is the Default broker's; `broker_snmp` holds each broker's own, and the receiver
    # is given what any of them accepts (`accepted`) — the engine applies each broker's part.
    snmp: SnmpPolicy | None = None
    on_snmp_change: Callable[[SnmpPolicy], None] = field(default=_ignore)
    broker_snmp: dict[int, SnmpPolicy] = field(default_factory=dict)
    # v0.30.0: what the receiver refused, by reason, since the process started. Read-only here.
    refusals: Callable[[], dict[str, int]] = field(default=dict)

    def networks(self) -> list[Network] | None:
        return parse_allowlist(self.allowlist)

    def apply_allowlist(self, allowlist: str) -> None:
        self.allowlist = allowlist
        self.on_allowlist_change(self.networks())

    def apply_snmp(self, policy: SnmpPolicy) -> None:
        self.snmp = policy
        self.on_snmp_change(self.accepted())

    def apply_broker_snmp(self, broker_id: int, policy: SnmpPolicy | None) -> None:
        """A broker's own policy, or None when it follows the Default broker's again."""
        if policy is None:
            self.broker_snmp.pop(broker_id, None)
        else:
            self.broker_snmp[broker_id] = policy
        self.on_snmp_change(self.accepted())

    def accepted(self) -> SnmpPolicy:
        """What the decoder accepts: the Default broker's policy and every broker's own."""
        return snmpconf.union(self.snmp or snmpconf.DEFAULT_POLICY, self.broker_snmp.values())
