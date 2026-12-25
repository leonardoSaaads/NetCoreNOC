"""The v0.30.0 request surface: the SNMP receiver, outgoing email, and recovery by email; and
ADR #540's availability thresholds, backup records and a broker's silence alert; and ADR #542's
size for the appliance's pods.

Split out of `models.py` at the 400-line module guard, as `models_decider.py` was; `models.py`
re-exports every name here by identity, so what a caller can send is still one import list (ADR
#374). Every field is bounded. Protocol names are checked against `ingest/wire/snmpconf.py` and
#provider
names against `crosscutting/mailing/mail.py` by the routes, so those modules stay the one list of
each.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from netcorenoc.api.models.noc import StepUpIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.operate.pods import CPU_M, MEMORY_MIB
from netcorenoc.ingest.wire.snmpconf import MAX_PASSPHRASE, MIN_PASSPHRASE
from netcorenoc.store.upkeep.availability import BOUNDS

__all__ = [
    "AvailabilityActIn",
    "AvailabilityThresholdsIn",
    "BackupRecordIn",
    "BrokerAvailabilityIn",
    "CommunitiesIn",
    "EmailIn",
    "EmailTestIn",
    "PodSizeIn",
    "ResetConfirmIn",
    "ResetRequestIn",
    "SnmpIn",
    "SnmpUserIn",
]


class SnmpUserIn(BaseModel):
    """One SNMPv3 user. A passphrase left out keeps the stored key while the protocols stay."""

    name: str = Field(min_length=1, max_length=32)
    auth: str = Field(default="SHA", max_length=16)
    priv: str = Field(default="AES-128", max_length=16)
    auth_passphrase: str | None = Field(
        default=None, min_length=MIN_PASSPHRASE, max_length=MAX_PASSPHRASE
    )
    priv_passphrase: str | None = Field(
        default=None, min_length=MIN_PASSPHRASE, max_length=MAX_PASSPHRASE
    )
    engine_id: str | None = Field(default=None, max_length=80)


class CommunitiesIn(BaseModel):
    """`any` accepts every community. Otherwise the kept entries (by id) plus the ones added."""

    any: bool = True
    keep: list[str] = Field(default_factory=list, max_length=64)
    add: list[str] = Field(default_factory=list, max_length=64)


class SnmpIn(BaseModel):
    v1: bool = True
    v2c: bool = True
    v3: bool = True
    time_window: bool = True
    #: ADR #546: networks whose traps name the device they relay (snmpTrapAddress.0).
    forwarders: list[str] = Field(default_factory=list, max_length=64)
    communities: CommunitiesIn = Field(default_factory=CommunitiesIn)
    users: list[SnmpUserIn] = Field(default_factory=list, max_length=64)


class EmailIn(BaseModel):
    """The SMTP server. `password` left out keeps the stored one; an empty string clears it."""

    enabled: bool = True
    provider: str = Field(default="custom", max_length=32)
    host: str = Field(default="", max_length=253)
    port: int = Field(default=587, ge=1, le=65535)
    security: Literal["none", "starttls", "tls"] = "starttls"
    username: str = Field(default="", max_length=254)
    password: str | None = Field(default=None, max_length=512)
    sender: str = Field(default="", max_length=254)
    sender_name: str = Field(default="NetCoreNOC", max_length=80)
    verify_tls: bool = True
    timeout_s: float = Field(default=15.0, ge=3.0, le=60.0)
    public_url: str = Field(default="", max_length=300)
    recovery: bool = True
    # ADR #510: how it signs in — a password, or Microsoft's sign-in (Outlook.com, Microsoft 365).
    auth: Literal["password", "oauth"] = "password"
    oauth_client_id: str = Field(default="", max_length=36)
    oauth_tenant: str = Field(default="consumers", max_length=64)
    #: An approved sign-in (`POST /api/mail/oauth/poll`) whose tokens this save stores.
    flow: str | None = Field(default=None, max_length=64)
    #: ADR #549: the same account's IMAP server, where replies to the customer updates this
    #: server sends are read. Empty: replies are not read. Left out (None): kept as saved.
    imap_host: str | None = Field(default=None, max_length=253)
    imap_port: int = Field(default=993, ge=1, le=65535)
    imap_security: Literal["tls", "starttls"] = "tls"


class EmailTestIn(BaseModel):
    to: str = Field(min_length=3, max_length=254)
    #: ADR #510: the wizard tests what it is about to save — a draft that is not stored. Left out,
    #: the saved configuration is tested.
    draft: EmailIn | None = None


class ResetRequestIn(BaseModel):
    """A username or an address; the answer is the same whether or not it names an account."""

    login: str = Field(min_length=1, max_length=254)


class ResetConfirmIn(BaseModel):
    token: str = Field(min_length=20, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    new_password: str = Field(min_length=1, max_length=auth.MAX_PASSWORD)


class AvailabilityThresholdsIn(BaseModel):
    """ADR #540: the availability thresholds; a value left out keeps the stored one, ``0`` turns
    that check off, and every other value is bounded by `store/upkeep/availability.py`'s
    ``BOUNDS``."""

    model_config = ConfigDict(extra="forbid")

    disk_pct: float | None = Field(default=None, ge=0, le=99)
    spool_pct: float | None = Field(default=None, ge=0, le=99)
    backup_max_age_h: float | None = Field(default=None, ge=0, le=744)
    drill_max_age_d: float | None = Field(default=None, ge=0, le=366)
    probe_max_age_s: float | None = Field(default=None, ge=0, le=86_400)

    @model_validator(mode="after")
    def _bounded(self) -> AvailabilityThresholdsIn:
        for key, value in self.model_dump(exclude_none=True).items():
            low, high = BOUNDS[key]
            if value and not low <= value <= high:
                raise ValueError(f"{key} must be 0 (off) or between {low:g} and {high:g}")
        return self


class BackupRecordIn(BaseModel):
    """ADR #540: a backup, a restore drill or a key check run outside the appliance, recorded."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["backup", "base_backup", "restore_drill", "key_check"]
    tool: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9][a-z0-9_.+-]{0,39}$")
    started_at: float = Field(gt=0)
    finished_at: float = Field(gt=0)
    ok: bool
    bytes: int | None = Field(default=None, ge=0)
    detail: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _ordered(self) -> BackupRecordIn:
        if self.finished_at < self.started_at:
            raise ValueError("finished_at is before started_at")
        return self


