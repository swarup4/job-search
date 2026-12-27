from datetime import UTC, datetime
from enum import StrEnum

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field


class Platform(StrEnum):
    """Which adapter in `ai/sources/` reads this company. A value is added when its
    adapter lands, so nothing can be registered that no code can pull."""

    WORKDAY = "workday"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ORACLE = "oracle"


# Fewer unreadable postings than this say something about those postings, not the board.
UNREADABLE = 3


class RunResult(BaseModel):
    """What one scrape of one company did. `blocked` means robots.txt refused the
    host, which is a standing answer rather than a failure to retry."""

    fetched: int = 0
    matched: int = 0
    new: int = 0
    duplicate: int = 0
    failed: int = 0
    blocked: bool = False
    error: str | None = None

    @property
    def broken(self) -> bool:
        """The board gave nothing usable: it errored before any listing, or several
        postings failed and none could be read. A robots.txt refusal is an answer, not a fault."""
        if self.blocked:
            return False
        return bool(self.error and not self.fetched) or (self.failed >= UNREADABLE and not self.matched)


class CareerSourceCreate(BaseModel):
    name: str = Field(min_length=1)
    careersUrl: str | None = None
    platform: Platform
    # Whatever the adapter needs to address this company's board — for Workday,
    # `tenant`, `wd` and `site`; for Greenhouse and Lever, `board`;
    # for Oracle, `host` and `site`. Kept as strings so every platform fits one shape.
    config: dict[str, str]
    enabled: bool = True
    notes: str | None = None


class CareerSource(Document):
    # The company name written onto every job this source produces.
    name: str
    careersUrl: str | None = None
    platform: Platform
    config: dict[str, str]
    enabled: bool = True
    notes: str | None = None
    lastRunAt: datetime | None = None
    lastResult: RunResult | None = None
    # Broken runs in a row; a good one sets it back to 0.
    failedRuns: int = 0
    createdAt: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updatedAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "career_sources"
        indexes = [
            pymongo.IndexModel([("name", pymongo.ASCENDING)], unique=True),
            pymongo.IndexModel([("enabled", pymongo.ASCENDING), ("platform", pymongo.ASCENDING)]),
        ]


class DiscoverySummary(BaseModel):
    """The last discovery, from what each company stored when it was last scraped.
    Companies are shared, so this is the latest state of every source, not one run."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    lastRunAt: datetime | None = None
    # Companies with a stored result; of those, blocked by robots.txt or erroring.
    companies: int = 0
    ok: int = 0
    failed: int = 0
    blocked: int = 0
    newJobs: int = 0


class CareerSourceUpdate(BaseModel):
    """Every field optional: a PATCH sends only what changed."""

    careersUrl: str | None = None
    config: dict[str, str] | None = None
    enabled: bool | None = None
    notes: str | None = None


class CareerSourceRead(BaseModel):
    # A response always carries every field, defaults included.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    name: str
    careersUrl: str | None = None
    platform: Platform
    config: dict[str, str]
    enabled: bool
    notes: str | None = None
    lastRunAt: datetime | None = None
    lastResult: RunResult | None = None
    failedRuns: int


class CareerSourceCreated(BaseModel):
    id: PydanticObjectId
