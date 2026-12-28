"""Request bodies for a broker's own access, its share and its collector (ADRs #612, #613)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from netcorenoc.api.models.noc import StepUpIn

__all__ = ["AccessTestIn", "BrokerAccessIn", "SideIn"]


class BrokerAccessIn(BaseModel):
    """What a broker signs in to its devices with. ``fields`` is sealed and never given back; left
    out on a change it is kept, unless the address, the port or the kind is another one."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    kind: Literal["snmp_community", "snmp_v3", "gnmi"]
    host: str = Field(min_length=1, max_length=64)
    port: int | None = Field(default=None, ge=1, le=65535)
    version: str = Field(default="", max_length=32)
    enabled: bool = True
    fields: dict[str, str] | None = Field(default=None, max_length=8)
    stepup: StepUpIn | None = None


class AccessTestIn(BaseModel):
    """Read a device with it: one of the broker's, or an address of the network it is for."""

    model_config = ConfigDict(extra="forbid")

    ip: str | None = Field(default=None, max_length=64)


class SideIn(BaseModel):
    """One side's word on the NOC reading through a broker. Turning it on takes a step-up; off
    never does: either side ends it at once."""

    model_config = ConfigDict(extra="forbid")

    on: bool
    stepup: StepUpIn | None = None
