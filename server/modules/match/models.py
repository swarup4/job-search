from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field, model_validator

from modules.job import JobRead
from modules.step import Step


class ReviewState(StrEnum):
    """FR-7.3 — the keyword gate. A match leaves PENDING only by user action."""

    PENDING = "pending"
    SELECTED = "selected"
    SKIPPED = "skipped"


class PresentKeyword(BaseModel):
    """Already in the resume. Read-only on the selection screen."""

    label: str
    chunkId: str | None = None


class MissingKeyword(BaseModel):
    key: str
    label: str
    mentions: int = 1
    evidence: str
    # A profile span the agent read as this requirement in other words. Advisory: the
    # keyword stays missing and stays selectable, so FR-2.5 is untouched.
    nearMiss: str | None = None


class RiskFlag(BaseModel):
    """FR-2.4 — surfaced, never selectable. Acting on one would be a misrepresentation."""

    key: str
    title: str
    detail: str


class KeywordReview(BaseModel):
    state: ReviewState = ReviewState.PENDING
    selectedKeys: list[str] = Field(default_factory=list)
    reviewedAt: datetime | None = None

    @model_validator(mode="after")
    def _selection_requires_review(self) -> KeywordReview:
        # FR-2.5 / NFR-8: a selection that nobody made is a fabrication.
        if self.selectedKeys and self.state is ReviewState.PENDING:
            raise ValueError("selectedKeys may only be set once a user has reviewed the match")
        return self


class MatchWrite(BaseModel):
    """What the matching agent posts."""

    jobId: PydanticObjectId
    score: int = Field(ge=0, le=100)
    present: list[PresentKeyword] = Field(default_factory=list)
    missing: list[MissingKeyword] = Field(default_factory=list)
    risks: list[RiskFlag] = Field(default_factory=list)
    # Which local model produced this, so a re-score is comparable.
    modelName: str | None = None
    # The comparison prompt's version in the AI tier, so a score traces to its prompt.
    promptVersion: int | None = Field(default=None, ge=1)
    # Set when the posting failed a pass/fail check against the user's search targets
    # and was never compared: "gate-location", "gate-eligibility", "gate-deal-breaker",
    # "gate-language", "gate-work-mode", "gate-experience".
    # The reason is the match's one risk. Null on a scored match.
    gate: str | None = Field(default=None, max_length=40)


class MatchSteps(BaseModel):
    match: Step = Field(default_factory=Step)


class Match(Document):
    userId: PydanticObjectId
    jobId: PydanticObjectId
    # Null while the Match step runs: the row is created when it starts. Every reader
    # treats a null score as not scored yet.
    score: int | None = Field(default=None, ge=0, le=100)
    present: list[PresentKeyword] = Field(default_factory=list)
    missing: list[MissingKeyword] = Field(default_factory=list)
    risks: list[RiskFlag] = Field(default_factory=list)
    modelName: str | None = None
    promptVersion: int | None = None
    gate: str | None = None
    review: KeywordReview = Field(default_factory=KeywordReview)
    steps: MatchSteps = Field(default_factory=MatchSteps)
    scoredAt: datetime | None = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "matches"
        indexes = [
            # One match per user per job. The job is shared by every account, so a
            # unique index on `jobId` alone let only the first user score a posting.
            # A database created before this needs `migrate_per_user_indexes.py`.
            pymongo.IndexModel(
                [("userId", pymongo.ASCENDING), ("jobId", pymongo.ASCENDING)], unique=True
            ),
            pymongo.IndexModel(
                [("userId", pymongo.ASCENDING), ("review.state", pymongo.ASCENDING)]
            ),
            pymongo.IndexModel([("userId", pymongo.ASCENDING), ("score", pymongo.DESCENDING)]),
        ]


class MatchRead(BaseModel):
    # A response always carries every field, defaults included.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    jobId: PydanticObjectId
    score: int = Field(ge=0, le=100)
    present: list[PresentKeyword] = Field(default_factory=list)
    missing: list[MissingKeyword] = Field(default_factory=list)
    risks: list[RiskFlag] = Field(default_factory=list)
    modelName: str | None = None
    promptVersion: int | None = None
    gate: str | None = None
    review: KeywordReview
    scoredAt: datetime


class KeywordSelection(BaseModel):
    """The user's answer at the interrupt. An empty list is a valid answer."""

    selectedKeys: list[str] = Field(default_factory=list)
    skip: bool = False


class PendingCounts(BaseModel):
    """Feeds the board's "⚠ Pending your review" banner."""

    keywordSelections: int
    # The longest-waiting job at the keyword gate, which "Select keywords" opens.
    nextJobId: PydanticObjectId | None = None


class SkillGap(BaseModel):
    key: str
    label: str
    # Scored jobs of yours that list it as missing.
    jobs: int
    # Of those, the ones you shortlisted or took further.
    shortlisted: int
    # How often a profile line read like it: a gap you may already cover in other words.
    nearMisses: int


class SkillGaps(BaseModel):
    """Your missing keywords across every job you scored, most asked-for first."""

    scoredJobs: int
    gaps: list[SkillGap]


class UnscoredJobs(BaseModel):
    """Jobs this user has no match for, newest first — what "Analyze new jobs" takes.
    `total` counts all of them; `jobs` is the first `limit`. With `relevant`, both are
    narrowed to the user's saved search targets."""

    total: int
    jobs: list[JobRead]
