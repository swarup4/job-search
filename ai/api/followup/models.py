from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from agents.followup import Outcome


class FollowUpRun(BaseModel):
    id: str
    status: Literal["running", "done", "failed"]
    # Applications this run looks at.
    total: int
    results: list[Outcome] = Field(default_factory=list)
    error: str | None = None
    startedAt: datetime
    finishedAt: datetime | None = None