class AvailabilityActIn(BaseModel):
    """ADR #556: what a check's button asks the appliance to do now — take a backup, or rehearse
    a restore (on Docker Compose, through the backup service)."""

    model_config = ConfigDict(extra="forbid")

    act: Literal["backup", "drill"]


class BrokerAvailabilityIn(BaseModel):
    """ADR #540: warn when a broker's network sends nothing for this long; ``None`` is no alert."""

    model_config = ConfigDict(extra="forbid")

    silence_alert_s: int | None = Field(default=None, ge=300, le=604_800)


class PodSizeIn(BaseModel):
    """ADR #542: the size the leader keeps every appliance pod at, after a step-up. Both values,
    or neither: neither clears the saved size and hands it back to the chart."""

    model_config = ConfigDict(extra="forbid")

    cpu_m: int | None = Field(default=None, ge=CPU_M[0], le=CPU_M[1])
    memory_mib: int | None = Field(default=None, ge=MEMORY_MIB[0], le=MEMORY_MIB[1])
    stepup: StepUpIn

    @model_validator(mode="after")
    def _both_or_neither(self) -> PodSizeIn:
        if (self.cpu_m is None) != (self.memory_mib is None):
            raise ValueError("give both cpu_m and memory_mib, or neither to clear the saved size")
        return self
