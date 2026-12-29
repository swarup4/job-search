import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Self

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Platform(StrEnum):
    """Which adapter in `ai/sources/` reads this company. A value is added when its
    adapter lands, so nothing can be registered that no code can pull."""

    WORKDAY = "workday"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ORACLE = "oracle"
    # Any careers site that lists its jobs in a sitemap, whatever built it.
    SITEMAP = "sitemap"
    SUCCESSFACTORS = "successfactors"
    ZWAYAM = "zwayam"
    AVATURE = "avature"
    BEESITE = "beesite"
    # One company, on a site of its own.
    ATLASSIAN = "atlassian"


class Mode(StrEnum):
    """`capture_only` is a company whose site refuses crawlers: it is listed with its
    careers link, never scraped, and its jobs come in through the extension."""

    SCRAPE = "scrape"
    CAPTURE_ONLY = "capture_only"


# What each adapter needs to address a company's board.
CONFIG_KEYS: dict[Platform, set[str]] = {
    Platform.WORKDAY: {"tenant", "wd", "site"},
    Platform.GREENHOUSE: {"board"},
    Platform.LEVER: {"board"},
    Platform.ORACLE: {"host", "site"},
    Platform.SITEMAP: {"host"},
    Platform.SUCCESSFACTORS: {"host"},
    Platform.ZWAYAM: {"host", "company"},
    Platform.AVATURE: {"host", "site"},
    Platform.BEESITE: {"host"},
    Platform.ATLASSIAN: set(),
}
# These values are placed into the URLs the AI tier fetches.
_CONFIG_VALUE = re.compile(r"[\w.-]+")


def source_problem(
    mode: Mode, platform: Platform | None, config: dict[str, str], careers_url: str | None
) -> str | None:
    """Why this company could not be used as described, or None when it can."""
    if careers_url and not careers_url.startswith(("https://", "http://")):
        return "the careers address must start with https:// or http://"
    if mode is Mode.CAPTURE_ONLY:
        return None if careers_url else "a Capture-only company needs its careers address"
    if platform is None:
        return "a scraped company needs a platform"
    needed = CONFIG_KEYS[platform]
    if set(config) != needed:
        return f"{platform} needs exactly these settings: {', '.join(sorted(needed))}"
    wrong = sorted(key for key, value in config.items() if not _CONFIG_VALUE.fullmatch(value))
    if wrong:
        return f"only letters, digits, '.', '-' and '_' are allowed in: {', '.join(wrong)}"
    return None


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
        return bool(self.error and not self.fetched) or (
            self.failed >= UNREADABLE and not self.matched
        )


class CareerSourceCreate(BaseModel):
    name: str = Field(min_length=1)
    careersUrl: str | None = None
    mode: Mode = Mode.SCRAPE
    platform: Platform | None = None
    # See `CONFIG_KEYS`. Kept as strings so every platform fits one shape.
    config: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    notes: str | None = None

    @model_validator(mode="after")
    def usable(self) -> Self:
        problem = source_problem(self.mode, self.platform, self.config, self.careersUrl)
        if problem:
            raise ValueError(problem)
        # Discovery scrapes whatever is enabled, so a Capture-only company never is.
        if self.mode is Mode.CAPTURE_ONLY:
            self.enabled = False
        return self


class CareerSource(Document):
    # The company name written onto every job this source produces.
    name: str
    careersUrl: str | None = None
    mode: Mode = Mode.SCRAPE
    platform: Platform | None = None
    config: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    notes: str | None = None
    # Found by open search, not on the company list. Adding it to the list clears this;
    # `enabled` false on one of these is a company the user hid.
    directory: bool = False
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
            pymongo.IndexModel(
                [("directory", pymongo.ASCENDING), ("lastRunAt", pymongo.ASCENDING)]
            ),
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
    mode: Mode | None = None
    platform: Platform | None = None
    config: dict[str, str] | None = None
    enabled: bool | None = None
    notes: str | None = None
    # Only ever cleared: a listed company does not go back to the directory.
    directory: Literal[False] | None = None


class CareerSourceRead(BaseModel):
    # A response always carries every field, defaults included.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    name: str
    careersUrl: str | None = None
    mode: Mode
    platform: Platform | None = None
    config: dict[str, str]
    enabled: bool
    notes: str | None = None
    directory: bool
    lastRunAt: datetime | None = None
    lastResult: RunResult | None = None
    failedRuns: int


class CareerSourceCreated(BaseModel):
    id: PydanticObjectId


class DirectoryAdded(BaseModel):
    """`added` leaves out the companies already known, by their board or their name."""

    added: int
