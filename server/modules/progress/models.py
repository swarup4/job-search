from datetime import datetime
from typing import Literal

from beanie import PydanticObjectId
from pydantic import BaseModel, ConfigDict

from modules.step import StepState


class ActiveStep(BaseModel):
    """One step for the sidebar: running now, or finished a moment ago so the page can
    show its tick or its error before it drops off."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    jobId: PydanticObjectId
    step: Literal["process", "match", "tailor", "interviewPrep"]
    title: str
    company: str
    state: StepState
    startedAt: datetime | None = None
    finishedAt: datetime | None = None
    error: str | None = None
    note: str | None = None
    attempts: int = 0
    runId: str | None = None
