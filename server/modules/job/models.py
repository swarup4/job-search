from datetime import UTC, datetime
from enum import StrEnum

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from modules.step import Step, as_reported


class JobSource(StrEnum):
    LINKEDIN = "linkedin"
    INDEED = "indeed"
    NAUKRI = "naukri"
    SERPAPI = "serpapi"
    CAREER_PAGE = "career_page"


class JobType(StrEnum):
    FULL_TIME = "full_time"
    CONTRACT = "contract"
    PART_TIME = "part_time"
    INTERNSHIP = "internship"


class WorkMode(StrEnum):
    ONSITE = "on_site"
    HYBRID = "hybrid"
    REMOTE = "remote"


# --- the posting -------------------------------------------------------------


class JobCreate(BaseModel):
    """What discovery posts. The prose goes to `job_descriptions`."""

    refId: str | None = None
    title: str
    company: str
    location: str
    # The board's own country field, when it has one; otherwise read from `location`.
    country: str | None = None
    jobType: JobType | None = None
    workMode: WorkMode | None = None
    experienceBand: str | None = None
    salaryText: str | None = None
    source: JobSource
    # Its company was not on the company list: open search found it.
    openSearch: bool = False
    listingUrl: HttpUrl | None = None
    postedAt: datetime | None = None
    deadlineAt: datetime | None = None
    dedupHash: str | None = None


class JobSteps(BaseModel):
    """Shared steps: one run serves every account."""

    # Tech stack and details come from one model call, so they are one step.
    process: Step = Field(default_factory=Step)


class Job(Document):
    # The board's own id for this posting, when it exposes one.
    refId: str | None = None
    title: str
    company: str
    location: str
    # Read from `location` on create (modules/job/location.py) — the board's own
    # country when it supplied one. Both empty when the text names neither.
    country: str | None = None
    cities: list[str] = Field(default_factory=list)
    # The technologies the posting names, each backed by a verbatim span of its text.
    # Null until analysis or the capture parser has read it; [] when it names none.
    techStack: list[str] | None = None
    # True once the posting has been read into its fields — set by the server when
    # `steps.process` finishes as done, never by a client. The Process run and the
    # Unprocessed page take only jobs where it is False (or missing).
    processed: bool = False
    steps: JobSteps = Field(default_factory=JobSteps)
    jobType: JobType | None = None
    workMode: WorkMode | None = None
    experienceBand: str | None = None
    # Parsed from `experienceBand` whenever it is written (modules/job/experience.py),
    # so a filter can compare years. Both null when the band states no figure.
    experienceMin: int | None = None
    experienceMax: int | None = None
    salaryText: str | None = None
    source: JobSource
    openSearch: bool = False
    listingUrl: HttpUrl | None = None
    postedAt: datetime | None = None
    deadlineAt: datetime | None = None
    # Set when the board stops listing the posting (an expiry sweep found it gone).
    # An expired job leaves the board and Search; an application keeps its row.
    expiredAt: datetime | None = None
    # When the expiry sweep last asked the board about it. Null before the first check.
    checkedAt: datetime | None = None
    # FR-1.4 — discovery hashes the normalized posting and refuses a repeat.
    dedupHash: str
    discoveredAt: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updatedAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "jobs"
        indexes = [
            pymongo.IndexModel([("dedupHash", pymongo.ASCENDING)], unique=True),
            # Every list is newest first.
            pymongo.IndexModel([("discoveredAt", pymongo.DESCENDING)]),
            # The sidebar's poll finds the Process steps you started.
            pymongo.IndexModel([("steps.process.startedBy", pymongo.ASCENDING)]),
        ]


class JobUpdate(BaseModel):
    """Every field optional: a PATCH sends only what changed. The detail fields are
    what analysis reads out of the description when the board did not supply them.
    Nothing per-user belongs here — a job is shared by every account."""

    jobType: JobType | None = None
    workMode: WorkMode | None = None
    experienceBand: str | None = Field(default=None, max_length=60)
    salaryText: str | None = Field(default=None, max_length=80)
    techStack: list[str] | None = Field(default=None, max_length=30)
    # Read from the posting's own words by the AI tier; a date only when unambiguous.
    deadlineAt: datetime | None = None
    # Written by the expiry sweep.
    expiredAt: datetime | None = None
    checkedAt: datetime | None = None


class JobRead(BaseModel):
    """`dedupHash` stays out — the dashboard never renders it."""

    # A response always carries every field, defaults included.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: PydanticObjectId
    refId: str | None = None
    title: str
    company: str
    location: str
    country: str | None = None
    cities: list[str] = Field(default_factory=list)
    techStack: list[str] | None = None
    processed: bool = False
    # The Process step, so Unprocessed shows a failure and its Retry after a reload.
    steps: JobSteps = Field(default_factory=JobSteps)
    jobType: JobType | None = None
    workMode: WorkMode | None = None
    experienceBand: str | None = None
    experienceMin: int | None = None
    experienceMax: int | None = None
    salaryText: str | None = None
    source: JobSource
    openSearch: bool = False
    listingUrl: HttpUrl | None = None
    postedAt: datetime | None = None
    deadlineAt: datetime | None = None
    expiredAt: datetime | None = None
    discoveredAt: datetime

    @field_validator("steps", mode="after")
    @classmethod
    def _stuck_reads_failed(cls, steps: JobSteps) -> JobSteps:
        return JobSteps(process=as_reported(steps.process, datetime.now(UTC)))


