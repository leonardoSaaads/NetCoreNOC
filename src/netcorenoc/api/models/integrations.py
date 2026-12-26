"""The request surface of the integrations (ADR #579). Every field is bounded here; what a kind's
settings must be is `engine/integrations/catalogue.py`, asked by the routes."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from netcorenoc.engine.integrations.model import EVENTS

__all__ = ["IntegrationFindIn", "IntegrationIn", "IntegrationPatchIn", "IntegrationSwitchIn"]

Settings = Annotated[
    dict[Annotated[str, Field(max_length=32)], Annotated[str, Field(max_length=1000)]],
    Field(max_length=16),
]


class _Heard(BaseModel):
    """What a destination hears, and how much of it leaves."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    config: Settings
    events: list[str] = Field(min_length=1, max_length=16)
    min_priority: Literal["critical", "major", "minor"]
    #: The customers it hears about; None for every one.
    customers: list[Annotated[int, Field(ge=1)]] | None = Field(
        default=None, min_length=1, max_length=500
    )
    #: Whether the case's title, customer and people leave with a notice.
    names: bool = True

    @field_validator("name")
    @classmethod
    def _named(cls, name: str) -> str:
        name = " ".join(name.split())
        if not name or not name.isprintable():
            raise ValueError("give it a name")
        return name

    @field_validator("events")
    @classmethod
    def _known(cls, events: list[str]) -> list[str]:
        if set(events) - set(EVENTS):
            raise ValueError("an event that does not exist")
        return [e for e in EVENTS if e in events]


class IntegrationIn(_Heard):
    kind: str = Field(max_length=32)
    secrets: Settings


class IntegrationPatchIn(_Heard):
    """The whole form again, against the ``version`` it was read at; a secret left out stays as it
    is."""

    version: int = Field(ge=1)
    secrets: Settings | None = None


class IntegrationSwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class IntegrationFindIn(BaseModel):
    """List where a destination could write: with a secret just typed, or the stored one of
    ``integration_id``."""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(max_length=32)
    secrets: Settings | None = None
    integration_id: int | None = Field(default=None, ge=1)
