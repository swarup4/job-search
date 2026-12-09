from datetime import UTC, datetime

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field


class LineChange(BaseModel):
    """One tailored line of the .tex, kept with what it replaced so the diff
    screen and the source screen can never disagree."""

    lineNo: int = Field(ge=1)
    text: str
    previous: str | None = None


class ResumeStore(BaseModel):
    """What the tailoring agent posts once it has written the file."""

    jobId: PydanticObjectId
    filePath: str
    tex: str = Field(min_length=1)
    incorporated: list[str] = Field(default_factory=list)
    declined: list[str] = Field(default_factory=list)
    changes: list[LineChange] = Field(default_factory=list)
    # The tailoring prompt's version in the AI tier.
    promptVersion: int | None = Field(default=None, ge=1)


class TailoredResume(Document):
    """FR-4.4 — the tailored .tex and the selection set that produced it."""

    userId: PydanticObjectId
    jobId: PydanticObjectId
    matchId: PydanticObjectId
    filePath: str
    # Stored verbatim, like BaseResume: `changes` are line numbers into this, and a
    # Regenerate of the base resume would otherwise move every line out from under them.
    tex: str
    incorporated: list[str] = Field(default_factory=list)
    declined: list[str] = Field(default_factory=list)
    changes: list[LineChange] = Field(default_factory=list)
    version: int = Field(default=1, ge=1)
    promptVersion: int | None = None

    # The audit trail NFR-8 requires: every changed line traces back to these.
    selectedKeys: list[str] = Field(default_factory=list)

    renderedAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "resumes"
        indexes = [
            # Versions count per user per job. Without `userId` two accounts tailoring
            # the same shared posting both tried to store version 1. A database created
            # before this needs `migrate_per_user_indexes.py`.
            pymongo.IndexModel(
                [
                    ("userId", pymongo.ASCENDING),
                    ("jobId", pymongo.ASCENDING),
                    ("version", pymongo.DESCENDING),
                ],
                unique=True,
            ),
        ]


class ResumeRead(BaseModel):
    # A response always carries every field, defaults included.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    jobId: PydanticObjectId
    matchId: PydanticObjectId
    filePath: str
    tex: str
    incorporated: list[str] = Field(default_factory=list)
    declined: list[str] = Field(default_factory=list)
    changes: list[LineChange] = Field(default_factory=list)
    version: int
    promptVersion: int | None = None
    selectedKeys: list[str]
    renderedAt: datetime


class BaseResumeStore(BaseModel):
    """What the Resume screen submits once the user accepts the render."""

    templateId: PydanticObjectId
    tex: str = Field(min_length=1)


class BaseResume(Document):
    """The user's default resume: the template they prefer, and the .tex it produced.

    The source is kept verbatim rather than re-rendered on read, so the document a
    tailoring run starts from is the one the user actually approved — later edits to
    the profile or the template cannot rewrite it behind their back.
    """

    userId: PydanticObjectId
    templateId: PydanticObjectId
    templateName: str
    tex: str
    createdAt: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updatedAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "base_resumes"
        indexes = [
            pymongo.IndexModel([("userId", pymongo.ASCENDING)], unique=True),
        ]


class BaseResumeRead(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    templateId: PydanticObjectId
    templateName: str
    tex: str
    createdAt: datetime
    updatedAt: datetime


class LayoutReport(BaseModel):
    """The compiled tailored resume against its base: page count, stranded headings, and
    whatever the PDF's text lost."""

    pages: int
    # The base resume's page count; null when there is no base resume to compare with.
    targetPages: int | None = None
    overTarget: bool = False
    # "Education (page 1)": a heading that is the last line of its page.
    strandedHeadings: list[str] = Field(default_factory=list)
    # Name, email, phone or a link, as the profile holds it, not found in the PDF's text.
    missingContacts: list[str] = Field(default_factory=list)
    # A keyword the user selected for this resume, by its label, not found in the text.
    missingKeywords: list[str] = Field(default_factory=list)
    ok: bool = True
