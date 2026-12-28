"""Minimal event model.

A trap is reduced to the only facts the learning needs: which device spoke (source IP),
which alarm class fired (trap OID as an opaque token), which instance it concerns, when,
and the raw varbinds for the operator's benefit.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

Fingerprint = tuple[str, str, str]
"""(device IP, trap OID, instance) — the deduplication identity of an alarm."""


class Varbind(BaseModel):
    """One decoded varbind, pretty-printed; kept verbatim for auditability."""

    oid: str
    kind: str
    value: str


class TrapEvent(BaseModel):
    """A successfully parsed SNMPv2c trap.

    ``community_tag`` is an HMAC of the SNMPv2c community string (F4): the raw community —
    functionally a password — is never carried, stored, or logged; only this opaque
    grouping tag survives parsing.
    """

    device: str
    trap_oid: str
    instance: str = ""
    ts: float
    varbinds: list[Varbind] = Field(default_factory=list)
    community_tag: str = ""
    #: ADR #494: the local UDP port it arrived on when that is a broker's own (0: the standard
    #: port), and the broker a remote proxy's token named (0: none). The engine resolves the
    #: broker from these and the source address (`engine/operate/routing.py`).
    port: int = 0
    broker: int = 0
    #: ADR #525: the SNMP version it arrived in (``v1``, ``v2c``, ``v3``), so its broker's own
    #: policy can be applied once its broker is known; empty for an event the decoder did not build.
    snmp: str = ""
    #: ADR #605: the appliance says it of an element it knows, so ``broker`` is that element's
    #: whatever its address or port would be given today. Nothing that is received sets it.
    own: bool = False

    @property
    def fingerprint(self) -> Fingerprint:
        return (self.device, self.trap_oid, self.instance)


class SyslogLine(BaseModel):
    """One syslog line a broker took in (ADR #606): an alarm where a rule reads one in it, else a
    line kept for a while beside the element that wrote it."""

    device: str
    ts: float
    severity: int = 5  #: RFC 5424: 0 emergency … 3 error, 4 warning, 5 notice … 7 debug
    facility: int = 1
    host: str = ""  #: the name the line gives itself, which only a trusted forwarder is believed on
    program: str = ""
    text: str = ""
    port: int = 0  #: as a trap's
    broker: int = 0
    keep: bool = True  #: False once its broker turned out not to take it


class QuarantinedPacket(BaseModel):
    """A packet that failed defensive parsing; stored for inspection, never fatal.

    F4: ``raw`` holds the packet with the community octets blanked (``sanitized=True``);
    if the community could not be located in a malformed packet, ``raw`` is empty and only
    the metadata (``sha256``, ``length``, ``first8``) is kept — never the raw payload.
    """

    source: str
    raw: bytes
    reason: str
    ts: float
    sha256: str = ""
    length: int = 0
    first8: str = ""
    sanitized: bool = False
