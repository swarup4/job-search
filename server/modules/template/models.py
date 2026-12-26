from datetime import UTC, datetime

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field


class Template(Document):
    name: str
    tex: str
    tokens: list[str] = Field(default_factory=list)
    # False archives it: kept for the resumes already built from it, hidden from the picker.
    status: bool = True
    createdAt: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updatedAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "templates"
        indexes = [
            pymongo.IndexModel([("name", pymongo.ASCENDING)], unique=True),
            pymongo.IndexModel([("status", pymongo.ASCENDING), ("name", pymongo.ASCENDING)]),
        ]


class TemplateRead(BaseModel):
    """The picker's row. `tex` is deliberately absent — a listing does not need it."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    name: str
    tokens: list[str]
    status: bool
    createdAt: datetime
    updatedAt: datetime


class RenderedResume(BaseModel):
    """A template with the profile's data substituted in. `.tex` only, no PDF (FR-4.4)."""

    id: PydanticObjectId
    name: str
    filename: str
    tex: str
