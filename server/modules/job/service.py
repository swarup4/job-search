import asyncio
import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from beanie import PydanticObjectId

from config.errors import NotFound
from modules.job.experience import parse_experience
from modules.job.location import (
    ALPHA_2,
    CITIES,
    COUNTRY_NAMES,
    canonical_country,
    location_targets,
    parse_location,
)
from modules.job.models import (
    CountryCities,
    Job,
    JobCreate,
    JobCreated,
    JobDetailRead,
    JobRead,
    JobSearch,
    JobSearchHit,
    JobSearchResult,
    JobStepsRead,
    JobUpdate,
    UnenrichedJobs,
)
from modules.step import Step, StepChange, as_reported, change_step


class JobNotFound(NotFound):
    def __init__(self, job_id: PydanticObjectId) -> None:
        super().__init__(f"job {job_id} not found")


def compute_dedup_hash(payload: JobCreate) -> str:
    """FR-1.4 — the same posting from two boards must collapse to one row.

    A board's own id is the strongest signal, so it wins when there is one. The JD
    prose used to be part of this seed and no longer can be — it lives in
    `job_descriptions`, which is written after the job exists."""
    if payload.refId:
        seed = f"{payload.source}|{payload.refId}".lower()
    else:
        seed = "|".join(
            part.strip().lower() for part in (payload.title, payload.company, payload.location)
        )
    return hashlib.sha256(seed.encode()).hexdigest()


async def create_job(payload: JobCreate) -> JobCreated:
    dedupHash = payload.dedupHash or compute_dedup_hash(payload)

    existing = await Job.find_one(Job.dedupHash == dedupHash)
    if existing is not None:
        return JobCreated(id=existing.id, duplicate=True)

    parsed_country, cities = parse_location(payload.location)
    experience_min, experience_max = parse_experience(payload.experienceBand)
    job = Job(
        **payload.model_dump(exclude={"dedupHash", "country"}),
        country=canonical_country(payload.country) or parsed_country,
        cities=cities,
        experienceMin=experience_min,
        experienceMax=experience_max,
        dedupHash=dedupHash,
    )
    await job.insert()
    return JobCreated(id=job.id, duplicate=False)


async def get_job(job_id: PydanticObjectId) -> Job:
    job = await Job.find_one(Job.id == job_id)
    if job is None:
        raise JobNotFound(job_id)
    return job


@dataclass(frozen=True)
class SearchTargets:
    """One user's saved search targets, as a filter over the shared catalogue."""

    roles: list[str]
    skills: list[str]
    locations: list[str]


def _whole_words(terms: list[str]) -> dict[str, str] | None:
    """A case-insensitive match for any of `terms` standing alone. Bounded on letters
    and digits rather than a word boundary, so "C++", ".NET" and "Node.js" match the
    way discovery matches them."""
    cleaned = [re.escape(term.strip()) for term in terms if term.strip()]
    if not cleaned:
        return None
    return {"$regex": f"(?<![A-Za-z0-9])(?:{'|'.join(cleaned)})(?![A-Za-z0-9])", "$options": "i"}


def _targets_query(targets: SearchTargets) -> list[dict[str, object]]:
    """The rule discovery keeps a posting by: its title has a role or it names a skill,
    and it is in one of the locations. The skill is read from `techStack`, so a posting
    nobody has read yet matches on its title only. A posting whose country could not be
    read is kept: silence is not a mismatch."""
    clauses: list[dict[str, object]] = []
    wanted: list[dict[str, object]] = []
    roles, skills = _whole_words(targets.roles), _whole_words(targets.skills)
    if roles:
        wanted.append({"title": roles})
    if skills:
        wanted.append({"techStack": skills})
    if wanted:
        clauses.append({"$or": wanted})
    places = _whole_words(location_targets(targets.locations)[1])
    if places:
        clauses.append(
            {
                "$or": [
                    {"location": places},
                    {"country": places},
                    {"cities": places},
                    {"country": None},
                ]
            }
        )
    return clauses


def _query(
    company: str | None,
    exclude: list[PydanticObjectId] | None,
    targets: SearchTargets | None = None,
) -> dict[str, object]:
    # Missing matches null too, so a job stored before the field existed counts as live.
    query: dict[str, object] = {"expiredAt": None}
    if company:
        query["company"] = company
    if exclude:
        query["_id"] = {"$nin": exclude}
    if targets is not None:
        clauses = _targets_query(targets)
        if clauses:
            query["$and"] = clauses
    return query


async def list_jobs(
    company: str | None = None,
    limit: int = 50,
    skip: int = 0,
    exclude: list[PydanticObjectId] | None = None,
    targets: SearchTargets | None = None,
) -> list[Job]:
    """Newest first. `exclude` is how another module asks for the jobs a user has not
    touched — the ones they applied to, or the ones already scored. `targets` keeps
    only the jobs inside one user's search targets."""
    return (
        await Job.find(_query(company, exclude, targets))
        .sort(-Job.discoveredAt)
        .skip(skip)
        .limit(limit)
        .to_list()
    )


