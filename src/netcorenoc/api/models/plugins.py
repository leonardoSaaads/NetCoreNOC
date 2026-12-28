"""The request surface of a customer's plugins (ADRs #579, #581, #583, #584). Every field is bounded
here; what a document may say is `engine/plugins/manifest.py`'s, and what a setting may be
`engine/plugins/settings.py`'s, both asked by the routes."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

__all__ = [
    "PluginAgainIn",
    "PluginCheckIn",
    "PluginFindIn",
    "PluginIn",
    "PluginPatchIn",
    "PluginSwitchIn",
    "PluginTrustIn",
    "PluginUseIn",
    "TicketIn",
]

Document = Annotated[str, Field(min_length=1, max_length=65_536)]
#: A setting's value as the screen gives it; a picture is the longest there is.
Value = Annotated[str, Field(max_length=500_000)] | bool | int | float | list[str] | None
Settings = Annotated[dict[Annotated[str, Field(max_length=40)], Value], Field(max_length=60)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _named(name: str | None) -> str | None:
    if name is None:
        return None
    name = " ".join(name.split())
    if not name or not name.isprintable():
        raise ValueError("give it a name")
    return name


class PluginIn(_Strict):
    """A new plugin: ``shipped``, one of NetCoreNOC's by its id, or a ``document`` of one's own."""

    place: Literal["access", "communications", "routines"]
    shipped: str | None = Field(default=None, max_length=40)
    document: Document | None = None


class PluginCheckIn(_Strict):
    document: Document


class PluginPatchIn(_Strict):
    """What changes, against the ``version`` it was read at. ``settings`` holds the fields that
    change: null empties one, and a secret left out stays as it is. ``shipped`` puts the document
    NetCoreNOC ships under the same id in the place of this one."""

    version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    document: Document | None = None
    shipped: bool = False
    settings: Settings | None = None
    editors: bool | None = None
    inside: bool | None = None

    _name = field_validator("name")(_named)


class PluginFindIn(_Strict):
    field: str = Field(max_length=40)


class PluginTrustIn(_Strict):
    """A yes to exactly what was read: ``digest`` and ``tools`` are the ones `…/look` answered;
    ``released`` is what routines and agents may use."""

    digest: Digest
    tools: Digest
    released: list[Annotated[str, Field(max_length=128)]] = Field(max_length=200)


class PluginSwitchIn(_Strict):
    enabled: bool


class PluginAgainIn(_Strict):
    """What to do again: a delivery it gave up on, or, without one, the reading of its inventory."""

    delivery_id: int | None = Field(default=None, ge=1)


class TicketIn(_Strict):
    """A case's ticket in the desk ``use``: a new one, or ``ticket``, one there is, by its name or
    the address that opens it."""

    use: str = Field(max_length=40)
    ticket: Annotated[str, Field(min_length=1, max_length=300)] | None = None

    @field_validator("ticket")
    @classmethod
    def _typed(cls, ticket: str | None) -> str | None:
        if ticket is not None and not (ticket := ticket.strip()):
            raise ValueError("which ticket?")
        return ticket


class PluginUseIn(_Strict):
    """One use on a case: the plugin by the name it goes by, one of its actions, its inputs."""

    use: str = Field(max_length=40)
    action: str = Field(max_length=128)
    inputs: Annotated[dict[Annotated[str, Field(max_length=128)], Any], Field(max_length=30)] = (
        Field(default_factory=dict)
    )