class JobDescriptionPart(BaseModel):
    """The job's description as the details page needs it — the text, not the vector."""

    id: PydanticObjectId
    url: str
    pageTitle: str = ""
    jdText: str
    links: list[str] = Field(default_factory=list)
    capturedAt: datetime
    # Lines of the posting that read as instructions to a model, from its brief.
    flagged: list[str] = Field(default_factory=list)


# The caller's match as the details page reads it. Spelled out here rather than
# imported: `match` already depends on this module, so importing back is a cycle.
class DetailPresent(BaseModel):
    label: str


class DetailMissing(BaseModel):
    key: str
    label: str
    mentions: int = 1
    evidence: str
    nearMiss: str | None = None


class DetailRisk(BaseModel):
    key: str
    title: str
    detail: str


class DetailReview(BaseModel):
    state: str
    selectedKeys: list[str] = Field(default_factory=list)
    reviewedAt: datetime | None = None


class DetailMatch(BaseModel):
    id: PydanticObjectId
    score: int
    present: list[DetailPresent] = Field(default_factory=list)
    missing: list[DetailMissing] = Field(default_factory=list)
    risks: list[DetailRisk] = Field(default_factory=list)
    review: DetailReview
    modelName: str | None = None
    scoredAt: datetime
    # Set when the job failed a gate and was never compared; the reason is its one risk.
    gate: str | None = None


class JobDetailRead(JobRead):
    """A job and its description in one read, for the Job Details page. `description`
    is null when the job has none stored."""

    description: JobDescriptionPart | None = None
    # The caller's own: null before they analyze it, false before they shortlist it.
    match: DetailMatch | None = None
    shortlisted: bool = False
    # Where your application stands; null without one, or once withdrawn.
    applicationStatus: str | None = None


class JobStepsRead(BaseModel):
    """The job's shared step and yours, together. A step with no row yet is waiting."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    process: Step = Field(default_factory=Step)
    match: Step = Field(default_factory=Step)
    tailor: Step = Field(default_factory=Step)
    interviewPrep: Step = Field(default_factory=Step)


class JobCreated(BaseModel):
    """`duplicate` is how discovery learns its dedup hash already existed."""

    id: PydanticObjectId
    duplicate: bool


class JobSearch(BaseModel):
    """The Search screen's fields. Text fields match case-insensitively anywhere in the
    value; every one of `keywords` must appear, as a whole word or its plural in "s", in
    the job description text or the job's `techStack`."""

    # A field of only spaces then arrives empty, and is skipped like one left blank.
    model_config = ConfigDict(str_strip_whitespace=True)

    keywords: list[str] = Field(default_factory=list, max_length=10)
    # Every one must be in the job's `techStack`, ignoring case. A job nobody has read
    # yet has no stack, so it never matches.
    techStack: list[str] = Field(default_factory=list, max_length=10)
    workMode: WorkMode | None = None
    company: str | None = None
    location: str | None = None
    title: str | None = None
    # Your years: the job asks for no more, and its range, if it has one, reaches them. A
    # job that states no figure never matches.
    experience: int | None = Field(default=None, ge=0, le=50)
    # Posted (or, when the board gave no date, found) within this many days.
    postedWithin: int | None = Field(default=None, ge=1, le=365)
    limit: int = Field(default=20, ge=1, le=100)
    skip: int = Field(default=0, ge=0)
    # Expired postings are left out unless asked for.
    includeExpired: bool = False
    # True: only jobs the model has read. False: only those it has not. None: both.
    processed: bool | None = None


class JobSearchHit(JobRead):
    """One search result: the shared job, plus what is the caller's own about it — their
    match, if they have one, and whether they shortlisted it."""

    # Null until the job is scored against the caller's resume.
    score: int | None = None
    riskCount: int = 0
    presentCount: int = 0
    missingCount: int = 0
    shortlisted: bool = False
    gate: str | None = None
    # The first risk's title, which for a gated job is why it was set aside.
    risk: str | None = None


class UnenrichedJobs(BaseModel):
    """Live jobs not processed yet (`processed` false), newest
    first. `total` counts all of them; `jobs` is the first `limit`."""

    total: int
    jobs: list[JobRead]


class ExpiryCandidate(BaseModel):
    """A stored job the expiry sweep should ask its board about."""

    id: PydanticObjectId
    listingUrl: HttpUrl


class JobSearchResult(BaseModel):
    """`indexed` is every job stored; `total` is how many pass the filters; `jobs` is
    one page of them, newest first."""

    indexed: int
    total: int
    jobs: list[JobSearchHit]


class CountryCities(BaseModel):
    """A country's cities for the Locations box; `code` is how a picked city is written,
    as "Bengaluru, IN"."""

    country: str
    code: str
    cities: list[str]
    # Live stored jobs in the country, and per city; a city with none is left out.
    jobCount: int = 0
    cityJobCounts: dict[str, int] = Field(default_factory=dict)