async def count_jobs(
    exclude: list[PydanticObjectId] | None = None, targets: SearchTargets | None = None
) -> int:
    return await Job.find(_query(None, exclude, targets)).count()


async def count_processed() -> tuple[int, int]:
    """Live jobs the model has not read, and those it has: the Unprocessed and Process jobs
    totals. `$ne: True` so a job stored before the field existed counts as not read."""
    return await asyncio.gather(
        Job.find({"processed": {"$ne": True}, "expiredAt": None}).count(),
        Job.find({"processed": True, "expiredAt": None}).count(),
    )


async def get_job_detail(job_id: PydanticObjectId, user_id: PydanticObjectId) -> JobDetailRead:
    """The job, its description, and the caller's own match and shortlist, in one query.

    One of three places the job module reads other modules' collections (search and
    `job_steps` are the others), so the details page costs one round trip instead of three. The match and
    the application are filtered on the caller: the posting is shared, those are not.
    A job with no description still comes back, with `description`
    null — "no description" is not "no job"."""
    rows = await Job.aggregate(
        [
            {"$match": {"_id": job_id}},
            {
                "$lookup": {
                    "from": "job_descriptions",
                    "localField": "_id",
                    "foreignField": "jobId",
                    "as": "description",
                    "pipeline": [
                        {
                            "$project": {
                                "_id": 0,
                                "id": "$_id",
                                "url": 1,
                                "pageTitle": 1,
                                "jdText": 1,
                                "links": 1,
                                "capturedAt": 1,
                                "flagged": {"$ifNull": ["$brief.flagged", []]},
                            }
                        }
                    ],
                }
            },
            {"$unwind": {"path": "$description", "preserveNullAndEmptyArrays": True}},
            {
                "$lookup": {
                    "from": "matches",
                    "localField": "_id",
                    "foreignField": "jobId",
                    "as": "match",
                    "pipeline": [
                        {"$match": {"userId": user_id, "score": {"$ne": None}}},
                        {"$addFields": {"id": "$_id"}},
                        {"$project": {"_id": 0, "userId": 0, "jobId": 0}},
                    ],
                }
            },
            {"$unwind": {"path": "$match", "preserveNullAndEmptyArrays": True}},
            {
                "$lookup": {
                    "from": "applications",
                    "localField": "_id",
                    "foreignField": "jobId",
                    "as": "application",
                    # Shortlisted means a row of yours that you have not withdrawn.
                    "pipeline": [
                        {"$match": {"userId": user_id, "status": {"$ne": "withdrawn"}}},
                        {"$project": {"_id": 1, "status": 1}},
                    ],
                }
            },
            {
                "$addFields": {
                    "shortlisted": {"$gt": [{"$size": "$application"}, 0]},
                    "applicationStatus": {"$arrayElemAt": ["$application.status", 0]},
                }
            },
            {"$project": {"dedupHash": 0, "application": 0}},
        ]
    ).to_list()
    if not rows:
        raise JobNotFound(job_id)
    row = rows[0]
    row["id"] = row.pop("_id")
    return JobDetailRead(**row)


async def update_job(job_id: PydanticObjectId, payload: JobUpdate) -> Job:
    job = await get_job(job_id)
    changes = payload.model_dump(exclude_none=True)
    if not changes:
        return job

    for field, value in changes.items():
        setattr(job, field, value)
    if "experienceBand" in changes:
        # The numbers follow the text they were read from, never the other way round.
        job.experienceMin, job.experienceMax = parse_experience(job.experienceBand)
    job.updatedAt = datetime.now(UTC)
    await job.save()
    return job


