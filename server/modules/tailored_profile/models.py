from datetime import UTC, datetime

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field

from modules.profile import ExperienceRead, SkillRead


class TailoredProfile(Document):
    """What one tailored resume says differently from the profile, as profile data.

    Insert only: one row per stored resume, never changed afterwards. The profile
    itself stays as the user wrote it."""

    userId: PydanticObjectId
    jobId: PydanticObjectId
    resumeId: PydanticObjectId
    # Whole entries as the resume shows them, each under its profile entry's own id. An
    # entry that reads the same as the profile is not here.
    work: list[ExperienceRead] = Field(default_factory=list)
    skill: list[SkillRead] = Field(default_factory=list)
    createdAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "tailored_profiles"
        indexes = [
            pymongo.IndexModel([("resumeId", pymongo.ASCENDING)], unique=True),
        ]


class TailoredProfileRead(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    jobId: PydanticObjectId
    resumeId: PydanticObjectId
    work: list[ExperienceRead]
    skill: list[SkillRead]
    createdAt: datetime
