"""A person's account and profile: the bounds a caller's name and Brief Summary are held to.

Split from `models.py` at the 400-line guard (ADR #533) and re-exported there **by identity**, as
the maintenance-window models are (ADR #374): `models.py` is still the one list of what a caller
may send, and there is still one definition of each bound.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from netcorenoc.crosscutting.identity import auth

__all__ = ["MAX_DISPLAY_NAME", "MAX_SUMMARY", "ProfileIn", "UserIn"]

#: v0.25.0 (ADR #401): a person's display name.
MAX_DISPLAY_NAME = 80


def _printable(value: str | None) -> str | None:
    """A display name without control characters — a name is one line of text, and a newline or
    a bidi override in it would rearrange every sentence it is shown in."""
    if value is None:
        return None
    return "".join(ch for ch in value if ch.isprintable()).strip() or None


class UserIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=auth.MAX_PASSWORD)
    role: Literal["viewer", "editor", "admin"]
    # v0.25.0 (ADR #401): what the console shows beside the photo; the username stays the login.
    display_name: str | None = Field(default=None, max_length=MAX_DISPLAY_NAME)
    # ADR #499: the customers this person serves, set in the same commit as the account.
    organizations: list[Annotated[int, Field(ge=1)]] | None = Field(default=None, max_length=200)
    # ADR #508: the brokers and the NOC customers this person reaches, set in the same commit.
    # Sent: None is every one, [] none. Not sent: no limit on that plane.
    brokers: list[Annotated[int, Field(ge=1)]] | None = Field(default=None, max_length=500)
    customers: list[Annotated[int, Field(ge=1)]] | None = Field(default=None, max_length=500)

    _clean = field_validator("display_name")(_printable)


def _summary_text(value: str | None) -> str | None:
    """A Brief Summary: lines of text — a tab reads as a space, no other control character, no bidi
    override — and at most one blank line in a row."""
    if value is None:
        return None
    text = value.replace("\r\n", "\n").replace("\t", " ")
    kept = "".join(ch for ch in text if ch == "\n" or ch.isprintable())
    return re.sub(r"\n{3,}", "\n\n", kept).strip() or None


#: What a person may say about themselves on their profile.
MAX_SUMMARY = 600


class ProfileIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=MAX_DISPLAY_NAME)
    #: A few lines about yourself, shown to colleagues on your profile; applied only when sent.
    summary: str | None = Field(default=None, max_length=MAX_SUMMARY)
    # v0.30.0 (ADR #445): where a reset link goes. Applied only when sent; "" or null clears it.
    email: str | None = Field(default=None, max_length=254)
    # ADR #453: changing your OWN address takes your password — whoever holds only your session
    # must not be able to send your next reset link to themselves.
    current_password: str | None = Field(default=None, max_length=auth.MAX_PASSWORD)

    _clean = field_validator("display_name")(_printable)
    _clean_summary = field_validator("summary")(_summary_text)