async def search_jobs(user_id: PydanticObjectId, filters: JobSearch) -> JobSearchResult:
    """Each filled field adds one Mongo condition. The description text lives in
    `job_descriptions`, so each keyword first asks it which job ids mention the word.

    Each job on the page then joins the caller's own match and application, so the
    screen gets the score and the shortlist in the same answer."""
    db = Job.get_pymongo_collection().database
    conditions: list[dict[str, object]] = []

    # One condition per keyword: "Python" may be in the description and "MongoDB" in the stack.
    for word in (word for word in filters.keywords if word):
        described = await db.job_descriptions.distinct("jobId", {"jdText": whole_word(word)})
        conditions.append({"$or": [{"_id": {"$in": described}}, {"techStack": whole_word(word)}]})
    for tech in (tech for tech in filters.techStack if tech):
        conditions.append({"techStack": {"$regex": f"^{re.escape(tech)}$", "$options": "i"}})
    if filters.workMode:
        conditions.append({"workMode": filters.workMode})
    if filters.company:
        conditions.append({"company": like(filters.company)})
    if filters.location:
        place = like(filters.location)
        # The text may name only a city, or spell the country another way ("USA").
        conditions.append({"$or": [{"location": place}, {"country": place}]})
    if filters.title:
        conditions.append({"title": like(filters.title)})
    if filters.experience is not None:
        conditions.append({"experienceMin": {"$lte": filters.experience}})
        conditions.append(
            {"$or": [{"experienceMax": None}, {"experienceMax": {"$gte": filters.experience}}]}
        )
    if not filters.includeExpired:
        conditions.append({"expiredAt": None})
    if filters.processed is not None:
        # `$ne: True`, as on Unprocessed, so a job stored before the field existed counts as not processed.
        conditions.append({"processed": True if filters.processed else {"$ne": True}})
    if filters.postedWithin:
        since = datetime.now(UTC) - timedelta(days=filters.postedWithin)
        # A board that gave no posting date is judged by when discovery found the job.
        conditions.append(
            {
                "$or": [
                    {"postedAt": {"$gte": since}},
                    {"postedAt": None, "discoveredAt": {"$gte": since}},
                ]
            }
        )

    query = {"$and": conditions} if conditions else {}
    # Paged before the joins, so they run for this page's jobs only.
    rows = await Job.aggregate(
        [
            {"$match": query},
            {"$sort": {"discoveredAt": -1}},
            {"$skip": filters.skip},
            {"$limit": filters.limit},
            {
                "$lookup": {
                    "from": "matches",
                    "localField": "_id",
                    "foreignField": "jobId",
                    "pipeline": [{"$match": {"userId": user_id, "score": {"$ne": None}}}],
                    "as": "match",
                }
            },
            {
                "$lookup": {
                    "from": "applications",
                    "localField": "_id",
                    "foreignField": "jobId",
                    "pipeline": [{"$match": {"userId": user_id}}],
                    "as": "application",
                }
            },
        ]
    ).to_list()
    return JobSearchResult(
        indexed=await Job.find().count(),
        total=await Job.find(query).count(),
        jobs=[_hit(row) for row in rows],
    )


def _hit(row: dict[str, Any]) -> JobSearchHit:
    match = row["match"][0] if row["match"] else None
    application = row["application"][0] if row["application"] else None
    return JobSearchHit(
        **{key: value for key, value in row.items() if key in JobSearchHit.model_fields},
        id=row["_id"],
        score=match["score"] if match else None,
        riskCount=len(match["risks"]) if match else 0,
        presentCount=len(match["present"]) if match else 0,
        missingCount=len(match["missing"]) if match else 0,
        shortlisted=application is not None and application["status"] != "withdrawn",
        gate=match.get("gate") if match else None,
        risk=match["risks"][0]["title"] if match and match["risks"] else None,
    )


async def unenriched_jobs(limit: int, skip: int = 0) -> UnenrichedJobs:
    """What an enrichment run reads next. Shared, like the jobs: a posting read once is
    read for every account."""
    # `$ne: True` so a job stored before the field existed counts as not processed.
    query = {"processed": {"$ne": True}, "expiredAt": None}
    jobs = (
        await Job.find(query).sort(-Job.discoveredAt).skip(skip).limit(limit).to_list()
        if limit
        else []
    )
    return UnenrichedJobs(
        total=await Job.find(query).count(),
        jobs=[JobRead.model_validate(job.model_dump()) for job in jobs],
    )


async def technologies() -> list[str]:
    """Suggestions for the Tech stack box: every technology in a live job's stack, most
    common first. Spellings that differ only in case count as one."""
    rows = await Job.aggregate(
        [
            {"$match": {"expiredAt": None}},
            {"$unwind": "$techStack"},
            {
                "$group": {
                    "_id": {"$toLower": "$techStack"},
                    "name": {"$first": "$techStack"},
                    "jobs": {"$sum": 1},
                }
            },
            {"$sort": {"jobs": -1, "_id": 1}},
            {"$limit": 500},
        ]
    ).to_list()
    return [row["name"] for row in rows]


async def expiry_candidates(limit: int, stale_days: int) -> list[Job]:
    """Live Workday jobs not asked about for `stale_days`, never-checked first. Workday
    only: it is the one board whose detail URL answers 404 once a posting is taken down."""
    cutoff = datetime.now(UTC) - timedelta(days=stale_days)
    return (
        await Job.find(
            {
                "expiredAt": None,
                "listingUrl": {"$regex": r"^https://[^/]+\.myworkdayjobs\.com/"},
                "$or": [{"checkedAt": None}, {"checkedAt": {"$lt": cutoff}}],
            }
        )
        .sort(+Job.checkedAt)
        .limit(limit)
        .to_list()
    )


