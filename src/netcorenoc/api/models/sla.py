"""The request surface of a customer's service level and its circuits' outages (ADR #587).

Bounded here, at the edge; what a goal or a time may be is `engine/noc/sla.py`'s and
`engine/noc/outage.py`'s. ``version``, when sent, must be the current one.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["OutageChangeIn", "OutageIn", "SlaGoalIn", "SlaIn"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SlaGoalIn(_Strict):
    """One thing the contract asks: ``measure`` against ``limit``, over the last ``months``, of
    the circuits ``circuits`` finds (as the search of the circuit list; empty is all of them)."""

    measure: Literal["availability", "down", "mean", "p95", "longest", "outages"]
    limit: float = Field(ge=0, le=10_000, allow_inf_nan=False)
    months: Literal[1, 3, 6, 12] = 1
    circuits: str = Field(default="", max_length=120)


class SlaIn(_Strict):
    """A customer's service level, whole."""

    enabled: bool
    goals: list[SlaGoalIn] = Field(default_factory=list, max_length=10)
    zone: str = Field(default="UTC", min_length=1, max_length=64, description="An IANA time zone")
    begins: Literal["alarm", "case"] = "alarm"
    version: int | None = Field(default=None, ge=0)


class OutageChangeIn(_Strict):
    """One outage, whole. A time without an offset is in the customer's zone. On a case, a time
    left out is the case's: its first alarm, its restoration."""

    began: str | None = Field(default=None, max_length=40)
    ended: str | None = Field(default=None, max_length=40)
    counts: bool = True
    less_minutes: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    reason: Literal["", "maintenance", "customer", "force_majeure", "other"] = ""
    note: str = Field(default="", max_length=500)
    version: int | None = Field(default=None, ge=0)


class OutageIn(OutageChangeIn):
    circuit_id: int = Field(ge=1)
    situation_id: int | None = Field(default=None, ge=1, description="The case it was on")
