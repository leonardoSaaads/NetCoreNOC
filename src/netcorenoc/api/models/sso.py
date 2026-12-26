"""The request surface of single sign-on (ADRs #570-#574): beginning a sign-in, the provider's
configuration, and how an account signs in.

Every field is bounded here; what a value must *mean* — an https issuer, a group named once — is
`crosscutting/sso/config.py::problems`, the one list of those rules. SCIM's bodies are not
here: their shape is RFC 7643's and their refusals RFC 7644's (`crosscutting/sso/scim.py`).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from netcorenoc.api.models.noc import StepUpIn

__all__ = [
    "GroupRuleIn",
    "SignInWayIn",
    "SsoFlowIn",
    "SsoIn",
    "SsoSaveIn",
    "SsoStartIn",
]


class SsoStartIn(BaseModel):
    """``again``: ask for the credentials even if the provider remembers this browser — the first
    sign-in after signing out here."""

    model_config = ConfigDict(extra="forbid")

    again: bool = False


class SsoFlowIn(BaseModel):
    """The handle of a confirmation or a test this session began."""

    model_config = ConfigDict(extra="forbid")

    flow: str = Field(min_length=16, max_length=128)


class GroupRuleIn(BaseModel):
    """A group at the provider and what it gives; ``brokers``/``customers`` left out is all."""

    model_config = ConfigDict(extra="forbid")

    group: str = Field(min_length=1, max_length=256)
    role: Literal["viewer", "editor", "admin"]
    brokers: list[int] | None = Field(default=None, max_length=1000)
    customers: list[int] | None = Field(default=None, max_length=1000)


class SsoIn(BaseModel):
    """The provider's configuration. ``client_secret`` left out keeps the stored one — while the
    issuer is still the one it was given for."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    name: str = Field(max_length=40)
    issuer: str = Field(max_length=512)
    client_id: str = Field(max_length=256)
    client_secret: str | None = Field(default=None, max_length=1024)
    ca_pem: str = Field(default="", max_length=32_768)
    public_url: str = Field(max_length=512)
    scopes: str = Field(default="", max_length=256)
    username_claim: str = Field(default="preferred_username", max_length=128)
    groups_claim: str = Field(default="groups", max_length=128)
    second_factor: Literal["proved", "provider"] = "proved"
    acr: str = Field(default="", max_length=256)
    passwords: Literal["everyone", "emergency"] = "everyone"
    rules: list[GroupRuleIn] = Field(default_factory=list, max_length=100)


class SsoSaveIn(SsoIn):
    """The configuration to keep, with the test that proved it when the connection changed."""

    tested: str | None = Field(default=None, min_length=16, max_length=128)
    stepup: StepUpIn


class SignInWayIn(BaseModel):
    """How an account signs in from now on. ``username`` is its name at the provider, when it is
    not the one it has here."""

    model_config = ConfigDict(extra="forbid")

    through: Literal["provider", "password"]
    username: str | None = Field(default=None, min_length=1, max_length=120)
    stepup: StepUpIn