def like(text: str) -> dict[str, str]:
    """A case-insensitive SQL-style LIKE '%text%'. `re.escape` keeps "C++" a literal
    rather than a broken pattern Mongo would refuse."""
    return {"$regex": re.escape(text), "$options": "i"}


def whole_word(text: str) -> dict[str, str]:
    """Like `like`, but "Java" does not match "JavaScript", nor "C" match "C++" or "C#".
    Not `\\b`, which never matches after the "+" of "C++". "API" also matches "APIs", but
    one letter takes no plural, or "C" would match "CS"."""
    plural = "s?" if len(text) > 1 else ""
    return {"$regex": rf"(?<!\w){re.escape(text)}{plural}(?!\w|\+\+|#)", "$options": "i"}


async def locations() -> list[str]:
    """Place names for the Locations box: every city in the stored jobs, most common
    first, then every country — so a suggestion is either somewhere jobs are, or a
    country the location parser recognises."""
    rows = await Job.aggregate(
        [
            {"$unwind": "$cities"},
            {"$group": {"_id": "$cities", "n": {"$sum": 1}}},
            {"$sort": {"n": -1}},
        ]
    ).to_list()
    cities = [row["_id"] for row in rows]
    return cities + sorted(set(COUNTRY_NAMES.values()) - set(cities))


async def countries() -> list[CountryCities]:
    """Every country the location parser recognises, with the cities to offer for it:
    those in the live stored jobs there, most jobs first, then the ones the parser knows."""
    live = {"expiredAt": None, "country": {"$ne": None}}
    rows = await Job.aggregate(
        [
            {"$match": live},
            {"$unwind": "$cities"},
            {"$group": {"_id": {"country": "$country", "city": "$cities"}, "n": {"$sum": 1}}},
            {"$sort": {"n": -1}},
        ]
    ).to_list()
    # Counted apart: a posting listing two cities is one job in its country.
    totals = await Job.aggregate(
        [{"$match": live}, {"$group": {"_id": "$country", "n": {"$sum": 1}}}]
    ).to_list()
    per_city: dict[str, dict[str, int]] = {}
    for row in rows:
        per_city.setdefault(row["_id"]["country"], {})[row["_id"]["city"]] = row["n"]
    jobs = {row["_id"]: row["n"] for row in totals}
    # The parser's city table is Indian only; elsewhere the stored jobs are the source.
    known = {"India": list(CITIES)}
    return [
        CountryCities(
            country=name,
            code=ALPHA_2[name],
            cities=list(dict.fromkeys([*per_city.get(name, {}), *known.get(name, [])])),
            jobCount=jobs.get(name, 0),
            cityJobCounts=per_city.get(name, {}),
        )
        for name in sorted(set(COUNTRY_NAMES.values()))
    ]


async def change_process_step(
    job_id: PydanticObjectId, user_id: PydanticObjectId, change: StepChange
) -> Step:
    """The shared Process step. The job counts as processed only once it is done, so a
    job whose details fail stays on Unprocessed with its error."""
    done = {"processed": True, "updatedAt": datetime.now(UTC)} if change.state == "done" else None
    return await change_step(
        Job.get_pymongo_collection(),
        {"_id": job_id},
        "steps.process",
        change,
        user_id,
        JobNotFound(job_id),
        also_set=done,
    )


async def job_steps(job_id: PydanticObjectId, user_id: PydanticObjectId) -> JobStepsRead:
    """Reads your match and application beside the job, as the details page does, so the
    tracker costs one round trip."""
    rows = await Job.aggregate(
        [
            {"$match": {"_id": job_id}},
            {
                "$lookup": {
                    "from": "matches",
                    "localField": "_id",
                    "foreignField": "jobId",
                    "as": "match",
                    "pipeline": [{"$match": {"userId": user_id}}, {"$project": {"steps": 1}}],
                }
            },
            {
                "$lookup": {
                    "from": "applications",
                    "localField": "_id",
                    "foreignField": "jobId",
                    "as": "application",
                    "pipeline": [{"$match": {"userId": user_id}}, {"$project": {"steps": 1}}],
                }
            },
            {"$project": {"steps": 1, "match": 1, "application": 1}},
        ]
    ).to_list()
    if not rows:
        raise JobNotFound(job_id)
    row = rows[0]
    match = (row["match"][0] if row["match"] else {}).get("steps", {})
    application = (row["application"][0] if row["application"] else {}).get("steps", {})
    found = {
        "process": row.get("steps", {}).get("process"),
        "match": match.get("match"),
        "tailor": application.get("tailor"),
        "interviewPrep": application.get("interviewPrep"),
    }
    now = datetime.now(UTC)
    return JobStepsRead(
        **{name: as_reported(Step(**step), now) for name, step in found.items() if step}
    )
