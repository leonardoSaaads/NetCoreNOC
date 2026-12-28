"""The request surface of how long a customer's closed cases are kept (ADR #611)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from netcorenoc.api.models.noc import StepUpIn

__all__ = ["LEAST", "MOST", "KeepingIn"]

#: The table's own bounds (0072): a month at least, so a slip can be seen before anything is gone.
LEAST, MOST = 30, 3650
Days = Annotated[int, Field(ge=LEAST, le=MOST)]


class KeepingIn(BaseModel):
    """Days after a case closes until its files go, and until all that was written in it does.
    Null: kept for good."""

    model_config = ConfigDict(extra="forbid")

    files_days: Days | None = None
    cases_days: Days | None = None
    stepup: StepUpIn | None = None
