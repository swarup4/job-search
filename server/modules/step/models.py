from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from beanie import PydanticObjectId
from pydantic import BaseModel, Field, field_validator, model_validator


class StepState(StrEnum):
    WAITING = "waiting"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


# --- the record --------------------------------------------------------------


class Step(BaseModel):
    """One AI step, embedded on the document that owns its output: `jobs` for the
    shared Process step, `matches` and `applications` for a user's own."""

    state: StepState = StepState.WAITING
    startedAt: datetime | None = None
    finishedAt: datetime | None = None
    # Why it failed, in words a page can show beside Retry.
    error: str | None = None
    # Why it was skipped, or anything else worth showing with a finished step.
    note: str | None = None
    # Each start counts one, so a retried step reads 2.
    attempts: int = 0
    # The AI tier's run that started it, so a batch page can tell its own steps apart.
    runId: str | None = None
    # Shared steps have no owner of their own; this lets the starter's sidebar show it.
    startedBy: PydanticObjectId | None = None

    @field_validator("startedAt", "finishedAt")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        # MongoDB hands datetimes back naive; they are UTC, and a page parsing one
        # without its zone would read it as local time.
        return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


# --- a change ----------------------------------------------------------------


class StepChange(BaseModel):
    """What the AI tier posts: `running` starts a step, any other state finishes it."""

    state: Literal["running", "done", "failed", "skipped"]
    runId: str | None = Field(default=None, max_length=100)
    error: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _failure_says_why(self) -> StepChange:
        # A failed step with no reason is the silent failure these records exist to end.
        if self.state == "failed" and not self.error:
            raise ValueError("a failed step needs its error")
        return self
